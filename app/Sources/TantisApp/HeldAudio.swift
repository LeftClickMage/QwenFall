import Foundation

/// What the user says before the brain can hear it. Right after the app opens the brain takes a moment to start, and until
/// 26 December those first words went nowhere. Kept in memory only, and sent in order once the session is there.
final class HeldAudio {
    /// The brain transcribes at most two minutes (24 kHz, 16 bit).
    static let limit = 120 * 48_000

    private let lock = NSLock()
    private var chunks: [Data] = []
    private var bytes = 0
    private var holding = false

    var isHolding: Bool { lock.withLock { holding } }

    /// A new recording: the last one's sound goes.
    func begin(holding: Bool) {
        lock.withLock { (chunks, bytes, self.holding) = ([], 0, holding) }
    }

    /// From the audio thread. False when it can be sent at once.
    func keep(_ chunk: Data) -> Bool {
        lock.withLock {
            guard holding else { return false }
            // One chunk past the limit is kept, so the brain says that it was too long.
            if bytes <= Self.limit { chunks.append(chunk); bytes += chunk.count }
            return true
        }
    }

    /// The session is there. Chunks that arrive meanwhile wait, so none overtakes an earlier one.
    func send(_ to: (Data) -> Void) {
        lock.withLock {
            chunks.forEach(to)
            (chunks, bytes, holding) = ([], 0, false)
        }
    }
}
