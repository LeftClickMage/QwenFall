import Foundation

/// Pure logic for starting the local brain from the app: which model, which
/// command, and what to tell the user when it fails.
/// The process itself lives in TantisClient/BrainProcess.swift.
public enum BrainLaunch {
    /// What can plan: a model on this Mac, or the scripted Demo. Nothing else:
    /// Tantis uses local models only.
    public struct Provider: Equatable, Sendable {
        public let name: String  // shown in the UI and stored in UserDefaults
        public let vendor: String  // brain spec prefix
        public let defaultModel: String
        /// Replays a fixed script without looking at the screen: dry run only.
        public var scripted: Bool { vendor == "fake" }
    }

    /// What a change of the model does to a running setup.
    public enum SettingsChange: Equatable, Sendable {
        /// Nothing is connected (first run): the next connect uses the new settings.
        case nothing
        /// A brain someone else started: reopen the session (re-applies the mode; Demo = dry run).
        case reconnect
        /// The brain the app started: stop it and start it again with the new model.
        case restart
    }

    public static func settingsChange(brainRunning: Bool, sessionOpen: Bool) -> SettingsChange {
        if brainRunning { return .restart }
        return sessionOpen ? .reconnect : .nothing
    }

    /// The mode a session really gets. The Demo model is always a dry run (its
    /// script would click and type blindly) or Guide (which never acts), and
    /// Drive needs consent.
    public static func effectiveMode(requested: InputMode, provider name: String, driveConsent: Bool) -> InputMode {
        if provider(named: name).scripted { return requested == .guide ? .guide : .dryRun }
        if requested == .drive && !driveConsent { return .background }
        return requested
    }

    public static let localName = "Local", demoName = "Demo"
    public static let providers: [Provider] = [
        Provider(name: localName, vendor: "ollama", defaultModel: localModels[0].id),
        Provider(name: demoName, vendor: "fake", defaultModel: "demo"),
    ]

    /// Ollama also passes requests on to models in its cloud, by their name ("gpt-oss:120b-cloud").
    public static func runsHere(model: String) -> Bool {
        model.trimmingCharacters(in: .whitespacesAndNewlines).range(of: "[:-]cloud$", options: [.regularExpression, .caseInsensitive]) == nil
    }
    public static func inACloud(_ model: String) -> String {
        "\(model) runs in Ollama's cloud. Tantis uses models on this Mac only."
    }

    /// The saved model, or the default one for a choice from before 0.15, when
    /// Tantis could also use a company's models.
    public static func saved(provider name: String?, model: String?) -> (provider: String, model: String) {
        let p = provider(named: name ?? localName)
        guard name == nil || p.name == name, let model, !model.isEmpty, runsHere(model: model) else { return (p.name, p.defaultModel) }
        return (p.name, model)
    }

    /// The Qwen models Tantis is tuned for, best choice first.
    public struct LocalModel: Equatable, Sendable, Identifiable {
        public let id: String, title: String, note: String
        public init(id: String, title: String, note: String) {
            (self.id, self.title, self.note) = (id, title, note)
        }
    }
    public static let localModels: [LocalModel] = [
        LocalModel(id: "qwen3.5:4b", title: "Qwen 3.5 4B", note: "Recommended. About 2 to 3 seconds a step; 3.4 GB."),
        LocalModel(id: "qwen3.5:9b", title: "Qwen 3.5 9B", note: "Reads busy screens a little better, at about half the speed; 6.6 GB."),
        LocalModel(id: "qwen3.8:27b-nvfp4", title: "Qwen 3.8 27B", note: "For problems. As the main model it takes about 15 seconds a step; 18 GB."),
    ]
    /// Finds buttons for a small Qwen model; used by itself when Ollama has it (src/tantis/brain/eyes.py).
    public static let pointingModel = "lfm3-vl:2b"

    /// Environment for the brain the app starts: the app's own environment,
    /// plus the exit-with-app switch: the brain quits when the app closes its
    /// stdin, so a crashed app never leaves a brain behind.
    public static func childEnvironment(base: [String: String]) -> [String: String] {
        var env = base
        env["TANTIS_EXIT_WITH_APP"] = "1"
        env["PYTHONUNBUFFERED"] = "1"
        return env
    }

    /// When the app talks to a brain it did not start.
    public static func externalBrainNote(brainURL: String) -> String {
        "Using the brain already running at \(brainURL)."
    }

    /// Scrub common token shapes from text shown in the UI.
    public static func redact(_ text: String) -> String {
        var t = text
        let patterns = [(#"\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=\-]{6,}"#, "$1 [redacted]"),
                        (#"\bsk-[A-Za-z0-9_\-]{8,}"#, "[redacted]"),
                        (#"\bAIza[0-9A-Za-z_\-]{30,}"#, "[redacted]"),
                        (#"([?&](?:key|api[_-]?key|access[_-]?token|token)=)[^&\s"']+"#, "$1[redacted]")]
        for (p, r) in patterns {
            t = t.replacingOccurrences(of: p, with: r, options: [.regularExpression, .caseInsensitive])
        }
        return t
    }

    public static func provider(named name: String) -> Provider {
        providers.first { $0.name.lowercased() == name.lowercased() } ?? providers[0]
    }

    /// "Local" + "qwen3.5:4b" -> "ollama:qwen3.5:4b".
    public static func spec(provider name: String, model: String) -> String {
        let p = provider(named: name)
        let m = model.trimmingCharacters(in: .whitespacesAndNewlines)
        return "\(p.vendor):\(m.isEmpty ? p.defaultModel : m)"
    }

    /// An absolute WebSocket endpoint from the app's Brain settings.
    public static func sessionURL(_ value: String) -> URL? {
        let trimmed = value.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let components = URLComponents(string: trimmed),
              let scheme = components.scheme?.lowercased(), ["ws", "wss"].contains(scheme),
              let host = components.host, !host.isEmpty,
              components.fragment == nil,
              components.port.map({ (1...65535).contains($0) }) ?? true
        else { return nil }
        return components.url
    }

    /// Host and port when the brain URL points at this Mac (the only case the app starts a brain).
    public static func localEndpoint(_ urlString: String) -> (host: String, port: Int)? {
        guard let u = URL(string: urlString), let host = u.host?.lowercased(),
              ["127.0.0.1", "localhost", "::1"].contains(host) else { return nil }
        return (host == "localhost" ? "127.0.0.1" : host, u.port ?? 8765)
    }

    /// Where `make app` / `scripts/install.sh` recorded the brain.
    public struct Install: Codable, Equatable, Sendable {
        public var python: String?
        public var root: String?
        public init(python: String? = nil, root: String? = nil) {
            self.python = python
            self.root = root
        }
    }

    public struct Command: Equatable, Sendable {
        public var executable: String
        public var arguments: [String]
        /// True for the brain shipped inside Tantis.app (the DMG build).
        public var bundled = false
    }

    /// The brain shipped inside Tantis.app by scripts/build_dmg.sh: a
    /// relocatable CPython with the pinned brain in its site-packages.
    public static let bundledBrainDir = "Contents/Resources/brain"
    public static func bundledPython(bundlePath: String) -> String {
        bundlePath + "/" + bundledBrainDir + "/python/bin/python3"
    }

    /// Flags for the bundled interpreter: -I isolates it from the user's
    /// Python (no PYTHON* variables, user site-packages or current folder on
    /// the path), -B never writes bytecode into the signed bundle (it ships
    /// compiled), -u keeps the log unbuffered (-I ignores PYTHONUNBUFFERED).
    public static let bundledFlags = ["-I", "-B", "-u"]

    public enum LaunchError: Error, Equatable {
        case notInstalled
    }

    /// The repo root when the app runs from `<root>/app/build/Tantis.app`.
    public static func rootNextTo(bundlePath: String) -> String {
        URL(fileURLWithPath: bundlePath).deletingLastPathComponent().deletingLastPathComponent()
            .deletingLastPathComponent().path
    }

    /// Voice settings for the brain the app starts. `model` is a speech model
    /// the brain runs itself (LocalSpeechModel id), "" = a Whisper server on
    /// 127.0.0.1 (the brain refuses any other host). `language` is an ISO
    /// 639-1 code, "" = detect. Command and setting names stay English
    /// whatever it is.
    public struct Voice: Equatable, Sendable {
        public var language: String
        public var model: String
        public init(language: String = "", model: String = "") {
            self.language = language
            self.model = model
        }

        /// The saved speech model. `whisperServer`: the switch for it that the
        /// settings had before 0.15. Neither was speech in the cloud then: the default model now.
        public static func saved(model: String?, whisperServer: Bool) -> String {
            LocalSpeechModel.named(model)?.id ?? (whisperServer ? "" : LocalSpeechModel.all[0].id)
        }

        public static let localSTT = "whisper-local"
        public static let localURL = "http://127.0.0.1:8178/v1"

        /// Shown in Settings > Voice; English names, codes as Whisper takes them.
        public static let languages: [(code: String, name: String)] = [
            ("", "Detect automatically"), ("en", "English"), ("es", "Spanish"), ("fr", "French"),
            ("de", "German"), ("pt", "Portuguese (Brazil)"), ("ar", "Arabic"), ("hi", "Hindi"),
            ("zh", "Chinese"), ("ja", "Japanese"), ("ko", "Korean"), ("ru", "Russian"),
        ]

        /// Extra `serve` arguments. Only known codes pass, so a stored value
        /// can never inject another flag.
        public var serveArguments: [String] {
            var out = ["--stt", LocalSpeechModel.named(model)?.id ?? Self.localSTT]
            if Self.languages.contains(where: { $0.code == language && !$0.code.isEmpty }) {
                out += ["--stt-language", language]
            }
            return out
        }

    }

    /// The choices for a model on this Mac, in percent of the GPU; the first is the default.
    public static let gpuLimits = [50, 25, 75, 100]

    /// `serve` arguments for the GPU limit: only for the Local model, which
    /// runs on this Mac, and only a known choice.
    public static func gpuArguments(provider: String, percent: Int) -> [String] {
        provider == "Local" && gpuLimits.contains(percent) ? ["--gpu-limit", String(percent)] : []
    }

    /// The bigger local models that only solve problems (src/tantis/brain/solver.py),
    /// best first: the first one downloaded solves. They come from the model set
    /// (ModelSets.swift); these are the default set's. 21 December: gpt-oss-20b
    /// from the 4B's reading of the screen, 30 of 31 right in about 10 s.
    public static var solverModels: [String] { ModelSets.named(ModelSets.defaultID)!.solvers }
    public static var solverModel: String { solverModels[0] }

    /// `serve` arguments for them: only next to another Local model.
    public static func solverArguments(provider: String, on: Bool, solvers: [String] = solverModels) -> [String] {
        provider == "Local" && on && !solvers.isEmpty ? ["--solver", solvers.map { "ollama:" + $0 }.joined(separator: ",")] : []
    }

    /// What Live on this Mac acts on (src/tantis/live/local.py, `live_hears`).
    public enum LiveHears: String, CaseIterable, Sendable {
        case name, meant, all

        public var title: String {
            switch self {
            case .name: return "Only \u{201C}Hey Tantis\u{201D}"
            case .meant: return "When it sounds meant for Tantis"
            case .all: return "Everything it hears"
            }
        }

        public var note: String {
            switch self {
            case .name: return "Say Tantis first, like \u{201C}Hey Tantis, open Safari\u{201D}. Anything else is ignored, except \u{201C}stop\u{201D}."
            case .meant: return "You do not need its name. Your model decides whether you are talking to it."
            case .all: return "It acts on every word it hears, also from other people, videos and calls."
            }
        }

        public var serveArguments: [String] { ["--live-hears", rawValue] }
    }

    /// Pick the command: the brain bundled in the app (DMG build), then the
    /// recorded venv Python, then the venv next to the app, then `uv run` in
    /// the repo. `exists` is injected for tests.
    public static func command(install: Install?, bundlePath: String, uvCandidates: [String],
                               host: String, port: Int, providerSpec: String, extraArguments: [String] = [],
                               exists: (String) -> Bool) throws -> Command {
        let serve = ["-m", "tantis.cli", "serve", "--host", host, "--port", String(port), "--provider", providerSpec]
            + extraArguments
        return try pythonCommand(serve, install: install, bundlePath: bundlePath, uvCandidates: uvCandidates,
                                 exists: exists)
    }

    /// Any `tantis-client` subcommand (Settings > Voice runs `speech-model`), with the
    /// same Python as the brain: the one bundled in the app first.
    public static func tool(install: Install?, bundlePath: String, uvCandidates: [String], arguments: [String],
                            exists: (String) -> Bool) throws -> Command {
        try pythonCommand(["-m", "tantis.cli"] + arguments, install: install, bundlePath: bundlePath,
                          uvCandidates: uvCandidates, exists: exists)
    }

    /// The same interpreter search for any `python ARGS` (the updater runs
    /// `-m tantis.cli update ...` with it).
    public static func pythonCommand(_ pythonArguments: [String], install: Install?, bundlePath: String,
                                     uvCandidates: [String], exists: (String) -> Bool) throws -> Command {
        let cli = pythonArguments
        let bundled = bundledPython(bundlePath: bundlePath)
        if exists(bundled) {
            return Command(executable: bundled, arguments: bundledFlags + cli, bundled: true)
        }
        let nearRoot = rootNextTo(bundlePath: bundlePath)
        let roots = [install?.root, nearRoot].compactMap { $0 }.filter { exists($0 + "/pyproject.toml") }
        let pythons = [install?.python] + roots.map { $0 + "/.venv/bin/python" }
        if let py = pythons.compactMap({ $0 }).first(where: exists) {
            return Command(executable: py, arguments: cli)
        }
        if let root = roots.first, let uv = uvCandidates.first(where: exists) {
            return Command(executable: uv, arguments: ["run", "--quiet", "--project", root, "python"] + cli)
        }
        throw LaunchError.notInstalled
    }

    public static let notInstalledMessage =
        "Tantis could not find its brain. In the Tantis folder, run: make app"

    /// Turn the tail of the brain's log into one plain sentence. `bundled`:
    /// the brain shipped inside the app, so the fix is a fresh download, not
    /// `make app`.
    public static func explain(logTail: String, port: Int, bundled: Bool = false) -> String {
        let t = logTail
        if bundled && (t.contains("No module named") || t.contains("ModuleNotFoundError")
            || t.contains("Library not loaded") || t.contains("code signature")) {
            return "Tantis's built-in brain is damaged. Download Tantis again and replace the app."
        }
        if t.contains("No module named") || t.contains("ModuleNotFoundError") {
            return "The brain's Python setup is incomplete. In the Tantis folder, run: make app"
        }
        if t.contains("already in use") || t.contains("Address already in use") || t.contains("Errno 48") {
            return "Port \(port) is taken by another program. Quit it, or change the brain URL in Settings."
        }
        if t.contains("must be private") {
            return "The folder ~/.tantis is shared with other users. Run: chmod 700 ~/.tantis"
        }
        if t.contains("requires a different Python") || t.contains("SyntaxError") {
            return "The brain needs Python 3.11 or newer. Run: make app"
        }
        let last = t.split(separator: "\n").map { $0.trimmingCharacters(in: .whitespaces) }.last { !$0.isEmpty }
        if let last, !last.isEmpty {
            return "The brain stopped: \(last.prefix(160))"
        }
        return "The brain did not start. See ~/Library/Logs/Tantis/brain.log"
    }
}
