import Darwin
import QwenFallCore

extension ProcessIdentity {
    /// The running process under `pid` (pid + kernel start time), or nil if
    /// no process has that pid.
    public static func of(_ pid: pid_t) -> ProcessIdentity? {
        var info = kinfo_proc()
        var size = MemoryLayout<kinfo_proc>.stride
        var mib: [Int32] = [CTL_KERN, KERN_PROC, KERN_PROC_PID, pid]
        guard sysctl(&mib, u_int(mib.count), &info, &size, nil, 0) == 0, size > 0, info.kp_proc.p_pid == pid else { return nil }
        let t = info.kp_proc.p_starttime
        return ProcessIdentity(pid: pid, startSec: Int(t.tv_sec), startUsec: Int(t.tv_usec))
    }
}

extension ProcessIdentity {
    /// The user's own running process with this name, the newest one.
    static func named(_ name: String) -> ProcessIdentity? {
        var pids = [pid_t](repeating: 0, count: Int(max(0, proc_listallpids(nil, 0))) + 64)
        let n = Int(proc_listallpids(&pids, Int32(pids.count * MemoryLayout<pid_t>.size)))
        var text = [CChar](repeating: 0, count: 64)
        return pids.prefix(max(0, n)).filter { pid in
            proc_name(pid, &text, UInt32(text.count)) > 0 && strcmp(text, name) == 0
        }.compactMap { of($0) }.max { ($0.startSec, $0.startUsec) < ($1.startSec, $1.startUsec) }
    }
}
