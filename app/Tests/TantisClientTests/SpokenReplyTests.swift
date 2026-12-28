import AVFoundation
import Foundation
import Testing
@testable import TantisClient

/// Spoken replies: the on-device voice renders real audio for a `say` line.
/// Rendered to buffers with AVSpeechSynthesizer.write, never played.
/// TANTIS_REPLY_WAV=<path> also writes the audio to a WAV there, so a
/// speech-to-text check can compare it with the reply text (docs/REFERENCE.md: Voice that stays on your Mac).
@Suite struct SpokenReplyTests {
    static let reply = "I typed hello"
    /// Seconds to wait for the synthesizer: three words take well under one.
    static let renderLimit = 20.0

    /// Lets the end of the audio or the time limit finish the wait, once.
    final class Once: @unchecked Sendable {
        private let lock = NSLock()
        private var taken = false
        private var last: Date?
        var done: Bool { lock.lock(); defer { lock.unlock() }; return taken }
        func heard() { lock.lock(); last = Date(); lock.unlock() }
        /// Some audio came, and nothing more for `seconds`.
        func quietFor(_ seconds: Double) -> Bool {
            lock.lock(); defer { lock.unlock() }
            return last.map { Date().timeIntervalSince($0) > seconds } ?? false
        }
        func take() -> Bool {
            lock.lock(); defer { lock.unlock() }
            if taken { return false }
            taken = true
            return true
        }
    }

    /// Renders `u` and returns (frames, sample rate, peak 0...1).
    static func render(_ u: AVSpeechUtterance, to path: String?) async -> (frames: Int, rate: Double, peak: Float) {
        let synth = AVSpeechSynthesizer()
        var frames = 0, rate = 0.0
        var peak: Float = 0
        var file: AVAudioFile?
        await withCheckedContinuation { (done: CheckedContinuation<Void, Never>) in
            let once = Once()
            // 21 December: on this Mac the synthesizer never sent its last
            // buffer, and the whole suite waited for ever. Now it fails.
            // It does render the audio, only the end never comes: 1 s
            // without a new buffer after some audio is the end too.
            let started = Date()
            func watch() {
                DispatchQueue.global().asyncAfter(deadline: .now() + 0.25) {
                    let quiet = once.quietFor(1.0), late = Date().timeIntervalSince(started) > renderLimit
                    if quiet || late { if once.take() { done.resume() } } else { watch() }
                }
            }
            watch()
            synth.write(u) { buffer in
                guard !once.done else { return }
                once.heard()
                guard let pcm = buffer as? AVAudioPCMBuffer, pcm.frameLength > 0 else {
                    if once.take() { done.resume() }  // an empty buffer marks the end
                    return
                }
                frames += Int(pcm.frameLength)
                rate = pcm.format.sampleRate
                if let ch = pcm.floatChannelData?[0] {
                    for i in 0..<Int(pcm.frameLength) { peak = max(peak, abs(ch[i])) }
                } else if let ch = pcm.int16ChannelData?[0] {
                    for i in 0..<Int(pcm.frameLength) { peak = max(peak, abs(Float(ch[i]) / 32768)) }
                }
                if let path {
                    if file == nil {
                        file = try? AVAudioFile(forWriting: URL(fileURLWithPath: path), settings: pcm.format.settings,
                                                commonFormat: pcm.format.commonFormat, interleaved: pcm.format.isInterleaved)
                    }
                    try? file?.write(from: pcm)
                }
            }
        }
        return (frames, rate, peak)
    }

    @Test func onDeviceVoiceRendersTheReply() async throws {
        let speech = SystemSpeech()
        #expect(speech.utterance("   ") == nil)  // a blank line is never spoken
        let u = try #require(speech.utterance("  \(Self.reply)\n"))
        #expect(u.speechString == Self.reply)
        let out = ProcessInfo.processInfo.environment["TANTIS_REPLY_WAV"]
        let r = await Self.render(u, to: out)
        #expect(r.rate > 0)
        let seconds = Double(r.frames) / r.rate
        // Three words at normal speed: well under a second is silence or a
        // stub, several seconds a stuck voice.
        #expect(seconds > 0.4 && seconds < 5, "rendered \(seconds) s")
        #expect(r.peak > 0.05, "peak \(r.peak): the audio is not silent")
    }
}
