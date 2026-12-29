import AppKit
import AVFoundation
import Combine
import TantisClient
import TantisCore
import Security

/// One executed line and its six clocks (ms), for the popover and History.
struct Step: Identifiable, Codable, Equatable {
    enum Status: String, Codable { case done, active, waiting, todo, failed }
    var id: String  // cmd_id
    var line: String
    var text: String  // plain words: "Typed \"Jev\""
    var status: Status
    var ok = true
    var via = ""
    var see: Double?, send: Double?, think: Double?, act: Double?, app: Double?, check: Double?
    var waitedMs: Double?  // confirmation wait inside Act
    var totalMs: Double { [see, send, think, act, app, check].compactMap { $0 }.reduce(0, +) }
}

struct TaskRecord: Identifiable, Codable, Equatable {
    /// A UUID the app assigns when it first sees the task. Older history.json
    /// records kept the brain's task id here; they still load.
    var id: String
    /// "<brain session>/<task id>": the brain numbers tasks from 1 in every
    /// session, so the raw task id is not unique. Nil in older records.
    var run: String?
    var title: String
    var state: String  // active | queued | done | stopped
    var started: Date
    var ended: Date?
    var mode: String
    var notes: [String] = []
    var steps: [Step] = []
    var duration: Double { (ended ?? Date()).timeIntervalSince(started) }
    var landed: Bool { state == "done" }
}

/// A request waiting for the brain. A string literal is a typed request.
struct PendingText: Equatable, ExpressibleByStringLiteral {
    var text: String
    var replay = false
    init(text: String, replay: Bool = false) {
        self.text = text
        self.replay = replay
    }
    init(stringLiteral value: String) { self.init(text: value) }
}

/// History bookkeeping: brain events land on the record of their own run.
enum TaskBook {
    static func run(session: String?, task: String) -> String { "\(session ?? "")/\(task)" }

    /// Applies a task update; a task first seen gets a new record (fresh
    /// UUID, start time and mode) even when an older run had the same task id.
    static func update(_ t: TaskUpdated, session: String?, mode: String, in tasks: inout [TaskRecord], now: Date = Date()) {
        let key = run(session: session, task: t.task_id)
        if let i = tasks.firstIndex(where: { $0.run == key }) {
            tasks[i].state = t.state
            tasks[i].title = t.title
            if let n = t.notes { tasks[i].notes = n }
            if t.state == "done" || t.state == "stopped" { tasks[i].ended = tasks[i].ended ?? now }
        } else {
            let ended: Date? = t.state == "done" || t.state == "stopped" ? now : nil
            tasks.insert(TaskRecord(id: UUID().uuidString, run: key, title: t.title, state: t.state, started: now, ended: ended,
                                    mode: mode, notes: t.notes ?? []), at: 0)
        }
        tasks = retainingHistory(tasks, session: session)
    }

    /// Keep the newest 200 finished records and this session's unfinished
    /// runs. An unfinished record of an earlier session (the app or the brain
    /// quit mid-task) never finishes, so it counts toward the 200 like a
    /// finished one instead of staying forever.
    static func retainingHistory(_ tasks: [TaskRecord], session: String?) -> [TaskRecord] {
        let prefix = run(session: session, task: "")
        var kept = 0
        return tasks.filter { task in
            if task.state == "active" || task.state == "queued", task.run?.hasPrefix(prefix) ?? false { return true }
            kept += 1
            return kept <= 200
        }
    }

    /// The active task of this session (never a stale record from history).
    static func activeIndex(session: String?, in tasks: [TaskRecord]) -> Int? {
        let prefix = run(session: session, task: "")
        return tasks.firstIndex { $0.state == "active" && ($0.run?.hasPrefix(prefix) ?? false) }
    }

    /// The task to show as running: this session's, or one without a session (sample data).
    static func current(session: String?, in tasks: [TaskRecord]) -> TaskRecord? {
        let prefix = run(session: session, task: "")
        return tasks.first { $0.state == "active" && ($0.run?.hasPrefix(prefix) ?? true) }
    }

    /// Records a finished command as a step of the active task, matching
    /// command ids within that record only.
    static func record(_ step: Step, session: String?, in tasks: inout [TaskRecord]) {
        guard let i = activeIndex(session: session, in: tasks) else { return }
        if let j = tasks[i].steps.firstIndex(where: { $0.id == step.id }) { tasks[i].steps[j] = step } else { tasks[i].steps.append(step) }
    }

    /// The step a clock report belongs to: command ids restart with each
    /// brain session, so only this session's records are searched.
    static func stepIndex(cmd: String, session: String?, in tasks: [TaskRecord]) -> (Int, Int)? {
        let prefix = run(session: session, task: "")
        for i in tasks.indices where tasks[i].run?.hasPrefix(prefix) ?? false {
            if let j = tasks[i].steps.firstIndex(where: { $0.id == cmd }) { return (i, j) }
        }
        return nil
    }
}

enum ConnectionStatus: Equatable { case off, connecting, connected, unreachable(String) }

/// The brain uses Listening between tasks even when the client microphone is closed.
struct MenuBarActivity {
    let label: BuddyState
    let microphoneOpen: Bool

    var displayLabel: BuddyState {
        guard label == .idle || label == .listening else { return label }
        return microphoneOpen ? .listening : .idle
    }

    var isActive: Bool {
        microphoneOpen || label == .thinking || label == .working || label == .waiting
    }
}

/// App-wide state. Settings persist in UserDefaults, history in Application
/// Support, API keys in the Keychain (never in files).
final class AppState: ObservableObject {
    /// Where settings persist. `--self-test` swaps in a throwaway suite before
    /// `shared` is first touched, so a test never changes the user's settings.
    /// Only the app's entry points set it. Tests pass their own store to
    /// `init(store:)` instead: tests run in parallel, and one that swapped this
    /// global changed the settings another test's AppState read.
    static var store = UserDefaults.standard
    /// Where task memory lives; `--self-test` points it at its own folder.
    static var memoryDirectory = MemoryStore.defaultDirectory
    static let shared = AppState(memory: MemoryStore(directory: memoryDirectory))

    @Published var mode: InputMode {
        didSet {
            if mode != oldValue, refused({ mode = oldValue }) { return }  // a new mode needs a new session
            defaults.set(mode.rawValue, forKey: "mode")
            if mode != oldValue, let active = session {
                active.close()
                session = nil
                status = .off
                // Live sends no request that would reconnect: without a new
                // session its open mic would stream to nothing.
                if live { connect() }
            }
        }
    }
    @Published var brainURL: String { didSet { defaults.set(brainURL, forKey: "brainURL") } }
    /// Whatever would restart the brain or open a new session is put back
    /// while a task runs (`taskRunning`): the brain, the setting and what
    /// Settings shows stay the same, whoever asked for the change.
    @Published var provider: String {
        didSet {
            if provider != oldValue, refused({ provider = oldValue }) { return }
            defaults.set(provider, forKey: "provider")
        }
    }
    @Published var model: String {
        didSet {
            if model != oldValue, refused({ model = oldValue }) { return }
            defaults.set(model, forKey: "model")
            typedModel = nil
        }
    }
    private var puttingBack = false
    /// For the `didSet` of such a setting: true when the change is refused, or
    /// is the old value on its way back. @Published runs `didSet` again for
    /// that one, so without the flag it would be refused and put back forever.
    private func refused(_ putBack: () -> Void) -> Bool {
        if puttingBack { return true }
        guard taskRunning else { return false }
        puttingBack = true
        putBack()
        puttingBack = false
        return true
    }
    /// What is typed in a model's name field and not entered with Return yet;
    /// nil: the field shows `model`.
    @Published var typedModel: String?
    @Published var driveConsent: Bool {
        didSet {
            // Without it Drive ends, and the task with it: that is what Stop is for.
            if driveConsent != oldValue, mode == .drive, refused({ driveConsent = oldValue }) { return }
            defaults.set(driveConsent, forKey: "driveConsent")
            if !driveConsent && mode == .drive { mode = .background }
        }
    }
    /// Ask before sending, deleting, paying or entering credentials (default
    /// on). Off: Tantis never asks. Sent to the brain in session.create.
    @Published var confirmRisky: Bool {
        didSet {
            if confirmRisky != oldValue, refused({ confirmRisky = oldValue }) { return }
            defaults.set(confirmRisky, forKey: "confirmRisky")
            session?.autopilotDelay = autopilotDelay
            captureChanged(oldValue != confirmRisky)
        }
    }
    /// "Ask before using Autopilot": count down before it starts (default on).
    @Published var waitBeforeAutopilot: Bool {
        didSet { defaults.set(waitBeforeAutopilot, forKey: "waitBeforeAutopilot"); session?.autopilotDelay = autopilotDelay }
    }
    /// Seconds, the same as a confirmation waits; 0 starts Autopilot at once.
    var autopilotDelay: Double { waitBeforeAutopilot ? Double(countdown) : 0 }
    /// Ask before a "Hidden Lookup" (default on). Off: it looks things up by itself.
    @Published var askBeforeLookup: Bool {
        didSet {
            if askBeforeLookup != oldValue, refused({ askBeforeLookup = oldValue }) { return }
            defaults.set(askBeforeLookup, forKey: "askBeforeLookup")
            session?.askBeforeLookup = askBeforeLookup
        }
    }
    @Published var countdown: Int {
        didSet {
            let clamped = min(10, max(1, countdown))
            if clamped != countdown {
                countdown = clamped
                return
            }
            defaults.set(countdown, forKey: "countdown")
            session?.confirmCountdown = Double(countdown)
            session?.autopilotDelay = autopilotDelay
        }
    }
    @Published var showBuddy: Bool { didSet { defaults.set(showBuddy, forKey: "showBuddy"); overlay.model.visible = showBuddy } }
    @Published var followCursor: Bool { didSet { defaults.set(followCursor, forKey: "followCursor"); overlay.model.followPointer = followCursor } }
    /// Careful (0), normal (0.5) or fast (1). Sent to the brain in session.create.
    @Published var speed: Double {
        didSet {
            if speed != oldValue, refused({ speed = oldValue }) { return }
            defaults.set(speed, forKey: "speed")
            captureChanged(oldValue != speed)
        }
    }
    @Published var letModelSeeTantis: Bool { didSet { defaults.set(letModelSeeTantis, forKey: "seeTantis") } }
    /// Drawings (Settings > General): the model may draw on screen, sees its
    /// own drawings in the frames (on by default, so it can check them), and
    /// the companion glides at this speed.
    @Published var drawingOn: Bool {
        didSet { defaults.set(drawingOn, forKey: "drawingOn"); overlay.drawing.store.setPaused(!drawingOn); overlay.setMarks(drawingOn) }
    }
    @Published var drawingsVisible: Bool {
        didSet {
            if drawingsVisible != oldValue, refused({ drawingsVisible = oldValue }) { return }
            defaults.set(drawingsVisible, forKey: "drawingsVisible")
            overlay.drawing.setVisibleToModel(drawingsVisible)
            captureChanged(oldValue != drawingsVisible)
        }
    }
    @Published var cursorSpeed: Theme.Buddy.Speed {
        didSet { defaults.set(cursorSpeed.rawValue, forKey: "cursorSpeed"); Theme.Buddy.speed = cursorSpeed }
    }
    /// What has a warning sign (Missing.swift).
    @Published var missing: [Missing] = []
    /// The Settings page to show next (a warning sign's button).
    @Published var settingsPane: SettingsView.Pane?
    /// Taller only for a screenshot of a whole page (Shots).
    var settingsHeight: CGFloat = 520
    /// Only for pictures: what the search on "Apply with Simplify" begins with.
    var applySearch = ""
    var localModelProblem: String?
    var localModelChecked = Date.distantPast
    var grants: () -> Missing.Grants = { .now }
    /// `screen` (default): the whole display goes to the model. `app`: Private
    /// mode, only `privateApp`'s windows.
    @Published var captureMode: CaptureMode {
        didSet {
            if captureMode != oldValue, refused({ captureMode = oldValue }) { return }
            defaults.set(captureMode.rawValue, forKey: "captureMode")
            captureChanged(oldValue != captureMode)
        }
    }
    @Published var privateApp: String {
        didSet {
            if privateApp != oldValue, refused({ privateApp = oldValue }) { return }
            defaults.set(privateApp, forKey: "privateApp")
            captureChanged(oldValue != privateApp && captureMode == .app)
        }
    }
    /// The companies the user accepted in the disclosure (what Tantis
    /// sends, and to whom). Stored as a set, so turning Live on or switching
    /// the model to a company not in it asks again before any frame or audio
    /// goes there.
    @Published var consent: Disclosure.Consent {
        didSet { defaults.set(consent.stored, forKey: "disclosureRecipients") }
    }
    /// Live was asked for, but its company is not accepted yet: the
    /// disclosure names it, and accepting turns Live on.
    @Published var wantsLive = false
    /// Who receives data right now (with the Live model while Live is on or asked for).
    var shownRecipients: [String] { recipients(includeLive: live || wantsLive) }
    /// Accepted, and the acceptance covers everyone who would receive data now.
    /// No frame is sent before this (connect() waits for it).
    var disclosureAccepted: Bool { consent.covers(shownRecipients) }
    /// Set when something wanted to connect before the disclosure was accepted.
    @Published var needsDisclosure = false
    /// Shows what would be sent, with its Allow button (set by the app delegate).
    var showDisclosure: () -> Void = {}

    @Published var autoStartBrain: Bool { didSet { defaults.set(autoStartBrain, forKey: "autoStartBrain") } }
    /// Settings > Startup: check GitHub for a signed newer release once a day.
    /// Off by default: until it is on, or the user clicks "Check for Updates...",
    /// Tantis makes no update request. It only tells; it never downloads by itself.
    @Published var updateDaily: Bool { didSet { defaults.set(updateDaily, forKey: "updateDailyCheck") } }
    /// Set by the update controller: one line in the popover when the daily check found a release.
    @Published var updateNote: String?
    /// Told after each brain start (updates: two failures in a row offer the previous version).
    var brainHealth: (Bool) -> Void = { _ in }
    /// The popover's "Download…" on the update note (set by the app delegate).
    var openUpdate: () -> Void = {}
    /// "Voice stays on this Mac": speech-to-text on a local Whisper server (docs/REFERENCE.md: Voice that stays on your Mac).
    @Published var voiceLocal: Bool {
        didSet {
            if voiceLocal != oldValue, refused({ voiceLocal = oldValue }) { return }
            defaults.set(voiceLocal, forKey: "voiceLocal")
        }
    }
    /// Spoken language, ISO 639-1 ("" = detect).
    @Published var voiceLanguage: String {
        didSet {
            if voiceLanguage != oldValue, refused({ voiceLanguage = oldValue }) { return }
            defaults.set(voiceLanguage, forKey: "voiceLanguage")
        }
    }
    /// How much pointer motion counts as "you took control" in Drive and Dry-run.
    @Published var pointerTolerance: PointerTolerance {
        didSet {
            if pointerTolerance != oldValue, refused({ pointerTolerance = oldValue }) { return }
            defaults.set(pointerTolerance.rawValue, forKey: "pointerTolerance")
            if pointerTolerance != oldValue, session != nil { connect() }  // the input tap reads it at session start
        }
    }

    // Spoken replies (Settings > Voice). Applied to the next session.
    @Published var voiceOn: Bool { didSet { defaults.set(voiceOn, forKey: "voiceOn"); speechChanged() } }
    @Published var voiceEngine: SpeechSettings.Engine { didSet { defaults.set(voiceEngine.rawValue, forKey: "voiceEngine"); speechChanged() } }
    @Published var voiceName: String { didSet { defaults.set(voiceName, forKey: "voiceName"); speechChanged() } }
    @Published var voiceRate: Double { didSet { defaults.set(voiceRate, forKey: "voiceRate"); speechChanged() } }

    /// The Live model's voice plays only with Speak replies on (opt-in, off by
    /// default) and never in a quiet session.
    var liveVoice: Bool { voiceOn && !quietSessions }

    var speechSettings: SpeechSettings {
        SpeechSettings(enabled: voiceOn, engine: voiceEngine, voice: voiceName.isEmpty ? nil : voiceName, rate: voiceRate)
    }

    /// The running session keeps its engine; swap it for the new settings.
    func speechChanged() {
        session?.speakLive = liveVoice
        session?.setSpeech(speechSettings, key: { KeychainStore.read(account: "OPENAI_API_KEY") })
    }

    /// "Play a test reply" (Settings > Voice): one fixed line in
    /// the picked voice. No microphone, no brain. The cloud voice sends only
    /// this line to OpenAI, and only with its key saved; otherwise it plays on this Mac.
    static let testReplyText = "Hi, I'm Tantis. Hold the talk keys and tell me what to do."
    var testVoice: SpeechEngine?

    func playTestReply(_ text: String = AppState.testReplyText) {
        testVoice?.stop()
        var s = speechSettings
        s.enabled = true
        testVoice = Speech.make(s, openAIKey: { KeychainStore.read(account: "OPENAI_API_KEY") })
        testVoice?.speak(text)
    }


    /// Shortcuts, microphone and memory (one JSON value in UserDefaults).
    @Published var companion: CompanionSettings {
        didSet {
            companion.save(to: defaults)
            if companion.talk != oldValue.talk || companion.stop != oldValue.stop || companion.open != oldValue.open {
                shortcutsChanged?()
            }
            if companion.memoryEnabled != oldValue.memoryEnabled { sendMemory() }
        }
    }
    /// Set by the app delegate: re-register the global shortcuts.
    var shortcutsChanged: (() -> Void)?
    /// A shortcut another app or macOS already holds, in plain words.
    @Published var shortcutNote: String?
    /// Why the open shortcut does not work on this Mac (set when shortcuts
    /// are registered); nil when it works. Settings shows it.
    @Published var openShortcutNote: String?
    /// The open shortcut, only when it works on this Mac.
    var workingOpenShortcut: Shortcut? { openShortcutNote == nil ? companion.open : nil }
    /// Set on the launch where a saved ⌃Space was changed to ⌃⇧Space.
    @Published var talkMovedNote: String?
    /// The latest answer Tantis gave in words (Copy / Insert).
    @Published var answer: String?
    private(set) var answerPhotos: AnswerPhotos?
    @Published var answerNote: String?
    /// The card holds what went wrong (an error, a lost connection), not an
    /// answer: it says so and offers no Insert.
    @Published var answerIsProblem = false
    /// Tries the brain again by itself after the connection drops.
    let reconnectPolicy = ReconnectPolicy()
    /// The try in progress after a drop; 0 when connected or not recovering.
    private(set) var reconnectAttempt = 0
    /// The brain restarts for a setting the user changed: its connection
    /// drops on purpose, so nothing is said until it is ready again.
    var restartingBrain = false
    /// A task was running when the connection dropped.
    private var taskDropped = false
    private var reconnectWork: DispatchWorkItem?
    /// Quiet tries so far while the brain is not there (tryAgainQuietly).
    private var quietTries = 0
    let memory: MemoryStore
    let loginItem: LaunchAtLogin
    let microphones: AudioInputListing
    var pasteboard: PasteboardWriting = SystemPasteboard()

    @Published var status: ConnectionStatus = .off
    @Published var label: BuddyState = .idle
    @Published var tasks: [TaskRecord] = []
    @Published var draft = "" { didSet { if draft != oldValue, !draft.isEmpty { session?.look() } } }
    @Published var listening = false { didSet { overlay.model.microphoneOpen = listening || live } }
    @Published var live = false { didSet { overlay.model.microphoneOpen = listening || live } }
    @Published var liveDetail: String?
    /// The model that transcribes on this Mac (LocalSpeechModel id); "" = in the cloud.
    @Published var speechModel: String {
        didSet {
            guard speechModel != oldValue else { return }
            if refused({ speechModel = oldValue }) { return }
            defaults.set(speechModel, forKey: "speechModel")
            if live { endLive(notify: true) }  // it may now hear through another company: turned on again by hand
            applyBrainSettings()
        }
    }
    /// Percent of the GPU a model on this Mac may use (src/tantis/gpu_limit.py).
    @Published var gpuLimit: Int {
        didSet {
            guard oldValue != gpuLimit else { return }
            if refused({ gpuLimit = oldValue }) { return }
            defaults.set(gpuLimit, forKey: "gpuLimit")
            if provider == "Local" { applyBrainSettings() }
        }
    }
    /// This Mac's chip and memory, read once.
    let mac = MacInfo.current
    /// The model set (Settings > Models): which local models work together.
    /// Saved once chosen; until then this Mac's recommended one.
    @Published var modelSet: String {
        didSet {
            guard oldValue != modelSet else { return }
            if refused({ modelSet = oldValue }) { return }
            defaults.set(modelSet, forKey: "modelSet")
            if provider == "Local" { applyBrainSettings() }
        }
    }
    var chosenSet: ModelSets.ModelSet { ModelSets.chosen(stored: modelSet, memoryGB: mac.memoryGB) }
    /// Problems (maths, code) go to a bigger local model that thinks first.
    @Published var solverOn: Bool {
        didSet {
            guard oldValue != solverOn else { return }
            if refused({ solverOn = oldValue }) { return }
            defaults.set(solverOn, forKey: "solverOn")
            if provider == "Local" { applyBrainSettings() }
        }
    }
    /// What Live on this Mac acts on. The brain restarts with it, so Live ends.
    @Published var liveHears: BrainLaunch.LiveHears {
        didSet {
            guard oldValue != liveHears else { return }
            if refused({ liveHears = oldValue }) { return }
            defaults.set(liveHears.rawValue, forKey: "liveHears")
            if live { endLive(notify: true) }
            applyBrainSettings()
        }
    }
    @Published var liveProvider: String { didSet { defaults.set(liveProvider, forKey: "liveProvider") } }
    /// One line about the brain: who runs it, or what went wrong, in plain words.
    @Published var brainNote: String?
    /// "Use my ChatGPT plan": is the user's Codex CLI there and signed in (category only).
    @Published var chatgptSignIn: ChatGPTPlan.SignIn = .unchecked
    /// The first-run dry run: nil = not run, else what happened.
    @Published var demo: DemoState = .idle

    enum DemoState: Equatable { case idle, running, done(planned: Int, said: String), failed(String) }

    let defaults: UserDefaults
    let overlay = OverlayController()
    let brain = BrainProcess()
    /// Keychain read for the brain we start; `--self-test` reads nothing.
    var brainKeys: ([String]) -> [String: String] = { KeychainStore.keys(for: $0) }
    /// Is a key saved for this account (existence only); `--shot` answers without the Keychain.
    var keyIsSaved: (String) -> Bool = { AppState.keyPresence.has($0) }
    /// Remembered for a few seconds: the popover's model card asks on every redraw.
    static let keyPresence = KeyPresence(lookup: { KeychainStore.has(account: $0) })
    /// `--self-test` sessions: no screen capture (plain gray frames instead),
    /// no input tap, no Drop flight and no voice, so its dry run asks for no
    /// permission, records nothing, draws nothing on screen and stays silent.
    var quietSessions = false
    var pendingText: [PendingText] = []
    var forcedMode: InputMode?
    var session: ClientSession?
    var mic = MicStreamer()  // replaced in tests
    private var talkHeldSince = Date.distantPast
    var audioSeq: UInt32 = 0
    var confirmStarted: [String: Date] = [:]
    /// The brain session task and command ids belong to (set on connect).
    var brainSession: String?

    /// `store`: where settings persist (default: `AppState.store`, read once here).
    init(store: UserDefaults = AppState.store, memory: MemoryStore = MemoryStore(),
         loginItem: LaunchAtLogin = LaunchAtLogin(), microphones: AudioInputListing = CoreAudioInputs()) {
        self.defaults = store
        self.memory = memory
        self.loginItem = loginItem
        self.microphones = microphones
        let d = store
        // Not ⌃Space on a Mac where macOS switches the input source on it: the
        // default, and a saved ⌃Space once (the popover says so). Sample and
        // self-test settings keep the plain default.
        var talkMoved = false
        if d === UserDefaults.standard {
            let loaded = CompanionSettings.load(from: d, symbolicHotKeys: AppState.symbolicHotKeys,
                                                keyboardSources: AppState.keyboardSources)
            companion = loaded.settings
            talkMoved = loaded.moved
        } else {
            companion = CompanionSettings.load(from: d)
        }
        mode = InputMode(rawValue: d.string(forKey: "mode") ?? "") ?? .background
        brainURL = d.string(forKey: "brainURL") ?? Tantis.defaultBrainURL
        provider = d.string(forKey: "provider") ?? BrainLaunch.localName
        model = d.string(forKey: "model") ?? BrainLaunch.provider(named: d.string(forKey: "provider") ?? BrainLaunch.localName).defaultModel
        driveConsent = d.bool(forKey: "driveConsent")
        confirmRisky = d.object(forKey: "confirmRisky") as? Bool ?? true
        waitBeforeAutopilot = d.object(forKey: "waitBeforeAutopilot") as? Bool ?? true
        askBeforeLookup = d.object(forKey: "askBeforeLookup") as? Bool ?? true
        let storedCountdown = d.object(forKey: "countdown") as? Int ?? 3
        countdown = min(10, max(1, storedCountdown))
        showBuddy = d.object(forKey: "showBuddy") as? Bool ?? true
        followCursor = d.object(forKey: "followCursor") as? Bool ?? true
        speed = d.object(forKey: "speed") as? Double ?? 0.5
        letModelSeeTantis = d.bool(forKey: "seeTantis")
        drawingOn = d.object(forKey: "drawingOn") as? Bool ?? true
        drawingsVisible = d.object(forKey: "drawingsVisible") as? Bool ?? true
        cursorSpeed = Theme.Buddy.Speed(rawValue: d.string(forKey: "cursorSpeed") ?? "") ?? .normal
        captureMode = CaptureMode(rawValue: d.string(forKey: "captureMode") ?? "") ?? .defaultMode
        privateApp = d.string(forKey: "privateApp") ?? ""
        consent = Disclosure.Consent()
        speechModel = LocalSpeechModel.named(d.string(forKey: "speechModel"))?.id ?? ""
        gpuLimit = BrainLaunch.gpuLimits.contains(d.integer(forKey: "gpuLimit")) ? d.integer(forKey: "gpuLimit") : BrainLaunch.gpuLimits[0]
        solverOn = d.object(forKey: "solverOn") as? Bool ?? true
        modelSet = ModelSets.chosen(stored: d.string(forKey: "modelSet"), memoryGB: MacInfo.current.memoryGB).id
        liveHears = BrainLaunch.LiveHears(rawValue: d.string(forKey: "liveHears") ?? "") ?? .meant
        liveProvider = LiveProviders.forApp(d.string(forKey: "liveProvider"))
        autoStartBrain = d.object(forKey: "autoStartBrain") as? Bool ?? true
        updateDaily = d.bool(forKey: "updateDailyCheck")  // off unless turned on
        voiceLocal = d.bool(forKey: "voiceLocal")
        voiceLanguage = d.string(forKey: "voiceLanguage") ?? ""
        // Answers are written on screen; speaking them is opt-in (off until turned on).
        voiceOn = d.object(forKey: "voiceOn") as? Bool ?? false
        voiceEngine = SpeechSettings.Engine(rawValue: d.string(forKey: "voiceEngine") ?? "") ?? .system  // cloud is opt-in
        voiceName = d.string(forKey: "voiceName") ?? ""
        voiceRate = d.object(forKey: "voiceRate") as? Double ?? 0.5
        pointerTolerance = PointerTolerance(rawValue: d.string(forKey: "pointerTolerance") ?? "") ?? .standard
        tasks = HistoryStore.load(for: defaults)
        // Before the set existed a plain flag was stored. An old `true`
        // counts as accepted for the current recipients (Live off): turning
        // Live on, or a new company, asks again.
        consent = Disclosure.Consent.load(stored: d.stringArray(forKey: "disclosureRecipients"),
                                          legacyAccepted: d.bool(forKey: "disclosureAccepted"),
                                          legacyRecipients: { self.recipients(includeLive: false) })
        if d.object(forKey: "disclosureAccepted") != nil {
            d.set(consent.stored, forKey: "disclosureRecipients")
            d.removeObject(forKey: "disclosureAccepted")
        }
        if talkMoved { talkMovedNote = SystemShortcuts.movedNote() }
        Theme.Buddy.speed = cursorSpeed  // didSet does not run in init
        overlay.drawing.setVisibleToModel(drawingsVisible)
        if !drawingOn { overlay.drawing.store.setPaused(true); overlay.setMarks(false) }
    }

    /// macOS's own shortcut table and enabled keyboards (read-only preferences).
    static var symbolicHotKeys: [String: Any]? {
        UserDefaults(suiteName: "com.apple.symbolichotkeys")?.dictionary(forKey: "AppleSymbolicHotKeys")
    }
    static var keyboardSources: Int {
        SystemShortcuts.keyboardSources(
            UserDefaults(suiteName: "com.apple.HIToolbox")?.array(forKey: "AppleEnabledInputSources") as? [[String: Any]])
    }

    var providerSpec: String { BrainLaunch.spec(provider: provider, model: model) }

    /// Voice flags for the brain we start (a brain someone else runs keeps its own).
    /// The voice is set to stay on this Mac: the Whisper server or a speech
    /// model downloaded in Settings > Voice. Live then runs on this Mac too.
    var voiceKeptLocal: Bool { voiceLocal || !speechModel.isEmpty }
    /// What Live talks to now: nothing but this Mac while the voice stays here.
    var liveSpec: String { LiveProviders.forApp(liveProvider, voiceLocal: voiceKeptLocal || voiceStaysLocal) }
    var brainArguments: [String] {
        BrainLaunch.Voice(local: voiceLocal, language: voiceLanguage, model: speechModel).serveArguments
            + BrainLaunch.deciderArguments(provider: provider)
            + BrainLaunch.gpuArguments(provider: provider, percent: gpuLimit)
            + BrainLaunch.solverArguments(provider: provider, on: solverOn, solvers: chosenSet.solvers)
            + (voiceKeptLocal ? liveHears.serveArguments : [])
    }

    /// What the connected brain says about its speech-to-text
    /// (`session.created.voice_local`); nil before it says so or for an older brain.
    @Published var brainReportsVoiceLocal: Bool?

    /// True only when the connected brain reported that the voice stays on
    /// this Mac: what the disclosure says, and what drops the Live model's
    /// company from the recipients. The setting alone never counts.
    var voiceStaysLocal: Bool { BrainLaunch.Voice.staysLocal(brainReported: brainReportsVoiceLocal) }

    /// "Voice stays on this Mac" turned on or off: who hears the microphone in
    /// Live changes with it, so Live ends; then restart our brain.
    func setVoiceLocal(_ on: Bool) {
        guard !taskRunning else { return }
        voiceLocal = on
        if live { endLive(notify: true) }
        applyBrainSettings()
    }

    // MARK: - What leaves the Mac

    /// Who receives data: the model's company, the Live model's (only while
    /// Live is on), and OpenAI when its key is saved (speech-to-text and the
    /// safety check).
    func recipients(includeLive: Bool) -> [String] {
        Disclosure.recipients(provider: provider, model: model, liveProvider: includeLive ? liveSpec : nil,
                              openAIKey: KeychainStore.has(account: "OPENAI_API_KEY"), localBaseURL: localBaseURL,
                              voiceLocal: voiceStaysLocal)
    }

    /// Where the Local (Ollama) model runs, as the brain will read it.
    var localBaseURL: String? { brainBaseURL(vendor: "ollama") }

    /// A vendor's custom base URL as the brain will read it (environment, then
    /// its config file); nil for the company's own API. 
    func brainBaseURL(vendor: String) -> String? {
        let config = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".config/tantis/config.toml")
        return Disclosure.baseURL(vendor: vendor, env: ProcessInfo.processInfo.environment,
                                  configText: try? String(contentsOf: config, encoding: .utf8))
    }

    /// Who receives per-app notes (the planner only), named like the disclosure.
    var notesRecipient: String? {
        Disclosure.notesRecipient(provider: provider, model: model, localBaseURL: localBaseURL)
    }

    var disclosureText: String {
        Disclosure.firstRun(recipients: shownRecipients, voiceLocal: voiceStaysLocal, memoryOn: companion.memoryEnabled)
    }

    /// The app Private mode shares, nil when none is picked.
    var sharedApp: String? { privateApp.isEmpty ? nil : privateApp }

    var menuBarActivity: MenuBarActivity {
        MenuBarActivity(label: status == .connected ? label : .idle, microphoneOpen: listening || live)
    }

    /// The streaming indicator line, while connected.
    var sendingText: String {
        Disclosure.indicator(capture: captureMode, targetApp: sharedApp, recipients: recipients(includeLive: live),
                             active: menuBarActivity.isActive, voiceLocal: voiceStaysLocal)
    }

    /// Apps Private mode can share: running apps with a Dock icon, not Tantis.
    static func shareableApps() -> [String] {
        let own = ProcessInfo.processInfo.processIdentifier
        let names = NSWorkspace.shared.runningApplications
            .filter { $0.activationPolicy == .regular && $0.processIdentifier != own }
            .compactMap(\.localizedName)
        return Array(Set(names)).sorted { $0.localizedCaseInsensitiveCompare($1) == .orderedAscending }
    }

    /// A capture change takes effect on a fresh session.
    func captureChanged(_ changed: Bool) {
        guard changed, session != nil else { return }
        connect()
    }

    func acceptDisclosure() {
        let wanted = needsDisclosure  // something tried to connect before
        let liveWanted = wantsLive
        consent.accept(shownRecipients)
        needsDisclosure = false
        wantsLive = false
        refreshMissing()
        if liveWanted {
            setLive(true)  // connects too when needed
        } else if wanted || !pendingText.isEmpty || demo == .running {
            connect()
        }
    }

    /// Shown under the disclosure when it comes back: the companies added
    /// since the user last agreed (nil on the first run).
    var disclosureNewLine: String? {
        consent.accepted == nil ? nil : Disclosure.newRecipientsLine(consent.unaccepted(shownRecipients))
    }

    var menuBarTitle: String {
        Disclosure.menuBarTitle(capture: captureMode, targetApp: sharedApp, recipients: recipients(includeLive: live),
                                active: menuBarActivity.isActive)
    }

    /// What the session gets: Demo forces dry run whatever the mode switch says.
    var effectiveMode: InputMode {
        BrainLaunch.effectiveMode(requested: forcedMode ?? mode, provider: provider, driveConsent: driveConsent)
    }

    /// Keychain accounts handed to the brain we start, as environment variables
    /// of that process only: the selected provider's, the Live model's, and
    /// OpenAI's (speech-to-text, safety checker). Read only for our own brain.
    var keyAccountsForBrain: [String] {
        BrainLaunch.brainKeyAccounts(provider: provider, liveProvider: LiveProviders.forApp(liveProvider))
    }

    /// What to say when the app uses a brain it did not start.
    var externalBrainNote: String {
        let account = BrainLaunch.provider(named: provider).keyAccount
        return BrainLaunch.externalBrainNote(brainURL: brainURL, provider: provider,
                                             keySaved: account.map { KeychainStore.has(account: $0) } ?? false)
    }

    /// Plain-words check before a real run: does the picked provider have a key?
    var missingKey: String? {
        let p = BrainLaunch.provider(named: provider)
        guard let account = p.keyAccount, !KeychainStore.has(account: account) else { return nil }
        return "\(p.name) needs a key. Paste it in Settings > Models."
    }

    /// The running task of this session. Not one that an earlier session never
    /// finished (the app quit in the middle of it): the popover drew that one
    /// anew four times a second for hours, also while closed (21 December).
    var current: TaskRecord? { TaskBook.current(session: brainSession, in: tasks) }
    var recent: [TaskRecord] { Array(tasks.filter { $0.state != "active" }.prefix(3)) }

    /// A task is on, so nothing may restart the brain: it would be lost. This
    /// is the brain's last label: thinking, waiting for an answer, or working,
    /// also in the minutes of writing after the last press. Not the task list,
    /// where a task that nothing runs can stay "active". Never without a
    /// connected brain (changing the model may be the cure), nor after Stop,
    /// also when the brain does not answer it.
    var taskRunning: Bool {
        status == .connected && session?.stopped != true && [.thinking, .working, .waiting].contains(label)
    }

    // MARK: - Session

    private var connectionAttempt = UUID()

    /// Start the local brain if needed (and allowed), then open the session.
    func connect() {
        reconnectWork?.cancel()  // a connect now replaces a scheduled retry
        reconnectWork = nil
        let attempt = UUID()
        connectionAttempt = attempt
        session?.close()
        session = nil
        brainReportsVoiceLocal = nil  // the next brain says for itself
        label = .idle  // and what it is doing
        // Nothing is captured or sent before the user accepted the disclosure.
        guard disclosureAccepted else {
            status = .off
            needsDisclosure = true
            refreshMissing()
            // At launch the warning sign is enough; a request says why nothing happens.
            if !pendingText.isEmpty || demo == .running { showDisclosure() }
            return
        }
        guard let url = BrainLaunch.sessionURL(brainURL) else {
            let why = "Enter a valid ws:// or wss:// address in Settings > Brain."
            status = .unreachable(why)
            brainNote = why
            failPending(why)
            endLiveWithoutSession()
            return
        }
        status = .connecting
        guard autoStartBrain, BrainLaunch.localEndpoint(url.absoluteString) != nil else {
            brainNote = brain.running ? nil : externalBrainNote  // keys are never pushed to a brain we did not start
            openSession(at: url)
            return
        }
        brainNote = brain.running ? nil : "Starting the brain"
        ensureBrain(url.absoluteString) { [weak self] outcome in
            // A newer connect() owns the session now; this completion is stale.
            guard let self, self.connectionAttempt == attempt else { return }
            // A quiet try is still the same failed start (the updater counts them).
            if case .failed = outcome { if self.quietTries == 0 { self.brainHealth(false) } } else if outcome == .started { self.brainHealth(true) }
            switch outcome {
            case .started:
                self.brainNote = nil
                self.openSession(at: url)
            case .alreadyRunning:
                self.brainNote = self.brain.running ? nil : self.externalBrainNote
                self.openSession(at: url)
            case .failed(let why):
                self.restartingBrain = false
                self.brainNote = why
                self.status = .unreachable(why)
                self.failPending(why)
                self.endLiveWithoutSession()
                if self.reconnectAttempt > 0 { self.recover(after: why) }  // a retry that failed: the next one
                else if why != BrainLaunch.notInstalledMessage { self.tryAgainQuietly() }
            }
        }
    }

    /// Starts the brain we own (or finds one running), then calls `done` on
    /// the main queue; replaced in tests so no real brain starts.
    lazy var ensureBrain: (String, @escaping (BrainProcess.Outcome) -> Void) -> Void = { [unowned self] url, done in
        let accounts = self.keyAccountsForBrain
        let read = self.brainKeys
        self.brain.ensure(brainURL: url, providerSpec: self.providerSpec, arguments: self.brainArguments,
                          keys: { read(accounts) }, done: done)
    }

    /// No session can open (the brain did not start, for example after a
    /// mode change reconnected Live): Live turns off and closes the mic
    /// instead of showing Listening with audio going nowhere.
    private func endLiveWithoutSession() {
        guard live else { return }
        endLive(notify: false)
        overlay.model.showError("No brain to talk to: Live is off")
    }

    /// A key or the model changed: restart the brain we started so it picks them up.
    func brainSettingsChanged() {
        guard !taskRunning else { return }
        switch BrainLaunch.settingsChange(brainRunning: brain.running, sessionOpen: session != nil) {
        case .nothing:
            return
        case .reconnect:
            connect()  // re-apply the effective mode (Demo = dry run)
        case .restart:
            restartingBrain = true
            DispatchQueue.global().async { [self] in
                brain.stop()
                DispatchQueue.main.async { self.connect() }
            }
        }
    }

    /// A model picked in Settings.
    func pickModel(provider: String, model: String) {
        guard !taskRunning, self.provider != provider || self.model != model else { return }
        self.provider = provider
        self.model = model
        applyBrainSettings()
        refreshMissing()
    }

    /// Return in a model's name field. While a task runs, the name stays typed
    /// in the field, to be entered afterwards.
    func enterTypedModel() {
        guard !taskRunning else { return }
        if let typed = typedModel { model = typed }
        typedModel = nil
        applyBrainSettings()
    }

    /// Applies a provider or model change; replaced in tests to count calls.
    lazy var applyBrainSettings: () -> Void = { [unowned self] in self.brainSettingsChanged() }

    func failPending(_ why: String) {
        pendingText.removeAll()
        if endsWhenConnected {  // spoken and let go: nothing will take it now. Keys that are still down go on.
            endsWhenConnected = false
            held.begin(holding: false)
            overlay.model.showError("Tantis was not ready. Try again.")
        }
        if demo == .running {
            demo = .failed(why)
            forcedMode = nil  // the next session uses the mode the user picked
        }
    }

    func openSession(at url: URL) {
        session?.close()
        var cfg = SessionConfig()
        cfg.brainURL = url
        cfg.mode = effectiveMode
        cfg.driveConsent = driveConsent
        cfg.captureMode = captureMode
        cfg.targetApp = captureMode == .app ? sharedApp : nil  // Private mode: input and capture stay in that app
        cfg.confirmations = confirmRisky
        cfg.pace = Pace(speed: speed)
        cfg.confirmCountdown = Double(countdown)
        cfg.autopilotDelay = autopilotDelay
        cfg.askBeforeLookup = askBeforeLookup
        cfg.captureEnabled = disclosureAccepted
        cfg.captureOnDemand = true
        cfg.pointerTolerance = pointerTolerance
        cfg.capture.includeOwnWindows = letModelSeeTantis
        overlay.setVisibleToCapture(letModelSeeTantis)
        cfg.drawingsVisible = drawingsVisible
        overlay.drawing.setVisibleToModel(drawingsVisible)
        cfg.speakLive = liveVoice
        cfg.speech = speechSettings
        // Read only when the cloud voice is picked; it stays in this process.
        cfg.speechKey = { KeychainStore.read(account: "OPENAI_API_KEY") }
        if quietSessions {
            cfg.captureEnabled = false
            cfg.blankFrames = true
            cfg.inputTap = false
            cfg.flyToTargets = false
            cfg.speakLive = false
            cfg.speech = nil  // silent: no spoken `say`, no Keychain read for a cloud voice
            cfg.speechKey = { nil }
        }
        let s = ClientSession(config: cfg, overlay: overlay)
        wire(s)
        status = .connecting
        session = s
        s.start()
    }

    /// What the app does with a session's events. Separate from opening it,
    /// so tests can drive a session that never connects anywhere.
    func wire(_ s: ClientSession) {
        s.events.connected = { [weak self, weak s] created in
            guard let self, let s, self.session === s else { return }
            self.status = .connected
            self.brainSession = created.session
            self.brainReportsVoiceLocal = created.voice_local
            self.quietTries = 0
            self.rememberedTaskIDs.removeAll()
            self.sendMemory()  // before any queued request, so its plan gets it
            let queued = self.pendingText
            self.pendingText.removeAll()
            queued.forEach { self.session?.sendText($0.text, replay: $0.replay) }
            self.sendHeldAudio(to: s)
            if self.reconnectAttempt > 0 || self.restartingBrain {  // back after a drop or a restart: say so
                self.reconnectAttempt = 0
                self.restartingBrain = false
                let n = CompanionNotice.ready(taskStopped: self.taskDropped)
                self.taskDropped = false
                // Good news, not a problem: it is not kept in the popover.
                self.overlay.model.set(state: .done, text: n.short)
                self.overlay.model.say(n.full)
            }
            // A reconnect keeps Live on, but only with a company the user accepted.
            if self.live {
                if self.consent.covers(self.recipients(includeLive: true)) { s.startLive(provider: self.liveSpec) } else { self.endLive(notify: false) }
            }
        }
        s.events.disconnected = { [weak self, weak s] why in
            // A session we closed on purpose (reconnect, demo) reports late; ignore it.
            guard let self, let s, self.session === s else { return }
            // A connection that was up recovers out loud. One that never
            // opened (the first after opening the app) is tried again
            // quietly, but a session Tantis itself refused (Drive without
            // Input Monitoring) would only fail again.
            if self.status == .connected { self.taskDropped = self.taskDropped || s.busy }
            if self.restartingBrain {  // on purpose: connect() follows
                self.status = .connecting
                self.failPending(why)
                if self.live { self.endLive(notify: false) }
                return
            }
            let lost = self.status == .connected || self.reconnectAttempt > 0
            self.status = .unreachable(why)
            self.failPending(why)
            if self.live { self.endLive(notify: false) }
            if lost { self.recover(after: why) } else if why != ClientSession.needsInputMonitoring { self.tryAgainQuietly() }
        }
        s.events.liveState = { [weak self, weak s] l in
            guard let self, let s, self.session === s else { return }
            self.liveDetail = l.error ?? (l.provider == LiveProviders.onThisMac ? "Listening on this Mac" : nil) ?? l.provider.map { "\($0.split(separator: ":").last ?? "") · \(Int((l.fps ?? 1).rounded())) fps" }
            if !l.on && self.live { self.endLive(notify: false) }
        }
        s.events.say = { [weak self] text in
            self?.demoSaid = text
            self?.showAnswer(text)
        }
        s.events.label = { [weak self] l in self?.label = BuddyState(label: l.label) }
        s.events.task = { [weak self] t in self?.taskUpdated(t) }
        s.events.commandDone = { [weak self] c, out in
            if c.line.hasPrefix("type ") { self?.insertFinished(ok: out.ok, dryRun: c.mode == InputMode.dryRun.rawValue) }
            self?.commandDone(c, out)
        }
        s.events.error = { [weak self] e in
            if e.code == "insert" || e.code == "bad_event" { self?.insertFinished(ok: false, dryRun: false) }
            // The overlay shows the short line (ClientSession); when that
            // line could not say it all, the card has the whole reason.
            let n = CompanionNotice.error(code: e.code, message: e.message)
            if n.full != n.short { self?.showProblem(n.full) }
        }
        s.events.clock = { [weak self] c in self?.clock(c) }
        s.events.screenLost = { [weak self, weak s] in
            guard let self, let s, self.session === s else { return }
            // A new session captures the display that is there now.
            let working = self.current != nil
            self.connect()
            if working { self.overlay.model.showError("The display changed. Ask again.") }
        }
        s.events.log = { NSLog("Tantis: %@", $0) }
    }

    /// `replay`: History's "Replay in Dry-run". The title may have been written
    /// by the model or the Live model, so the brain starts it as a model task
    /// (origin "model") and it never becomes a remembered task or preference.
    func ask(_ text: String, replay: Bool = false) {
        let t = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !t.isEmpty else { return }
        overlay.model.clearConversation()
        if let session, status == .connected, disclosureAccepted {
            session.sendText(t, replay: replay)  // also resumes input after a stop
        } else {
            // Sent once the session is up (the brain may take a few seconds to start).
            pendingText.append(PendingText(text: t, replay: replay))
            if status != .connecting { connect() }
        }
        draft = ""
    }

    /// History's "Replay in Dry-run". Not while a task runs: the mode would
    /// stay as it is, and the replay would act for real.
    func replayInDryRun(_ title: String) {
        guard !taskRunning else { return }
        mode = .dryRun
        ask(title, replay: true)  // never remembered: the title may be model text
    }

    // MARK: - First-run dry run

    var demoSaid = ""
    var demoTaskID: String?

    /// The Demo model: the scripted model, no key, no network.
    func useDemoModel() {
        provider = "Demo"
        model = BrainLaunch.provider(named: "Demo").defaultModel
    }

    /// A safe first run: a dry-run session (nothing is posted to any app) with
    /// the picked model, or the scripted Demo model when no key is set.
    func runDemo() {
        if let missing = missingKey {
            demo = .failed(missing + "")
            return
        }
        demo = .running
        demoSaid = ""
        demoTaskID = nil
        forcedMode = .dryRun
        pendingText = ["Find the most obvious button on screen and say what it does. Dry run: do not change anything."]
        connect()
    }

    /// Called from task updates; finishes the demo and returns to the chosen mode.
    func demoProgress(_ t: TaskUpdated) {
        guard demo == .running else { return }
        if demoTaskID == nil { demoTaskID = t.task_id }
        guard t.task_id == demoTaskID, t.state == "done" || t.state == "stopped" else { return }
        let key = TaskBook.run(session: brainSession, task: t.task_id)
        let planned = tasks.first { $0.run == key }?.steps.count ?? 0
        demo = t.state == "done" ? .done(planned: planned, said: demoSaid)
            : .failed(t.notes?.last ?? "The dry run stopped before it finished.")
        forcedMode = nil
        connect()
    }

    func stop() {
        pendingText.removeAll()  // a request still waiting for the brain is dropped too
        session?.userStop()
        objectWillChange.send()  // `taskRunning` follows at once, also if the brain says nothing
    }

    // MARK: - Live

    /// Live on: the mic stays open, for the live model or, with the voice kept
    /// on this Mac, for the brain alone. Both act through the same safety gate
    /// and modes. Nothing of Live runs while this switch is off.
    func setLive(_ on: Bool) {
        if on == live { return }
        if !on { wantsLive = false; endLive(notify: true); return }
        // The Live model's company must be in what the user accepted; if it
        // is new, ask first (accepting turns Live on). No audio or frame before.
        guard consent.covers(recipients(includeLive: true)) else {
            wantsLive = true
            needsDisclosure = true
            showDisclosure()
            return
        }
        if listening { stopListening() }
        live = true
        liveDetail = "Starting"
        openMicrophone(ready: {}, failed: { [weak self] in self?.endLive(notify: true) })
        guard live else { return }  // it failed at once
        if let session, status == .connected { session.startLive(provider: liveSpec) } else if status != .connecting { connect() }
        overlay.model.set(state: .listening)
    }

    func endLive(notify: Bool) {
        guard live else { return }
        live = false
        liveDetail = nil
        mic.stop()
        if notify { session?.stopLive() }
        overlay.model.setMicLevel(0)
        overlay.model.set(state: .idle)
    }

    /// The press of the talk keys stopped what Tantis was doing.
    private var talkStopped = false

    /// The words of a recording that began before the brain was there.
    let held = HeldAudio()
    /// ... and its keys are up already: its end goes out right behind it.
    private var endsWhenConnected = false

    private func sendHeldAudio(to s: ClientSession) {
        guard held.isHolding else { return }
        held.send { [self] in
            audioSeq &+= 1
            s.sendAudio($0, seq: audioSeq)
        }
        if endsWhenConnected { s.endAudio() } else if overlay.model.labelText == BuddyModel.startingUp { overlay.model.set(state: .listening) }
        endsWhenConnected = false
    }

    /// Push to talk: hold ⌃Space. Whatever was asked before stops at the press.
    /// In Live mode the mic is already open, and the press only stops.
    func startListening() {
        session?.stopSpeaking()  // the talk shortcut silences Tantis at once
        guard !listening else { return }
        if live { session?.talkStarted(); return }
        guard disclosureAccepted else { needsDisclosure = true; showDisclosure(); return }
        // Not while it is being opened: that would begin all over again.
        if status != .connecting, session == nil || status != .connected { connect() }
        endsWhenConnected = false
        held.begin(holding: status != .connected)
        session?.look()  // the screen, from this very press
        // A question on screen ("Quit Messages?") stays: what is said now answers it.
        let answering = overlay.model.asksAloud
        talkStopped = session?.talkStarted() == true
        // Typed, and still waiting for the brain: it gives way too.
        if demo != .running, !pendingText.isEmpty { pendingText.removeAll(); talkStopped = true }
        session?.resumeInput()
        listening = true
        talkHeldSince = Date()
        NSLog("Tantis: talk keys down, brain %@", status == .connected ? "connected" : "still starting")
        if answering {
            overlay.model.hoverConfirm(true)  // its countdown waits for the words
        } else {
            overlay.model.clearConversation()
        }
        // "Listening" shows once the microphone hears, not before.
        overlay.model.microphoneOpeningSince = BuddyModel.now
        openMicrophone(ready: { [weak self] in
            self?.overlay.model.microphoneOpeningSince = nil
            guard let self, self.listening, self.overlay.model.confirm == nil else { return }
            self.overlay.model.set(state: .listening, text: self.held.isHolding ? BuddyModel.startingUp : nil)
        }, failed: { [weak self] in
            self?.overlay.model.microphoneOpeningSince = nil
            self?.listening = false
            self?.held.begin(holding: false)
        })
    }

    /// Opens the microphone in the background, so a sound system that does not
    /// answer never holds up the app. `failed` runs before the error is shown.
    private func openMicrophone(ready: @escaping () -> Void, failed: @escaping () -> Void) {
        mic.onLevel = { [weak self] lv in DispatchQueue.main.async { self?.overlay.model.setMicLevel(lv) } }
        mic.onChunk = { [weak self] c in
            guard let self, !self.held.keep(c) else { return }
            self.audioSeq &+= 1
            self.session?.sendAudio(c, seq: self.audioSeq)
        }
        // The saved microphone when it is connected; nil = system default.
        let uid = companion.microphoneUID, inputs = microphones
        mic.device = { uid == nil ? nil : MicrophoneChoice.resolve(uid: uid, in: inputs.inputDevices())?.id }
        mic.onReady = ready
        mic.onFailure = { [weak self] error in
            failed()
            self?.overlay.model.setMicLevel(0)
            self?.overlay.model.showError(Self.microphoneProblem(error))
        }
        mic.start()
    }

    static func microphoneProblem(_ error: Error) -> String {
        switch error as? MicStreamer.MicError {
        case .noAnswer: return "Microphone not answering. Try again."
        case .stuck: return "Microphone stuck. Reopen Tantis."
        default: return "Microphone unavailable"
        }
    }

    func stopListening() {
        guard listening, !live else { return }
        let heard = mic.opened
        mic.stop()
        overlay.model.microphoneOpeningSince = nil
        listening = false
        guard heard else {  // let go before the microphone was open: there is nothing to send
            held.begin(holding: false)
            if overlay.model.asksAloud {
                overlay.model.hoverConfirm(false)
            } else if Date().timeIntervalSince(talkHeldSince) > 0.5 {
                overlay.model.showError("Microphone was not ready. Try again.")
            } else if talkStopped {
                overlay.model.set(state: .paused, text: "Stopped")  // a short press is a stop
            } else {
                overlay.model.set(state: .idle)
            }
            return
        }
        if held.isHolding { endsWhenConnected = true } else { session?.endAudio() }
        if overlay.model.asksAloud { overlay.model.hoverConfirm(false) } else { overlay.model.set(state: .thinking) }
    }

    // MARK: - Companion: microphone, answer, memory

    func showAnswer(_ text: String) {
        let t = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !t.isEmpty, forcedMode == nil else { return }  // the first-run dry run shows its own result
        answer = t
        answerPhotos = overlay.model.photos
        answerNote = nil
        answerIsProblem = false
    }

    /// What went wrong, in full, in the answer card ("What happened").
    func showProblem(_ text: String) {
        let t = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !t.isEmpty else { return }
        answer = t
        answerPhotos = nil
        answerNote = nil
        answerIsProblem = true
    }

    /// The companion says it in a few words (40 characters at most), the
    /// bubble next to it and the card say it in full.
    func notify(_ n: CompanionNotice, state: BuddyState) {
        overlay.model.set(state: state, text: n.short)
        overlay.model.say(n.full)
        showProblem(n.full)
    }

    /// The connection dropped: say so, and try again by itself on the
    /// policy's schedule. After the last try it says it gave up, and the
    /// next request (or Settings) tries again.
    func recover(after why: String) {
        guard disclosureAccepted else {
            reconnectAttempt = 0
            return
        }
        reconnectAttempt += 1
        guard let delay = reconnectPolicy.delay(before: reconnectAttempt) else {
            reconnectAttempt = 0
            notify(.gaveUp(reason: why, tries: reconnectPolicy.tries), state: .error)
            tryAgainQuietly()
            return
        }
        notify(.reconnecting(reason: why, attempt: reconnectAttempt, of: reconnectPolicy.tries), state: .error)
        let work = DispatchWorkItem { [weak self] in
            guard let self, self.reconnectAttempt > 0 else { return }
            self.connect()
        }
        reconnectWork = work
        scheduleReconnect(delay, work)
    }

    /// No brain yet: connect again without saying so each time, first soon and
    /// then every 10 s, so nobody has to open Settings to get it back.
    func tryAgainQuietly() {
        guard disclosureAccepted else { return }
        let delay = quietTries < 3 ? [1.0, 2, 5][quietTries] : 10
        quietTries += 1
        let work = DispatchWorkItem { [weak self] in
            guard let self, case .unreachable = self.status else { return }
            self.connect()
        }
        reconnectWork = work
        scheduleQuietRetry(delay, work)
    }

    /// Runs a quiet try after its delay; replaced in tests.
    lazy var scheduleQuietRetry: (Double, DispatchWorkItem) -> Void = { delay, work in
        DispatchQueue.main.asyncAfter(deadline: .now() + delay, execute: work)
    }

    /// Runs a retry after its delay; replaced in tests so it runs at once.
    lazy var scheduleReconnect: (Double, DispatchWorkItem) -> Void = { delay, work in
        DispatchQueue.main.asyncAfter(deadline: .now() + delay, execute: work)
    }

    func copyAnswer() {
        guard let answer else { return }
        answerNote = AnswerActions.copy(answer, to: pasteboard) ? "Copied" : "Could not copy"
    }

    /// Type the answer into the focused field of the app the user was in.
    /// The brain runs it as a `type` command through the safety gate, in the
    /// current mode (Dry run only shows it). The popover closes first so
    /// focus goes back to that app.
    func insertAnswer(after delay: TimeInterval = 0.35) {
        guard let answer else { return }
        guard let session, status == .connected else {
            answerNote = "Not connected to the brain."
            return
        }
        NSApp.deactivate()
        DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak self] in
            guard let self, self.session === session else { return }
            self.insertPending = session.insertAnswer(answer)
            self.answerNote = self.insertPending ? "Inserting" : "Nothing to insert"
        }
    }

    /// An Insert waits for its `type` command or for the brain's error.
    var insertPending = false

    func insertFinished(ok: Bool, dryRun: Bool) {
        guard insertPending else { return }
        insertPending = false
        answerNote = !ok ? "Insert did not run" : dryRun ? "Dry run: planned, nothing typed" : "Inserted"
    }

    /// Task ids of this session already in memory (ids restart per brain session).
    var rememberedTaskIDs = Set<String>()

    func remember(task: String) {
        memory.record(task: task)
        sendMemory()
    }

    /// The planner context for the brain: the memory when on, else "".
    var memoryContext: String { companion.memoryEnabled ? memory.context() : "" }

    func sendMemory() {
        guard status == .connected else { return }
        session?.setMemory(memoryContext)
    }

    func clearMemory() {
        try? memory.clear()
        sendMemory()
        objectWillChange.send()
    }

    // MARK: - Task bookkeeping

    func taskUpdated(_ t: TaskUpdated) {
        TaskBook.update(t, session: brainSession, mode: effectiveMode.rawValue, in: &tasks)
        // Task ids restart with each brain session; this set is cleared on connect.
        if MemoryPolicy.remembers(t, memoryOn: companion.memoryEnabled, firstRun: forcedMode != nil),
           rememberedTaskIDs.insert(t.task_id).inserted {
            remember(task: t.title)
        }
        HistoryStore.save(tasks, session: brainSession, for: defaults)
        demoProgress(t)
    }

    func commandDone(_ c: WireCommand, _ out: ExecOutcome) {
        var s = Step(id: c.cmd_id, line: c.line, text: Step.words(for: c.line), status: out.ok ? .done : .failed, ok: out.ok, via: out.via)
        if let w = confirmStarted.removeValue(forKey: c.cmd_id) { s.waitedMs = Date().timeIntervalSince(w) * 1000 }
        TaskBook.record(s, session: brainSession, in: &tasks)
    }

    func clock(_ c: ClockReport) {
        guard let (i, j) = TaskBook.stepIndex(cmd: c.cmd_id, session: brainSession, in: tasks) else { return }
        tasks[i].steps[j].see = c.obs
        tasks[i].steps[j].send = c.net
        tasks[i].steps[j].think = c.inf
        tasks[i].steps[j].act = c.disp
        tasks[i].steps[j].app = c.app
        tasks[i].steps[j].check = c.fb
        HistoryStore.save(tasks, session: brainSession, for: defaults)
    }
}

extension Step {
    /// Plain words for a command line ("click 712 116" -> "Clicked").
    static func words(for line: String) -> String {
        guard let c = CommandParser.parse(line)?.command else { return line }
        switch c {
        case .type(let t): return "Typed \"\(t)\""
        case .click: return "Clicked"
        case .double: return "Double-clicked"
        case .press(let k) where k.count > 1 && Set(k).count == 1: return "Pressed \(k[0]) \(k.count) times"
        case .press(let k): return "Pressed \(k.joined(separator: "+"))"
        case .scroll: return "Scrolled"
        case .drag: return "Dragged"
        case .move: return "Moved"
        case .wait(let ms): return "Waited \(ms) ms"
        case .say(let t): return "Said \"\(t)\""
        case .done(let t): return t.isEmpty ? "Done" : t
        case .inspect: return "Looked closer"
        case .pressElement: return "Pressed"
        case .typeElement(_, let t): return "Typed \"\(t)\""
        case .focusElement: return "Focused"
        case .open(let name): return "Opened \(name)"
        case .quit(let name): return "Quit \(name)"
        case .pointAt(_, _, let l), .pointElement(_, let l): return l.isEmpty ? "Pointed" : "Pointed at \"\(l)\""
        case .draw(let d): return DrawWords.done(d)
        case .clearInk: return "Cleared the drawings"
        default: return line
        }
    }
}

enum HistoryStore {
    /// Off for `--self-test`: its dry run never reads or joins the user's history.
    static var enabled = true
    static var url: URL {
        let dir = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].appendingPathComponent("Tantis")
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        return dir.appendingPathComponent("history.json")
    }
    /// The history belongs to the user's own settings. A state with settings of
    /// its own (tests) has none: on 27 December a test's task got into the real one.
    static func isKept(for store: UserDefaults) -> Bool { enabled && store === UserDefaults.standard }
    static func load(for store: UserDefaults) -> [TaskRecord] {
        guard isKept(for: store), let d = try? Data(contentsOf: url) else { return [] }
        return (try? JSONDecoder().decode([TaskRecord].self, from: d)) ?? []
    }
    private static let queue = DispatchQueue(label: "tantis.history", qos: .utility)
    private static var waiting: (tasks: [TaskRecord], session: String?)?

    /// Written half a second later and off the main thread, the last state only: a task sends several updates a second,
    /// and all 200 records are encoded each time.
    static func save(_ t: [TaskRecord], session: String?, for store: UserDefaults) {
        guard isKept(for: store) else { return }
        let first = waiting == nil
        waiting = (t, session)
        if first { DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { flush() } }
    }

    /// `now`: the app quits, and it is written before this returns.
    static func flush(now: Bool = false) {
        if let w = waiting {
            waiting = nil
            let to = url
            queue.async {
                if let d = try? JSONEncoder().encode(TaskBook.retainingHistory(w.tasks, session: w.session)) { try? d.write(to: to, options: .atomic) }
            }
        }
        if now { queue.sync {} }
    }
}

/// Opens the page of System Settings where a permission is given.
enum PermissionsModel {
    static func open(_ pane: String) {
        // macOS lists an app under a privacy setting only after the app has asked for it.
        switch pane {
        case "Privacy_Microphone":
            if AVCaptureDevice.authorizationStatus(for: .audio) == .notDetermined {
                AVCaptureDevice.requestAccess(for: .audio) { _ in }
                return
            }
        case "Privacy_ScreenCapture":
            if !CGPreflightScreenCaptureAccess() { _ = CGRequestScreenCaptureAccess() }
        case "Privacy_Accessibility":
            if !AXIsProcessTrusted() {
                _ = AXIsProcessTrustedWithOptions(["AXTrustedCheckOptionPrompt": true] as CFDictionary)
            }
        case "Privacy_ListenEvent":
            if !CGPreflightListenEventAccess() { _ = CGRequestListenEventAccess() }
        default: break
        }
        if let u = URL(string: "x-apple.systempreferences:com.apple.preference.security?\(pane)") { NSWorkspace.shared.open(u) }
    }
}
