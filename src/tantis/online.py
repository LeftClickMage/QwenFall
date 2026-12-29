"""Whether this Mac has a way to the internet: asked before anything is looked up.

28 December, the owner: "if there is no wifi, skip all lookup features and just use local AI". Without a network the hidden page
waited for two search sites in turn and then offered to search in the browser, which has no network either.
"""

from __future__ import annotations

import asyncio
import ctypes
import socket
import struct
import sys
from contextlib import suppress
from urllib.request import getproxies

SITES = ("www.google.com", "duckduckgo.com")  # the two that a lookup would ask anyway
REACH_S = 2.5  # wi-fi without internet behind it: a live line answers in some 30 ms, a slow one within a second
_REACHABLE, _NEEDS_CONNECTING = 1 << 1, 1 << 2


def no_network() -> bool:
    """macOS itself says that there is no way out: wi-fi off, no cable. At once, and nothing is sent. False when it cannot tell."""
    if sys.platform != "darwin":
        return False
    try:
        sc = ctypes.CDLL("/System/Library/Frameworks/SystemConfiguration.framework/SystemConfiguration")
        cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        make, flags_of = sc.SCNetworkReachabilityCreateWithAddress, sc.SCNetworkReachabilityGetFlags
        make.restype, make.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_char_p]
        flags_of.restype, flags_of.argtypes = ctypes.c_bool, [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        cf.CFRelease.restype, cf.CFRelease.argtypes = None, [ctypes.c_void_p]
        anywhere = struct.pack("BB14x", 16, socket.AF_INET)  # sockaddr_in 0.0.0.0: the way that leads everywhere
        if not (way := make(None, anywhere)):
            return False
        flags = ctypes.c_uint32()
        told = flags_of(way, ctypes.byref(flags))
        cf.CFRelease(way)
        return bool(told) and (not flags.value & _REACHABLE or bool(flags.value & _NEEDS_CONNECTING))
    except Exception:
        return False


async def _answers(host: str) -> bool:
    _, writer = await asyncio.open_connection(host, 443)
    writer.close()
    return True


async def offline(within: float = REACH_S) -> bool:
    """No network, or one that leads nowhere. Opens a connection to the search sites and says nothing to them."""
    if await asyncio.to_thread(no_network):
        return True
    if getproxies():  # behind a proxy only pages get through
        return False
    tries = [asyncio.create_task(_answers(host)) for host in SITES]
    try:
        with suppress(TimeoutError):
            async with asyncio.timeout(within):
                for done in asyncio.as_completed(tries):
                    with suppress(OSError):
                        return not await done
        return True
    finally:
        for t in tries:
            t.cancel()
        await asyncio.gather(*tries, return_exceptions=True)
