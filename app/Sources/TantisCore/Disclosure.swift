import Foundation

/// What Tantis tells people about where their screen and voice go. Every model
/// runs on the computer that runs the brain, and that is this Mac unless the
/// address of another brain was typed in Settings. Pure, so the wording is
/// tested and the same in Settings, the popover and the menu bar.
public enum Disclosure {
    /// Who gets data while Tantis runs: nobody, or the brain on another computer.
    public static func recipients(brainURL: String) -> [String] {
        guard let host = BrainLaunch.sessionURL(brainURL)?.host, !isLoopback(host: host) else { return [] }
        return ["the brain at \(host)"]
    }

    /// True for localhost and loopback addresses (127.0.0.0/8, ::1), the same
    /// rule the brain uses; any other name may resolve off this Mac.
    public static func isLoopback(host: String) -> Bool {
        let h = host.lowercased().trimmingCharacters(in: CharacterSet(charactersIn: "[]"))
        if h == "localhost" || h == "::1" || h == "0:0:0:0:0:0:0:1" { return true }
        let parts = h.split(separator: ".", omittingEmptySubsequences: false)
        return parts.count == 4 && parts[0] == "127" && parts.allSatisfy { UInt8($0) != nil }
    }

    /// The Ollama address that the brain the app starts will use: the
    /// TANTIS_OLLAMA_BASE_URL variable, else `ollama` under `[base_urls]` (or
    /// `base_urls.ollama`) in the brain's config file. nil when neither is set.
    public static func ollamaBaseURL(env: [String: String], configText: String?) -> String? {
        if let v = env["TANTIS_OLLAMA_BASE_URL"], !v.isEmpty { return v }
        guard let text = configText else { return nil }
        var section = ""
        for raw in text.split(separator: "\n", omittingEmptySubsequences: false) {
            let line = raw.split(separator: "#", maxSplits: 1, omittingEmptySubsequences: false).first.map(String.init) ?? ""
            let t = line.trimmingCharacters(in: .whitespaces)
            if t.hasPrefix("[") { section = t.trimmingCharacters(in: CharacterSet(charactersIn: "[] ")); continue }
            guard let eq = t.firstIndex(of: "=") else { continue }
            let key = t[..<eq].trimmingCharacters(in: .whitespaces).replacingOccurrences(of: "\"", with: "")
            let value = t[t.index(after: eq)...].trimmingCharacters(in: .whitespaces)
                .trimmingCharacters(in: CharacterSet(charactersIn: "\"'"))
            if (section == "base_urls" && key == "ollama") || (section.isEmpty && key == "base_urls.ollama") {
                return value.isEmpty ? nil : value
            }
        }
        return nil
    }

    /// "A", "A and B", "A, B and C".
    public static func list(_ names: [String]) -> String {
        switch names.count {
        case 0: return ""
        case 1: return names[0]
        default: return names.dropLast().joined(separator: ", ") + " and " + names[names.count - 1]
        }
    }

    /// What is sent and to whom, with the button that allows it. With memory
    /// on (the default) it also says what memory sends.
    public static func firstRun(recipients: [String], memoryOn: Bool = false) -> String {
        guard !recipients.isEmpty else {
            let base = "Tantis reads your screen, your voice and the text of the app you are using on this Mac only, while it is running."
            return memoryOn ? base + " " + memoryLocal : base
        }
        let base = "Tantis sends your screen, your voice and the text of the app you are using to \(list(recipients)), while it is running."
        return memoryOn ? base + " " + memorySent : base
    }

    /// Per-app notes (Settings > Privacy), in "What leaves your Mac" and the notes section.
    public static func appNotesLine(recipient: String?) -> String {
        guard let recipient else {
            return "Notes for one app stay on this Mac: the model runs here."
        }
        return "Notes for one app go to \(recipient) with requests while that app is the one Tantis works in or the one in front."
    }

    /// Memory (Settings > Privacy), when the brain is on another computer.
    public static let memorySent = "Memory is on: your requests also carry a short list of your recent tasks and stated preferences, kept only on this Mac in ~/.tantis."
    /// Memory with the brain on this Mac: nothing leaves it.
    public static let memoryLocal = "Memory is on: your recent tasks and stated preferences stay on this Mac in ~/.tantis."

    /// What the user agreed to: who was named in the disclosure they accepted
    /// (nil before the first acceptance). Nothing goes to a brain on another
    /// computer until the user accepts a disclosure that names it.
    public struct Consent: Equatable, Sendable {
        public private(set) var accepted: Set<String>?

        public init(accepted: Set<String>? = nil) { self.accepted = accepted }

        /// Those in `recipients` not accepted yet (all of them before the
        /// first acceptance), in the order given.
        public func unaccepted(_ recipients: [String]) -> [String] {
            recipients.filter { !(accepted ?? []).contains($0) }
        }

        /// True when the user allowed everyone in `recipients`. Nobody to send
        /// to (everything stays on this Mac) needs no question.
        public func covers(_ recipients: [String]) -> Bool {
            unaccepted(recipients).isEmpty
        }

        /// "I understand": the accepted set grows to include `recipients`.
        public mutating func accept(_ recipients: [String]) {
            accepted = (accepted ?? []).union(recipients)
        }

        /// The stored form (sorted names), nil before the first acceptance.
        public var stored: [String]? { accepted.map { $0.sorted() } }

        /// From UserDefaults.
        public static func load(stored: [String]?) -> Consent { Consent(accepted: stored.map(Set.init)) }
    }

    /// The extra line when the disclosure is shown again: who is new.
    public static func newRecipientsLine(_ new: [String]) -> String? {
        new.isEmpty ? nil : "New since you last agreed: \(list(new))."
    }

    /// The line under it, next to the Private mode link.
    public static let privateModeHint = "Private mode sends only the windows of one app you pick."

    /// The menu-bar line. Nothing when it all stays on this Mac: the icon
    /// alone then, with the full sentence as its tooltip. With the brain on
    /// another computer, while Tantis works on something: "Screen → the brain
    /// at studio.lan"; while idle: "Shared with ... when you ask".
    public static func menuBarTitle(capture: CaptureMode, targetApp: String?, recipients: [String], active: Bool = true) -> String {
        let app = targetApp.flatMap { $0.isEmpty ? nil : $0 }
        if capture == .app && app == nil { return "Private: no app picked" }
        if recipients.isEmpty { return "" }
        guard active else { return "Shared with \(list(recipients)) when you ask" }
        return "\(capture == .screen ? "Screen" : app ?? "") → \(recipients.joined(separator: ", "))"
    }

    /// The indicator sentence (tooltip, popover, Settings): what is sent, and
    /// to whom; while idle, that it is shared only when you ask.
    public static func indicator(capture: CaptureMode, targetApp: String?, recipients: [String], active: Bool = true) -> String {
        switch capture {
        case .screen:
            if recipients.isEmpty { return "Your screen, voice and app text stay on this Mac" }
            return active ? "Sending your screen, voice and app text to \(list(recipients))"
                : "Shared with \(list(recipients)) when you ask: your screen, voice and app text"
        case .app:
            guard let app = targetApp, !app.isEmpty else { return "Private mode: pick an app to share in Settings" }
            if recipients.isEmpty { return "Private: only \(app), and it stays on this Mac" }
            return active ? "Private: sending only \(app) to \(list(recipients))"
                : "Private: \(app) only, shared with \(list(recipients)) when you ask"
        }
    }
}
