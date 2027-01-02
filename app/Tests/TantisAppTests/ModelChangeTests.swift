import Foundation
@testable import TantisClient
import TantisCore
import Testing
@testable import TantisApp

/// A state with its own settings.
@MainActor
func testState() -> AppState {
    let suite = "ai.tantis.app.state-tests"
    let store = UserDefaults(suiteName: suite)!  // never the real settings
    store.removePersistentDomain(forName: suite)
    let folder = FileManager.default.temporaryDirectory.appendingPathComponent("tantis-state-tests")
    let s = AppState(store: store, memory: MemoryStore(directory: folder))  // never the real memory
    s.grants = { Missing.Grants() }
    s.speechModel = ""
    s.provider = BrainLaunch.localName
    s.model = "qwen3.5:4b"
    s.captureMode = .screen
    s.voiceOn = true
    return s
}

@Test func aChangeRestartsTheAppsBrainReconnectsAnOtherOneAndOnFirstRunDoesNothing() {
    #expect(BrainLaunch.settingsChange(brainRunning: true, sessionOpen: true) == .restart)
    #expect(BrainLaunch.settingsChange(brainRunning: true, sessionOpen: false) == .restart)
    #expect(BrainLaunch.settingsChange(brainRunning: false, sessionOpen: true) == .reconnect)
    #expect(BrainLaunch.settingsChange(brainRunning: false, sessionOpen: false) == .nothing)
}

@MainActor
@Test func spokenRepliesStayOffForUpgradingUsersAndKeepAnExplicitChoice() {
    let suite = "ai.tantis.app.voice-default-tests"
    guard let store = UserDefaults(suiteName: suite) else { return }
    store.removePersistentDomain(forName: suite)
    defer { store.removePersistentDomain(forName: suite) }
    store.set("OpenAI", forKey: "provider")  // an install from before 0.15, never touched voice
    #expect(!AppState(store: store).voiceOn)
    store.set(true, forKey: "voiceOn")  // someone who turned it on keeps it
    #expect(AppState(store: store).voiceOn)
}

/// What an install from before 0.15 saved: an online model, speech in the cloud.
@MainActor
@Test func savedOnlineChoicesBecomeTheOnesOnThisMac() {
    let suite = "ai.tantis.app.online-settings-tests"
    guard let store = UserDefaults(suiteName: suite) else { return }
    store.removePersistentDomain(forName: suite)
    defer { store.removePersistentDomain(forName: suite) }
    store.set("OpenRouter", forKey: "provider")
    store.set("google/gemini-3.1-flash-lite", forKey: "model")
    store.set("", forKey: "speechModel")
    store.set(["OpenRouter (Google model)"], forKey: "disclosureRecipients")
    let s = AppState(store: store)
    #expect(s.provider == BrainLaunch.localName && s.model == BrainLaunch.localModels[0].id)
    #expect(s.speechModel == LocalSpeechModel.all[0].id)
    #expect(s.brainArguments.contains("--stt") && s.shownRecipients.isEmpty && s.disclosureAccepted)
}

/// A state with settings of its own neither reads nor writes the user's history.
@MainActor
@Test func aTestStateNeverTouchesTheRealHistory() {
    let state = testState()
    #expect(state.tasks.isEmpty)
    #expect(!HistoryStore.isKept(for: state.defaults))
    #expect(HistoryStore.isKept(for: .standard) == HistoryStore.enabled)
}

/// Tests run in parallel: each passes its own store, and the global
/// `AppState.store` is neither read nor written by that state.
@MainActor
@Test func anInjectedStoreIsTheOnlyOneTheStateReadsAndWrites() {
    let suite = "ai.tantis.app.injected-store-tests"
    guard let store = UserDefaults(suiteName: suite) else { return }
    store.removePersistentDomain(forName: suite)
    defer { store.removePersistentDomain(forName: suite) }
    let marker = "injected-\(UUID().uuidString)"
    store.set(marker, forKey: "brainURL")
    let state = AppState(store: store)
    #expect(state.brainURL == marker)
    state.model = marker
    #expect(store.string(forKey: "model") == marker)
    #expect(AppState.store.string(forKey: "model") != marker)
}

// MARK: - While a task runs

/// A connected state on a local model, with a session that never connects
/// anywhere, wired as the app wires it, and a count of the restarts asked for.
@MainActor
final class Running {
    let state = testState()
    let session = ClientSession(config: SessionConfig())
    var restarts = 0

    init() {
        state.provider = BrainLaunch.localName
        state.model = "qwen3-vl:8b"
        state.applyBrainSettings = { [unowned self] in restarts += 1 }
        state.ensureBrain = { _, _ in }
        state.session = session
        state.wire(session)
        send(EventType.sessionCreated, ["session": .string("s1")])
    }

    func send(_ type: String, _ data: [String: JSONValue]) {
        session.handle(Envelope(type: type, ts: 0, data: .object(data)))
    }

    func label(_ text: String, handsFree: Bool = false) {
        send(EventType.labelUpdated, ["label": .string(text), "hands_free": .bool(handsFree)])
    }

    func task(_ state: String) {
        send(EventType.taskUpdated, ["task_id": .string("1"), "title": .string("Write a report"), "state": .string(state)])
    }

    func start() {
        task("active")
        label("Working")
    }
}

/// Every setting that restarts the brain or opens a new session, as the value
/// the state shows, the value saved, and a change to it.
@MainActor
private let restartingSettings: [(key: String, shown: @MainActor (AppState) -> String, change: @MainActor (AppState) -> Void)] = [
    ("provider", { $0.provider }, { $0.provider = BrainLaunch.demoName }),
    ("model", { $0.model }, { $0.model = "gemma4:26b" }),
    ("speechModel", { $0.speechModel }, { $0.speechModel = LocalSpeechModel.all[0].id }),
    ("gpuLimit", { "\($0.gpuLimit)" }, { s in s.gpuLimit = BrainLaunch.gpuLimits.first { $0 != s.gpuLimit }! }),
    ("modelSet", { $0.modelSet }, { s in s.modelSet = ModelSets.all.first { $0.id != s.modelSet }!.id }),
    ("solverOn", { "\($0.solverOn)" }, { $0.solverOn.toggle() }),
    ("liveHears", { $0.liveHears.rawValue }, { s in s.liveHears = BrainLaunch.LiveHears.allCases.first { $0 != s.liveHears }! }),
    ("voiceLanguage", { $0.voiceLanguage }, { $0.voiceLanguage = "de" }),
    ("mode", { $0.mode.rawValue }, { $0.mode = .guide }),
    ("speed", { "\($0.speed)" }, { $0.speed = 1 }),
    ("confirmRisky", { "\($0.confirmRisky)" }, { $0.confirmRisky.toggle() }),
    ("drawingsVisible", { "\($0.drawingsVisible)" }, { $0.drawingsVisible.toggle() }),
    ("captureMode", { $0.captureMode.rawValue }, { $0.captureMode = .app }),
    ("privateApp", { $0.privateApp }, { $0.privateApp = "Notes" }),
    ("pointerTolerance", { $0.pointerTolerance.rawValue }, { s in s.pointerTolerance = PointerTolerance.allCases.first { $0 != s.pointerTolerance }! }),
]

@MainActor
private func saved(_ key: String, in state: AppState) -> String {
    String(describing: state.defaults.object(forKey: key))
}

@MainActor
@Test func noSettingThatRestartsTheBrainChangesWhileATaskRuns() {
    let r = Running()
    r.start()
    #expect(r.state.taskRunning)
    for setting in restartingSettings {
        let shown = setting.shown(r.state), kept = saved(setting.key, in: r.state)
        setting.change(r.state)
        #expect(setting.shown(r.state) == shown, "\(setting.key) shown")
        #expect(saved(setting.key, in: r.state) == kept, "\(setting.key) saved")
        #expect(r.state.session === r.session, "\(setting.key) keeps the session")
    }
    #expect(r.restarts == 0)
}

@MainActor
@Test func theSameSettingsChangeWhenNoTaskRuns() {
    for setting in restartingSettings {
        let r = Running()
        let shown = setting.shown(r.state)
        setting.change(r.state)
        #expect(setting.shown(r.state) != shown, "\(setting.key)")
    }
}

/// Taking the permission away would end Drive, and the task with it.
@MainActor
@Test func driveStaysAllowedWhileATaskDrives() {
    let r = Running()
    r.state.session = nil  // a change of mode would close it
    r.state.driveConsent = true
    r.state.mode = .drive
    r.state.session = r.session
    r.start()
    #expect(r.state.taskRunning)
    r.state.driveConsent = false
    #expect(r.state.driveConsent && r.state.mode == .drive && r.state.session === r.session)
    #expect(r.state.defaults.bool(forKey: "driveConsent"))
    r.label("Listening")
    r.state.driveConsent = false
    #expect(!r.state.driveConsent && r.state.mode == .background)
}

/// With the mode locked, a replay would act for real.
@MainActor
@Test func aReplayIsNeverAskedForWhileATaskRuns() {
    let r = Running()
    r.start()
    r.state.draft = "still here"
    r.state.replayInDryRun("Delete the old files")
    #expect(r.state.mode != .dryRun && r.state.pendingText.isEmpty && r.state.draft == "still here")
    r.label("Listening")
    r.state.replayInDryRun("Delete the old files")
    #expect(r.state.mode == .dryRun && r.state.pendingText.map(\.text) == ["Delete the old files"])
}

@MainActor
@Test func thePickersAndTheOfferAreRefusedToo() {
    let r = Running()
    r.state.provider = "Demo"  // so the popover has an offer
    r.state.model = "demo"
    r.restarts = 0
    r.start()
    let store = r.state.defaults
    r.state.pickModel(provider: BrainLaunch.localName, model: "gemma4:26b")
    #expect(r.state.modelOffer != nil)
    #expect(!r.state.acceptModelOffer())
    r.state.useDemoModel()
    r.state.brainSettingsChanged()
    #expect(r.state.provider == "Demo" && r.state.model == "demo")
    #expect(store.string(forKey: "provider") == "Demo" && store.string(forKey: "model") == "demo")
    #expect(!r.state.restartingBrain && r.state.session === r.session)
    #expect(r.restarts == 0)
}

@MainActor
@Test func aConfirmationPlanningAndTheWritingAfterTheLastPressAllCountAsRunning() {
    let r = Running()
    #expect(!r.state.taskRunning)
    r.task("active")
    for label in ["Thinking", "Waiting for you", "Working", "Reading 1 of 8", "Writing the abstract"] {
        r.label(label)
        #expect(r.state.taskRunning, "\(label)")
    }
    r.label("Working", handsFree: true)  // the bubble is clear again
    #expect(r.state.taskRunning)
    r.state.pickModel(provider: BrainLaunch.localName, model: "gemma4:26b")
    #expect(r.state.model == "qwen3-vl:8b" && r.restarts == 0)
}

/// The task ends, fails or is stopped: the brain's task update, then its label.
@MainActor
@Test(arguments: [("done", "Listening"), ("stopped", "Listening"), ("stopped", "Paused")])
func theModelChangesAgainOnceTheTaskIsOver(end: (String, String)) {
    let r = Running()
    r.start()
    r.task(end.0)
    r.label(end.1)
    #expect(!r.state.taskRunning)
    r.state.pickModel(provider: BrainLaunch.localName, model: "gemma4:26b")
    #expect(r.state.model == "gemma4:26b" && r.restarts == 1)
    #expect(r.state.defaults.string(forKey: "model") == "gemma4:26b")
}

@MainActor
@Test func stopUnlocksAlsoWhenTheBrainSaysNothingBack() {
    let r = Running()
    r.start()
    r.state.stop()
    #expect(!r.state.taskRunning)
}

/// A task that was added and that nothing runs stays "active": it does not lock.
@MainActor
@Test func anActiveTaskThatNothingRunsDoesNotLock() {
    let r = Running()
    r.label("Listening")
    r.task("active")
    #expect(r.state.current != nil && !r.state.taskRunning)
}

@MainActor
@Test(arguments: [ConnectionStatus.off, .connecting, .unreachable("The brain stopped.")])
func aTaskLeftOpenByALostConnectionDoesNotLock(status: ConnectionStatus) {
    let r = Running()
    r.start()
    r.state.status = status
    #expect(!r.state.taskRunning)
    r.state.pickModel(provider: BrainLaunch.localName, model: "gemma4:26b")
    #expect(r.state.model == "gemma4:26b" && r.restarts == 1)
}

/// The next connection starts from nothing, not from the last one's label.
@MainActor
@Test func aNewConnectionForgetsWhatTheOldOneWasDoing() {
    let r = Running()
    r.start()
    r.state.status = .unreachable("The brain stopped.")
    r.state.autoStartBrain = true
    r.state.brainURL = "ws://127.0.0.1:8765/v1/session"
    r.state.connect()
    r.state.status = .connected
    #expect(!r.state.taskRunning)
}

@MainActor
@Test func aNameHalfTypedWhenATaskStartsIsKeptAndEnteredAfterwards() {
    let r = Running()
    r.state.typedModel = "gemma4:2"  // being typed
    #expect(r.state.model == "qwen3-vl:8b")  // nothing counts before Return
    r.start()
    r.state.enterTypedModel()  // a late Return
    #expect(r.state.model == "qwen3-vl:8b" && r.state.typedModel == "gemma4:2" && r.restarts == 0)
    #expect(r.state.defaults.string(forKey: "model") == "qwen3-vl:8b")
    r.task("done")
    r.label("Listening")
    #expect(r.state.typedModel == "gemma4:2")
    r.state.typedModel = "gemma4:26b"
    r.state.enterTypedModel()
    #expect(r.state.model == "gemma4:26b" && r.state.typedModel == nil && r.restarts == 1)
    #expect(r.state.defaults.string(forKey: "model") == "gemma4:26b")
}

/// "gpt-oss:120b-cloud" would run on Ollama's servers.
@MainActor
@Test func aTypedCloudModelIsNotTakenAndSaysWhy() {
    let r = Running()
    r.state.typedModel = "gpt-oss:120b-cloud"
    r.state.enterTypedModel()
    #expect(r.state.model == "qwen3-vl:8b" && r.restarts == 0 && r.state.modelNote?.contains("cloud") == true)
    r.state.typedModel = "gemma4:26b"
    r.state.enterTypedModel()
    #expect(r.state.model == "gemma4:26b" && r.state.modelNote == nil)
}

@MainActor
@Test func liveOnWithoutATaskDoesNotLock() {
    let r = Running()
    r.state.live = true
    r.label("Listening")
    #expect(!r.state.taskRunning)
}
