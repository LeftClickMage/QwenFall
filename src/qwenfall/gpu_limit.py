"""Keep a model on this Mac to a share of the GPU and of the CPU (`gpu_limit`, percent).

Neither Ollama nor macOS can be asked to use half of the GPU, so QwenFall paces
the model's process itself: while one of its own requests runs, it reads how
much GPU time that process has used and pauses it (SIGSTOP, then SIGCONT)
whenever it is over its share. Its CPU time too, against the same share of all
the Mac's cores (50 of 14 cores: 7 cores' worth; the owner, 21 December). The
models here are on the GPU: a look of the 4B took 2.0 s of GPU and 0.1 s of CPU. Work already handed to the GPU finishes first,
so the share holds over a second or two, not over every moment. The model
answers later by about as much as it is held back.

The pacing runs in a small helper process of its own. It lets the model go on
as soon as the request ends, or when the brain goes away for any reason, since
its input closes then: a crash here never leaves the model paused.

Only Ollama's model process on this computer is ever paused, only while
QwenFall waits for it, and only on macOS.
"""

from __future__ import annotations

import ctypes
import os
import re
import select
import signal
import subprocess
import sys
import threading
import time
from contextlib import contextmanager

TICK_S = 0.02
BURST_S = 0.3  # GPU time saved up while the model used less than its share, such as right after a pause
FIND_S = 0.5  # how often to look for the model's process while there is none
RECHECK_S = 5.0  # ... and whether it is still the same one
MAX_PAUSE_S = 3.0  # never hold the model longer than this in one go


class Pacer:
    """When to pause, from the GPU and CPU time used so far. Pure, so it is tested."""

    def __init__(self, share: float, cores: int = 1):
        self.share = share
        self.cores = max(1, cores)
        self.credit = 0.0
        self.cpu_credit = 0.0
        self.paused = False
        self.paused_s = 0.0

    def step(self, wall_s: float, gpu_s: float, cpu_s: float = 0.0) -> bool:
        """`wall_s` passed and the model used `gpu_s` of GPU and `cpu_s` of
        CPU (over all cores): True to hold it."""
        self.credit = min(BURST_S, self.credit + self.share * wall_s - gpu_s)
        self.cpu_credit = min(BURST_S * self.cores, self.cpu_credit + self.share * self.cores * wall_s - cpu_s)
        self.paused_s = self.paused_s + wall_s if self.paused else 0.0
        if self.paused_s >= MAX_PAUSE_S:
            self.credit = self.cpu_credit = 0.0
        self.paused = self.credit < 0 or self.cpu_credit < 0
        return self.paused


# ------------------------------------------------------- GPU time per process
class GpuClock:
    """GPU seconds used by one process, from the graphics driver's counters in
    the I/O registry (what Activity Monitor's GPU Time shows)."""

    def __init__(self):
        self.io = ctypes.CDLL("/System/Library/Frameworks/IOKit.framework/IOKit")
        self.cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        p, u32 = ctypes.c_void_p, ctypes.c_uint32
        for lib, name, res, args in (
            (self.io, "IORegistryCreateIterator", ctypes.c_int, [u32, ctypes.c_char_p, u32, ctypes.POINTER(u32)]),
            (self.io, "IOIteratorNext", u32, [u32]),
            (self.io, "IOObjectRelease", ctypes.c_int, [u32]),
            (self.io, "IOObjectGetClass", ctypes.c_int, [u32, ctypes.c_char_p]),
            (self.io, "IORegistryEntryCreateCFProperty", p, [u32, p, p, u32]),
            (self.cf, "CFStringCreateWithCString", p, [p, ctypes.c_char_p, u32]),
            (self.cf, "CFStringGetCString", ctypes.c_bool, [p, ctypes.c_char_p, ctypes.c_long, u32]),
            (self.cf, "CFGetTypeID", ctypes.c_ulong, [p]),
            (self.cf, "CFStringGetTypeID", ctypes.c_ulong, []),
            (self.cf, "CFArrayGetTypeID", ctypes.c_ulong, []),
            (self.cf, "CFArrayGetCount", ctypes.c_long, [p]),
            (self.cf, "CFArrayGetValueAtIndex", p, [p, ctypes.c_long]),
            (self.cf, "CFDictionaryGetValue", p, [p, p]),
            (self.cf, "CFNumberGetValue", ctypes.c_bool, [p, ctypes.c_int, p]),
            (self.cf, "CFRelease", None, [p]),
        ):
            fn = getattr(lib, name)
            fn.restype, fn.argtypes = res, args
        self.creator, self.usage, self.spent = (
            self.cf.CFStringCreateWithCString(None, k, 0x08000100)
            for k in (b"IOUserClientCreator", b"AppUsage", b"accumulatedGPUTime")
        )
        self.clients: list[int] = []

    def open(self) -> dict[int, list[int]]:
        """pid -> its connections to the graphics driver. The caller releases them."""
        found: dict[int, list[int]] = {}
        it = ctypes.c_uint32()
        if self.io.IORegistryCreateIterator(0, b"IOService", 1, ctypes.byref(it)):  # 1: recursively
            return found
        name, text = ctypes.create_string_buffer(128), ctypes.create_string_buffer(256)
        while entry := self.io.IOIteratorNext(it):
            self.io.IOObjectGetClass(entry, name)
            if name.value.startswith(b"AGX") and name.value.endswith(b"UserClient"):
                value = self.io.IORegistryEntryCreateCFProperty(entry, self.creator, None, 0)
                if value:
                    ok = self.cf.CFGetTypeID(value) == self.cf.CFStringGetTypeID()
                    ok = ok and self.cf.CFStringGetCString(value, text, 256, 0x08000100)
                    self.cf.CFRelease(value)
                    if ok and (m := re.match(rb"pid (\d+),", text.value)):
                        found.setdefault(int(m[1]), []).append(entry)
                        continue
            self.io.IOObjectRelease(entry)
        self.io.IOObjectRelease(it)
        return found

    def release(self, entries) -> None:
        for e in entries:
            self.io.IOObjectRelease(e)

    def seconds(self, entries) -> float:
        total, n = 0, ctypes.c_int64()
        for entry in entries:
            usage = self.io.IORegistryEntryCreateCFProperty(entry, self.usage, None, 0)
            if not usage:
                continue
            if self.cf.CFGetTypeID(usage) == self.cf.CFArrayGetTypeID():
                for i in range(self.cf.CFArrayGetCount(usage)):
                    value = self.cf.CFDictionaryGetValue(self.cf.CFArrayGetValueAtIndex(usage, i), self.spent)
                    if value and self.cf.CFNumberGetValue(value, 4, ctypes.byref(n)):  # 4: SInt64
                        total += n.value
            self.cf.CFRelease(usage)
        return total / 1e9


class CpuClock:
    """CPU seconds used by processes (user and system, all their threads)."""

    def __init__(self):
        self.lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        self.lib.proc_pid_rusage.restype = ctypes.c_int
        self.lib.proc_pid_rusage.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
        base = (ctypes.c_uint32 * 2)()
        self.lib.mach_timebase_info(base)
        self.tick_s = base[0] / base[1] / 1e9 if base[1] else 1e-9  # its times are in mach ticks
        self.info = (ctypes.c_uint64 * 64)()  # rusage_info_v2: uuid (2 words), then user and system time

    def seconds(self, pids) -> float:
        total = 0
        for pid in pids:
            if self.lib.proc_pid_rusage(pid, 2, self.info) == 0:  # 2: RUSAGE_INFO_V2
                total += self.info[2] + self.info[3]
        return total * self.tick_s


def is_model_process(command: str) -> bool:
    """Ollama's process that runs a model, not its server or its app."""
    program, _, arguments = command.partition(" --")
    name = program.strip().split("/")[-1]
    if name == "llama-server":
        return "ollama" in command.lower()
    return re.fullmatch(r"ollama(?: runner.*)", name) is not None


def _commands(pids) -> dict[int, str]:
    if not pids:
        return {}
    ps = ["/bin/ps", "-ww", "-o", "pid=,command=", "-U", str(os.getuid()), "-p", ",".join(map(str, pids))]
    out = subprocess.run(ps, capture_output=True, text=True, timeout=5).stdout
    rows = (line.strip().partition(" ") for line in out.splitlines())
    return {int(pid): command.strip() for pid, _, command in rows if pid.isdigit() and int(pid) in pids}


class Holder:
    """The model processes of this moment, paced together."""

    def __init__(self, share: float):
        self.clock = GpuClock()
        self.cpu = CpuClock()
        self.pacer = Pacer(share, os.cpu_count() or 1)
        self.entries: dict[int, list[int]] = {}
        self.looked = self.last = 0.0
        self.spent = 0.0
        self.cpu_spent = 0.0

    def find(self, now: float) -> None:
        self.looked = now
        found = self.clock.open()
        models = {pid for pid, command in _commands(set(found)).items() if is_model_process(command)}
        for pid in set(self.entries) - models:
            self.signal(signal.SIGCONT, [pid])
        for entries in self.entries.values():
            self.clock.release(entries)
        for pid in set(found) - models:
            self.clock.release(found[pid])
        self.entries = {pid: found[pid] for pid in models}
        self.spent = self.total()
        self.cpu_spent = self.cpu.seconds(self.entries)
        self.last = time.monotonic()
        if not self.pacer.paused:
            self.signal(signal.SIGCONT)  # should an earlier helper have been killed mid-pause

    def total(self) -> float:
        return self.clock.seconds([e for entries in self.entries.values() for e in entries])

    def signal(self, sig: int, pids=None) -> None:
        for pid in list(self.entries if pids is None else pids):
            try:
                os.kill(pid, sig)
            except OSError:
                self.looked = 0.0  # it ended: look again

    def tick(self) -> None:
        now = time.monotonic()
        if now - self.looked >= (RECHECK_S if self.entries else FIND_S):
            self.find(now)
            return
        if not self.entries:
            return
        spent, cpu, was = self.total(), self.cpu.seconds(self.entries), self.pacer.paused
        hold = self.pacer.step(now - self.last, max(0.0, spent - self.spent), max(0.0, cpu - self.cpu_spent))
        self.last, self.spent, self.cpu_spent = now, spent, cpu
        if hold != was:
            self.signal(signal.SIGSTOP if hold else signal.SIGCONT)

    def let_go(self) -> None:
        self.signal(signal.SIGCONT)
        self.pacer.paused = False
        self.pacer.credit = min(0.0, self.pacer.credit)
        self.pacer.cpu_credit = min(0.0, self.pacer.cpu_credit)
        self.looked = 0.0  # look again for the next request: the model may have changed


def main(share: float) -> None:
    """The helper: paces while its input says so, until that input closes."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    holder = Holder(share)
    on = False
    try:
        while True:
            ready, _, _ = select.select([0], [], [], TICK_S if on else None)
            if ready:
                said = os.read(0, 64)
                if not said:
                    return
                on = said[-1:] == b"1"
                if not on:
                    holder.let_go()
            if on:
                holder.tick()
    finally:
        holder.let_go()


# ------------------------------------------------------------- in the brain
class GpuLimit:
    """Starts the helper at the first request and tells it when one runs."""

    def __init__(self, percent: int):
        self.percent = percent
        self.lock = threading.Lock()
        self.running = 0
        self.helper: subprocess.Popen | None = None

    def _say(self, word: bytes) -> None:
        try:
            if self.helper is None or self.helper.poll() is not None:
                if word == b"0":
                    return
                self.helper = subprocess.Popen(
                    [sys.executable, "-m", "qwenfall.gpu_limit", str(self.percent)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
            self.helper.stdin.write(word)
            self.helper.stdin.flush()
        except OSError:
            self.helper = None  # no limit is better than no answer

    @contextmanager
    def request(self):
        with self.lock:
            self.running += 1
            if self.running == 1:
                self._say(b"1")
        try:
            yield
        finally:
            with self.lock:
                self.running -= 1
                if self.running == 0:
                    self._say(b"0")


_limits: dict[int, GpuLimit] = {}


def limiter(percent: int) -> GpuLimit | None:
    """The shared limiter, or None when nothing is limited."""
    if sys.platform != "darwin" or not 0 < percent < 100:
        return None
    return _limits.setdefault(percent, GpuLimit(percent))


if __name__ == "__main__":
    main(max(0.05, min(1.0, float(sys.argv[1]) / 100)))
