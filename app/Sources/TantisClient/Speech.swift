import AVFoundation
import Foundation

/// Spoken replies: every `say` line is spoken as it arrives.
///
/// The voice is macOS's own (AVSpeechSynthesizer): no key, no network. It is
/// off by default. `stop()` silences it at once (talk shortcut, Esc).
public protocol SpeechEngine: AnyObject {
    var name: String { get }
    /// Queue one line; lines play in order.
    func speak(_ text: String)
    /// Stop now and drop everything queued.
    func stop()
}

/// What the user picked in Settings > Voice.
public struct SpeechSettings: Equatable, Sendable {
    /// Spoken replies are opt-in: off unless the user turned them on.
    public var enabled = false
    /// An AVSpeechSynthesisVoice identifier (nil = the system voice for the
    /// user's language).
    public var voice: String?
    /// 0...1, 0.5 is normal speed.
    public var rate: Double = 0.5

    public init(enabled: Bool = false, voice: String? = nil, rate: Double = 0.5) {
        self.enabled = enabled
        self.voice = voice
        self.rate = rate
    }
}

public enum Speech {
    /// The engine for these settings, or nil when voice is off.
    public static func make(_ s: SpeechSettings) -> SpeechEngine? {
        s.enabled ? SystemSpeech(voice: s.voice, rate: s.rate) : nil
    }
}

// MARK: - On-device

public final class SystemSpeech: SpeechEngine {
    public let name = "system"
    let synth = AVSpeechSynthesizer()
    let voice: AVSpeechSynthesisVoice?
    let rate: Float

    public init(voice: String? = nil, rate: Double = 0.5) {
        self.voice = voice.flatMap { AVSpeechSynthesisVoice(identifier: $0) }
        // AVSpeechUtterance's own scale: 0...1, default 0.5.
        let lo = Double(AVSpeechUtteranceMinimumSpeechRate), hi = Double(AVSpeechUtteranceMaximumSpeechRate)
        self.rate = Float(lo + (hi - lo) * min(1, max(0, rate)))
    }

    /// The utterance `speak` plays for a line; nil for a blank one.
    public func utterance(_ text: String) -> AVSpeechUtterance? {
        let t = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !t.isEmpty else { return nil }
        let u = AVSpeechUtterance(string: t)
        u.voice = voice
        u.rate = rate
        return u
    }

    public func speak(_ text: String) {
        guard let u = utterance(text) else { return }
        synth.speak(u)  // queued after anything still speaking
    }

    public func stop() { synth.stopSpeaking(at: .immediate) }

    /// Installed voices for the Settings picker: (identifier, "Name (language)").
    public static var voices: [(id: String, name: String)] {
        AVSpeechSynthesisVoice.speechVoices()
            .sorted { ($0.language, $0.name) < ($1.language, $1.name) }
            .map { ($0.identifier, "\($0.name) (\($0.language))") }
    }
}
