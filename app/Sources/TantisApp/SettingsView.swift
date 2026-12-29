import TantisClient
import TantisCore
import SwiftUI

/// Settings: 720 x 520, sidebar + grouped forms.
struct SettingsView: View {
    enum Pane: String, CaseIterable, Identifiable {
        case general = "General", voice = "Voice", models = "Models", apply = "Apply with Simplify", safety = "Safety", shortcuts = "Shortcuts", privacy = "Privacy", permissions = "Permissions", about = "About"
        var id: String { rawValue }
        var icon: (String, Color) {
            switch self {
            case .general: return ("gearshape.fill", .gray)
            case .voice: return ("mic.fill", P.canopy)
            case .models: return ("cpu", P.sky)
            case .apply: return ("doc.text.fill", P.landed)
            case .safety: return ("shield.fill", P.hold)
            case .shortcuts: return ("command", .gray)
            case .privacy: return ("lock.fill", P.landed)
            case .permissions: return ("checkmark.shield.fill", P.canopy)
            case .about: return ("info", .gray)
            }
        }
    }

    @ObservedObject var state: AppState
    @ViewState var pane: Pane? = .general
    @StateObject var appNotes = AppNotesModel()
    @StateObject var applyModel = ApplyModel()
    @ViewState var noteApp = ""
    @ViewState var noteText = ""
    /// The app whose notes Remove is about to delete (asks first).
    @ViewState var removeNotesApp: String?

    var body: some View {
        NavigationSplitView {
            List(Pane.allCases, selection: $pane) { p in
                Label {
                    HStack(spacing: 6) {
                        Text(p.rawValue).font(T.body)
                        if state.missing.contains(where: { $0.pane == p }) { WarningSign() }
                    }
                } icon: {
                    Image(systemName: p.icon.0).font(.system(size: 10, weight: .semibold)).foregroundStyle(.white)
                        .frame(width: 20, height: 20)
                        .background(RoundedRectangle(cornerRadius: 5).fill(p.icon.1.opacity(0.85)))
                }
                .tag(p)
            }
            .navigationSplitViewColumnWidth(190)
        } detail: {
            Group {
                switch pane ?? .general {
                case .general: general
                case .models: models
                case .apply: ApplyPage(directory: state.memory.directory, model: applyModel, search: state.applySearch)
                case .safety: safety
                case .privacy: privacy
                case .permissions: permissions
                case .shortcuts: shortcuts
                case .voice: voice
                case .about: about
                }
            }
            .formStyle(.grouped)
            .toggleStyle(CanopySwitch())
            .safeAreaInset(edge: .top, spacing: 0) {
                Text((pane ?? .general).rawValue).font(T.title).foregroundStyle(P.ink)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.horizontal, 20).padding(.top, 14)
            }
        }
        .tint(P.canopy)
        .frame(width: 720, height: state.settingsHeight)
        .onAppear { state.refreshMissing(); goToPane() }
        .onChange(of: state.settingsPane) { _, _ in goToPane() }
    }

    /// A warning sign's button names the page to show.
    func goToPane() {
        guard let p = state.settingsPane else { return }
        pane = p
        state.settingsPane = nil
    }

    /// What is missing on this page, with its sign.
    @ViewBuilder func missingRows(_ p: Pane) -> some View {
        let here = state.missing.filter { $0.pane == p }
        if !here.isEmpty {
            Section {
                ForEach(here) { m in
                    HStack(alignment: .firstTextBaseline, spacing: 8) {
                        WarningSign()
                        Text(m.why).fixedSize(horizontal: false, vertical: true)
                    }
                }
            }
        }
    }

    var general: some View {
        Form {
            taskNote("the grey settings")
            Section(header: FormHeader("Behaviour")) {
                LabeledContent("Input mode") {
                    ModeSegments(mode: $state.mode, driveAllowed: state.driveConsent).frame(width: 320)
                }
                .disabled(state.taskRunning)
                VStack(alignment: .leading, spacing: 2) {
                    HStack {
                        Text("Speed").accessibilityHidden(true)
                        Spacer()
                        Text("Careful").font(T.caption).foregroundStyle(P.ink3)
                        StyledSlider(value: $state.speed, step: 0.5, marks: true).frame(width: 150)
                            .accessibilityLabel("Speed")
                        Text("Fast").font(T.caption).foregroundStyle(P.ink3)
                    }
                    Text("Careful waits for the screen to settle after every step. Fast moves on sooner.").font(T.callout).foregroundStyle(P.ink2)
                }
                .disabled(state.taskRunning)
                Toggle(isOn: $state.showBuddy) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Show the buddy")
                        Text("Off: a box at the top right of the screen shows what you say, the reply and anything to confirm. Click a reply to copy it.")
                            .font(T.callout).foregroundStyle(P.ink2)
                    }
                }
                Toggle("Follow my cursor when idle", isOn: $state.followCursor)
            }
            Section(header: FormHeader("Drawing on screen")) {
                Toggle(isOn: $state.drawingOn) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Show drawings, labels and click marks")
                        Text("Boxes, arrows, numbered steps and notes. Esc clears them; click one to dismiss it. Off: the see-through layer that shows them is taken off your screens. The box at the top right still shows replies and questions.")
                            .font(T.callout).foregroundStyle(P.ink2)
                    }
                }
                Toggle(isOn: $state.drawingsVisible) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Let the model see its drawings")
                        Text("On: the drawings are in the screenshots, so the model can check where it drew. Private mode never includes them.")
                            .font(T.callout).foregroundStyle(P.ink2)
                    }
                }
                .disabled(state.taskRunning)
                Picker("Pointer speed", selection: $state.cursorSpeed) {
                    Text("Slow").tag(Theme.Buddy.Speed.slow)
                    Text("Normal").tag(Theme.Buddy.Speed.normal)
                    Text("Fast").tag(Theme.Buddy.Speed.fast)
                }
                .pickerStyle(.segmented)
            }
            startupSection
            safetySection
            brainSection
        }
    }

    var safetySection: some View {
        Section(header: FormHeader("Safety")) {
            Toggle(isOn: $state.confirmRisky) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Ask before sending, deleting, paying or entering a password")
                    Text("Everything else runs without asking. Off: Tantis never asks.").font(T.callout).foregroundStyle(P.ink2)
                }
            }
            .disabled(state.taskRunning)
            Toggle(isOn: $state.waitBeforeAutopilot) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Ask before using Autopilot")
                    Text("On: the countdown below runs first, and it starts unless you say no. Off: it starts at once. Press Esc twice to stop it.").font(T.callout).foregroundStyle(P.ink2)
                }
            }
            Toggle(isOn: $state.askBeforeLookup) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Ask before using \"Hidden Lookup\"")
                    Text("On: it asks before it looks something up in a private page that nobody sees. Off: it does so by itself. Press Esc twice to stop it.").font(T.callout).foregroundStyle(P.ink2)
                }
            }
            .disabled(state.taskRunning)
            Stepper(value: $state.countdown, in: 1...10) {
                VStack(alignment: .leading, spacing: 2) {
                    HStack { Text("Countdown"); Spacer(); Text("\(state.countdown) s").font(T.mono.monospacedDigit()).foregroundStyle(P.ink2) }
                    Text("How long a confirmation waits. If you don't choose Now, Tantis does not do it.").font(T.callout).foregroundStyle(P.ink2)
                }
            }
            Toggle(isOn: $state.driveConsent) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Allow Drive mode")
                    Text("Drive uses your mouse and keyboard. While it does, Autopilot is on and the box is navy: press Esc twice or the talk keys to stop.").font(T.callout).foregroundStyle(P.ink2)
                }
            }
            .disabled(state.taskRunning && state.mode == .drive)
            LabeledContent("Stop") { Text("Esc twice, or the talk keys").foregroundStyle(P.ink2) }
            VStack(alignment: .leading, spacing: 4) {
                Picker("Pointer tolerance", selection: $state.pointerTolerance) {
                    ForEach(PointerTolerance.allCases, id: \.self) { Text($0.title).tag($0) }
                }
                .pickerStyle(.segmented)
                Text(state.pointerTolerance.note + " Used in Dry-run; in Drive your mouse is free until Autopilot starts.").font(T.callout).foregroundStyle(P.ink2)
            }
            .disabled(state.taskRunning)
        }
    }

    var brainSection: some View {
        Section(header: FormHeader("Brain")) {
            LabeledContent("Brain") {
                HStack(spacing: 8) {
                    statusDot
                    TextField("", text: $state.brainURL).font(T.mono).textFieldStyle(.roundedBorder).frame(width: 230)
                    if case .unreachable = state.status { Button("Retry") { state.connect() } }
                }
            }
            if let note = state.brainNote {
                Text(note).font(T.callout).foregroundStyle(P.ink2).textSelection(.enabled)
            }
            Toggle(isOn: $state.autoStartBrain) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Start the brain automatically")
                    Text("When nothing answers at a local brain URL, Tantis starts one with your model and keys.")
                        .font(T.callout).foregroundStyle(P.ink2)
                }
            }
            LabeledContent("Model") {
                HStack(spacing: 8) {
                    Text(state.provider == BrainLaunch.localName ? "\(state.model), on this Mac" : "\(state.model), \(state.provider)")
                        .foregroundStyle(P.ink2)
                    if pane != .models { Button("Change") { pane = .models } }
                }
            }
        }
    }

    var usesLocal: Bool { state.provider == BrainLaunch.localName }

    /// The model's name and tag; a saved one that is not on the list stays choosable.
    var localChoices: [BrainLaunch.LocalModel] {
        let known = BrainLaunch.localModels
        guard usesLocal, !known.contains(where: { $0.id == state.model }) else { return known }
        return known + [BrainLaunch.LocalModel(id: state.model, title: state.model, note: "Your own choice from Ollama.")]
    }

    func pick(provider: String, model: String) {
        state.pickModel(provider: provider, model: model)
    }

    /// A model's name, typed by hand: it counts once Return is pressed.
    var typedModel: Binding<String> {
        Binding(get: { state.typedModel ?? state.model },
                set: { state.typedModel = $0 == state.model ? nil : $0 })
    }

    /// Why the controls below are off while a task runs.
    @ViewBuilder func taskNote(_ change: String) -> some View {
        if state.taskRunning {
            Section {
                Text("A task is running. Stop it or let it finish to change \(change).")
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    /// What runs on this Mac: the first thing on the page.
    var localModels: some View {
        Section(header: FormHeader("Models on this Mac")) {
            if !usesLocal {
                HStack(alignment: .firstTextBaseline) {
                    Text("An online model is in use: \(state.provider).").foregroundStyle(P.ink2)
                    Spacer()
                    Button("Use a model on this Mac") { pick(provider: BrainLaunch.localName, model: BrainLaunch.localModels[0].id) }
                }
            }
            if usesLocal { modelSetPicker }
            Picker(selection: Binding(get: { usesLocal ? state.model : "" }, set: { pick(provider: BrainLaunch.localName, model: $0) })) {
                if !usesLocal { Text("None").tag("") }
                ForEach(localChoices) { Text($0.title).tag($0.id) }
            } label: {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Main model")
                    Text((usesLocal ? localChoices.first { $0.id == state.model }?.note : nil) ?? "Looks at the screen and does the work. Nothing leaves this Mac.")
                        .font(T.callout).foregroundStyle(P.ink2)
                }
            }
            if usesLocal {
                LabeledContent("Another Ollama model") {
                    TextField("", text: typedModel, prompt: Text("name:tag")).font(T.mono).textFieldStyle(.roundedBorder).frame(width: 190)
                        .onSubmit { state.enterTypedModel() }
                }
                LabeledContent {
                    Text("Automatic").foregroundStyle(P.ink2)
                } label: {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Finding buttons")
                        Text("\(BrainLaunch.pointingModel) finds what the main model wants to click, in about 0.1 s. Without it the main model aims itself, and misses more. To get it: ollama pull \(BrainLaunch.pointingModel)")
                            .font(T.callout).foregroundStyle(P.ink2).textSelection(.enabled)
                    }
                }
                Toggle(isOn: $state.solverOn) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Solve problems with the set's thinking model")
                        Text(solverNote).font(T.callout).foregroundStyle(P.ink2)
                    }
                }
                Picker(selection: $state.gpuLimit) {
                    ForEach(BrainLaunch.gpuLimits.sorted(), id: \.self) { Text($0 == 100 ? "No limit" : "\($0)%").tag($0) }
                } label: {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Most of the GPU the models may use")
                        Text("On average over a few seconds. A lower limit keeps the rest of the Mac quick, but answers take longer.")
                            .font(T.callout).foregroundStyle(P.ink2)
                    }
                }
            }
        }
    }

    /// Model sets by Mac (TantisCore/ModelSets.swift): this Mac's is marked.
    var modelSetPicker: some View {
        let mac = state.mac, mine = ModelSets.recommended(memoryGB: mac.memoryGB), set = state.chosenSet
        return VStack(alignment: .leading, spacing: 6) {
            Picker(selection: Binding(get: { set.id }, set: { id in
                guard let chosen = ModelSets.named(id) else { return }
                state.modelSet = chosen.id
                pick(provider: BrainLaunch.localName, model: chosen.main)
            })) {
                ForEach(ModelSets.all) { s in
                    Text(s.id == mine.id ? "\(s.title) (recommended)" : s.title).tag(s.id)
                }
            } label: {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Model set")
                    Text("This Mac: \(mac.summary).").font(T.callout).foregroundStyle(P.ink2)
                }
            }
            Text(set.note).font(T.callout).foregroundStyle(P.ink2)
            Text("Models: \(set.models.joined(separator: ", ")). About \(String(format: "%.0f", set.download)) GB to download: ollama pull <name>.")
                .font(T.callout).foregroundStyle(P.ink2).textSelection(.enabled)
            if set.memory > mac.memoryGB {
                Text("Made for \(set.memory) GB or more; this Mac has \(mac.memoryGB) GB, so it may be slow or not load.")
                    .font(T.callout).foregroundStyle(.orange)
            }
        }
    }

    var solverNote: String {
        let solvers = state.chosenSet.solvers
        guard let first = solvers.first else { return "This set has no thinking model." }
        if first == state.model { return "Maths and code: \(first) thinks first. Say \u{201C}quickly\u{201D} to skip it." }
        let fallback = solvers.count > 1 ? " (or \(solvers[1]) if that is not downloaded)" : ""
        return "Maths and code go to \(first)\(fallback), which thinks first and then leaves memory. Say \u{201C}use a stronger model\u{201D} for anything else, or \u{201C}quickly\u{201D} to skip it."
    }

    /// Companies' models, last and off unless one is chosen.
    var onlineModels: some View {
        Section(header: FormHeader("Online models")) {
            Text("Optional. With one of these, pictures of your screen and what you say go to that company.")
                .font(T.callout).foregroundStyle(P.ink2)
            Picker("Use an online model", selection: Binding(get: { usesLocal ? "" : state.provider }, set: { name in
                let p = BrainLaunch.provider(named: name.isEmpty ? BrainLaunch.localName : name)
                pick(provider: p.name, model: p.defaultModel)
            })) {
                Text("No, stay on this Mac").tag("")
                ForEach(BrainLaunch.online, id: \.name) { Text($0.name).tag($0.name) }
            }
            if !usesLocal {
                LabeledContent("Model") {
                    TextField("", text: typedModel).font(T.mono).textFieldStyle(.roundedBorder).frame(width: 190)
                        .onSubmit { state.enterTypedModel() }
                }
            }
            ChatGPTPlanRow(state: state)
        }
    }

    var statusDot: some View {
        let (text, color): (String, Color) = {
            switch state.status {
            case .connected: return ("Connected", P.landed)
            case .connecting: return ("Connecting", P.hold)
            case .unreachable: return ("Not reachable", P.cutaway)
            case .off: return ("Not connected", P.ink3)
            }
        }()
        return HStack(spacing: 5) {
            Circle().fill(color).frame(width: 6, height: 6)
            Text(text).font(T.caption).foregroundStyle(P.ink2)
        }
    }

    @ViewState var keyDraft = KeychainDraft()
    @ViewState var keyAccount = "OPENAI_API_KEY"

    var models: some View {
        Form {
            missingRows(.models)
            taskNote("models")
            localModels.disabled(state.taskRunning)
            onlineModels.disabled(state.taskRunning)
            Section(header: FormHeader("Keys for online models")) {
                Picker("Key", selection: $keyAccount) {
                    ForEach(BrainLaunch.keyAccounts, id: \.self) { Text($0).font(T.mono) }
                }
                .onChange(of: keyAccount) { _, _ in
                    keyDraft = KeychainDraft()
                }
                if KeychainStore.has(account: keyAccount) && !keyDraft.replacing {
                    LabeledContent("Saved in Keychain") {
                        Button("Replace") { keyDraft.beginReplacement() }.disabled(state.taskRunning)
                    }
                } else {
                    HStack {
                        SecureField("Paste the key", text: $keyDraft.value)
                        Button("Save") {
                            // Not saved either: the brain would not have it.
                            if !state.taskRunning, keyDraft.save(using: { KeychainStore.save($0, account: keyAccount) }) {
                                state.keySaved(account: keyAccount)
                            }
                        }.disabled(!keyDraft.canSave || state.taskRunning)
                    }
                }
                if keyDraft.saveFailed { Text("Could not save to Keychain. Try again.").foregroundStyle(.red) }
                Text("Keys stay in your login Keychain. Tantis hands the selected model's key (and the OpenAI key, for voice) only to the brain it starts on this Mac, as that process's environment: never over the network, never to files or logs. Saving a key or changing the model restarts that brain. A brain you start yourself, or a remote one, uses its own environment.")
                    .font(T.callout).foregroundStyle(P.ink2)
            }
        }
    }

    var safety: some View {
        Form {
            taskNote("the grey settings")
            safetySection
        }
    }

    var privacy: some View {
        Form {
            taskNote("what is shared")
            Section(header: FormHeader("What leaves your Mac")) {
                Picker("Share", selection: $state.captureMode) {
                    Text("Whole screen").tag(CaptureMode.screen)
                    Text("Private mode: one app").tag(CaptureMode.app)
                }
                .disabled(state.taskRunning)
                if state.captureMode == .app {
                    Picker("App to share", selection: $state.privateApp) {
                        Text("Pick an app").tag("")
                        ForEach(Self.appChoices(state.privateApp), id: \.self) { Text($0).tag($0) }
                    }
                    .disabled(state.taskRunning)
                }
                Text(state.sendingText + ".").font(T.callout).foregroundStyle(P.ink2)
                Text(state.captureMode == .screen
                     ? "Every window on the display you are using streams to the model while Tantis runs, plus your voice and the text of the app you are using."
                     : "Only that app's windows are sent; everything else is blacked out, and Tantis reads and acts in that app only.")
                    .font(T.callout).foregroundStyle(P.ink2)
                if state.companion.memoryEnabled {
                    Text(state.shownRecipients.isEmpty ? Disclosure.memoryLocal : Disclosure.memorySent)
                        .font(T.callout).foregroundStyle(P.ink2)
                }
                if appNotes.answer.enabled, !appNotes.answer.apps.isEmpty {
                    Text(Disclosure.appNotesLine(recipient: state.notesRecipient))
                        .font(T.callout).foregroundStyle(P.ink2)
                }
            }
            Section(header: FormHeader("What the model sees")) {
                Toggle("Let the model see Tantis", isOn: $state.letModelSeeTantis)
                Text("Off: the buddy, pills and popover are hidden from screen capture.").font(T.callout).foregroundStyle(P.ink2)
            }
            memorySection
            appNotesSection
        }
    }

    /// What macOS has to allow, and who the user allowed the screen to go to.
    var permissions: some View {
        Form {
            Section(header: FormHeader("This Mac")) {
                permissionRow(.screen, "Screen Recording")
                permissionRow(.accessibility, "Accessibility")
                permissionRow(.microphone, "Microphone")
                permissionRow(.input, "Input Monitoring")
                if state.missing.contains(where: { [.screen, .accessibility, .microphone, .input].contains($0.kind) }) {
                    Text("If one is already on in System Settings, turn it off and on again, then reopen Tantis.")
                        .font(T.callout).foregroundStyle(P.ink2)
                }
            }
            Section(header: FormHeader("What leaves your Mac")) {
                if state.shownRecipients.isEmpty {
                    Label("Nothing. The model runs here.", systemImage: "checkmark.circle.fill").foregroundStyle(P.ink)
                } else if state.disclosureAccepted {
                    LabeledContent("Your screen may go to \(Disclosure.list(state.shownRecipients))") {
                        Image(systemName: "checkmark.circle.fill").foregroundStyle(P.landed)
                    }
                } else {
                    HStack(alignment: .firstTextBaseline, spacing: 8) {
                        WarningSign()
                        VStack(alignment: .leading, spacing: 6) {
                            Text(state.disclosureText).fixedSize(horizontal: false, vertical: true).textSelection(.enabled)
                            if let new = state.disclosureNewLine { Text(new).font(T.callout.weight(.semibold)) }
                            Text(Disclosure.privateModeHint + " Choose it in Privacy.").font(T.callout).foregroundStyle(P.ink2)
                            Button("Allow") { state.acceptDisclosure() }
                                .disabled(state.captureMode == .app && state.sharedApp == nil)
                        }
                    }
                }
            }
        }
    }

    /// Running apps for the Private mode picker, keeping the saved one listed.
    static func appChoices(_ saved: String) -> [String] {
        var apps = AppState.shareableApps()
        if !saved.isEmpty, !apps.contains(saved) { apps.insert(saved, at: 0) }
        return apps
    }

    /// One permission: a check, or the warning sign, what it is for and the button that gives it.
    func permissionRow(_ kind: Missing.Kind, _ name: String) -> some View {
        let m = state.missing.first { $0.kind == kind }
        return LabeledContent {
            if let m {
                Button(m.fix) { state.fix(m) { pane = $0 } }
            } else {
                Image(systemName: "checkmark.circle.fill").foregroundStyle(P.landed).accessibilityLabel("Allowed")
            }
        } label: {
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                if m != nil { WarningSign(size: 12) }
                VStack(alignment: .leading, spacing: 2) {
                    Text(name)
                    if let m { Text(m.why).font(T.callout).foregroundStyle(P.ink2).fixedSize(horizontal: false, vertical: true) }
                }
            }
        }
    }

    var shortcuts: some View {
        Form {
            Section(header: FormHeader("Keys")) {
                LabeledContent("Push to talk (hold)") {
                    ShortcutRecorder(current: state.companion.talk, others: [state.companion.stop, state.companion.open],
                                     clearable: false) { s in
                        if let s { state.companion.talk = s }
                    }
                }
                LabeledContent("Open the command box") {
                    ShortcutRecorder(current: state.companion.open, others: [state.companion.talk, state.companion.stop],
                                     clearable: true) { s in
                        state.companion.open = s
                    }
                }
                if let note = state.openShortcutNote { HStack { WarningSign(); Text(note).font(T.callout).foregroundStyle(P.ink2) } }
                LabeledContent("Stop everything") { Keycap(text: "Esc Esc") }
                LabeledContent("Also stop with") {
                    ShortcutRecorder(current: state.companion.stop, others: [state.companion.talk, state.companion.open],
                                     clearable: true) { s in
                        state.companion.stop = s
                    }
                }
                LabeledContent("Confirm / cancel") { HStack { Keycap(text: "Return"); Keycap(text: "Esc") } }
                if let note = state.shortcutNote { HStack { WarningSign(); Text(note).font(T.callout).foregroundStyle(P.ink2) } }
                Text("Esc twice always stops everything and cannot be changed. Shortcuts macOS already uses (Spotlight, screenshots, app switching and others) are refused.")
                    .font(T.callout).foregroundStyle(P.ink2)
                if state.companion.talk != .defaultTalk {
                    Button("Restore ⌃Space") { state.companion.talk = .defaultTalk }.buttonStyle(LinkButton())
                }
            }
        }
    }

    @ViewState var microphoneList: [AudioInputDevice] = []

    var voice: some View {
        Form {
            missingRows(.voice)
            taskNote("speech recognition")
            Section(header: FormHeader("Voice")) {
                Picker("Microphone", selection: Binding(get: { state.companion.microphoneUID ?? "" },
                                                        set: { state.companion.microphoneUID = $0.isEmpty ? nil : $0 })) {
                    Text("System default").tag("")
                    ForEach(microphoneList) { Text($0.name).tag($0.uid) }
                    if let uid = state.companion.microphoneUID, MicrophoneChoice.resolve(uid: uid, in: microphoneList) == nil {
                        Text("Not connected (system default)").tag(uid)
                    }
                }
                LabeledContent("Format") { Text("24 kHz mono, 40 ms chunks").font(T.mono).foregroundStyle(P.ink2) }
                Text("The microphone opens while you hold the talk keys, and stays open while Live is on. A chosen microphone that is unplugged falls back to the system default.")
                    .font(T.callout).foregroundStyle(P.ink2)
            }
            if state.voiceKeptLocal {
                Section(header: FormHeader("Live")) {
                    Picker("Live responds to", selection: $state.liveHears) {
                        ForEach(BrainLaunch.LiveHears.allCases, id: \.self) { Text($0.title).tag($0) }
                    }
                    .disabled(state.taskRunning)
                    Text(state.liveHears.note + " Changing this turns Live off; turn it on again in the menu.")
                        .font(T.callout).foregroundStyle(P.ink2)
                }
            }
            SpeechRecognitionSection(state: state)
            Section(header: FormHeader("Language and Whisper server")) {
                Toggle(isOn: Binding(get: { state.voiceLocal }, set: { on in state.setVoiceLocal(on) })) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Voice stays on this Mac")
                        Text("Your speech is turned into text by a Whisper server on this Mac (\(BrainLaunch.Voice.localURL)), never sent to a cloud service. The text of your request still goes to the model you picked. Live listens on this Mac too while this is on. Set up the server once: docs/REFERENCE.md, Voice that stays on your Mac.")
                            .font(T.callout).foregroundStyle(P.ink2)
                    }
                }
                Picker("Language", selection: Binding(get: { state.voiceLanguage }, set: { code in
                    state.voiceLanguage = code
                    state.applyBrainSettings()
                })) {
                    ForEach(BrainLaunch.Voice.languages, id: \.code) { Text($0.name).tag($0.code) }
                }
                Text("The language you speak. It goes to speech to text and tells the model how to read your request. Applies to the brain Tantis starts.")
                    .font(T.callout).foregroundStyle(P.ink2)
            }
            .disabled(state.taskRunning)
            Section(header: FormHeader("Spoken replies")) {
                Toggle(isOn: $state.voiceOn) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Speak replies")
                        Text("Off by default. Answers are always written on screen; this reads them out loud too.")
                            .font(T.callout).foregroundStyle(P.ink2)
                    }
                }
                Picker("Voice engine", selection: $state.voiceEngine) {
                    Text("On this Mac").tag(SpeechSettings.Engine.system)
                    Text("OpenAI (cloud)").tag(SpeechSettings.Engine.openai)
                }
                .disabled(!state.voiceOn)
                .onChange(of: state.voiceEngine) { _, _ in state.voiceName = "" }
                Picker("Voice", selection: $state.voiceName) {
                    Text("Default").tag("")
                    if state.voiceEngine == .system {
                        ForEach(SystemSpeech.voices, id: \.id) { v in Text(v.name).tag(v.id) }
                    } else {
                        ForEach(SpeechSettings.cloudVoices, id: \.self) { Text($0.capitalized).tag($0) }
                    }
                }
                .disabled(!state.voiceOn)
                HStack {
                    Text("Rate").accessibilityHidden(true)
                    Spacer()
                    Text("Slow").font(T.caption).foregroundStyle(P.ink3)
                    StyledSlider(value: $state.voiceRate).frame(width: 150)
                        .accessibilityLabel("Speech rate")
                    Text("Fast").font(T.caption).foregroundStyle(P.ink3)
                }
                .disabled(!state.voiceOn)
                LabeledContent("Test") {
                    Button("Play a test reply") { state.playTestReply() }
                        .accessibilityHint("Speaks one sample line in the chosen voice. No microphone needed.")
                }
                .disabled(!state.voiceOn)
                Text(state.voiceEngine == .system
                     ? "Spoken on this Mac: no key, nothing leaves your computer. The talk keys or Esc stop it at once."
                     : (KeychainStore.has(account: "OPENAI_API_KEY")
                        ? "Each reply's text goes to OpenAI with your OpenAI key and plays as it streams. The talk keys or Esc stop it at once."
                        : "Needs an OpenAI key (Settings > Models). Until then replies are spoken on this Mac."))
                    .font(T.callout).foregroundStyle(P.ink2)
            }
        }
        .onAppear { microphoneList = state.microphones.inputDevices() }
    }

    @ViewState var launchAtLogin = false
    @ViewState var launchNote: String?

    var startupSection: some View {
        Section(header: FormHeader("Startup")) {
            Toggle("Open Tantis at login", isOn: Binding(get: { launchAtLogin }, set: { on in
                state.loginItem.set(on)
                launchAtLogin = state.loginItem.isOn
                launchNote = state.loginItem.note
            }))
            if let launchNote { Text(launchNote).font(T.callout).foregroundStyle(P.ink2) }
            Toggle(isOn: $state.updateDaily) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Check for updates once a day")
                    Text("Asks GitHub for a newer signed release and only tells you; nothing downloads without your OK. Off: Tantis checks only when you pick Check for Updates in the menu-bar icon's right-click menu.")
                        .font(T.callout).foregroundStyle(P.ink2)
                }
            }
        }
        .onAppear {
            launchAtLogin = state.loginItem.isOn
            launchNote = state.loginItem.note
        }
    }

    @ViewState var memoryContents = MemoryStore.Contents()

    var memorySection: some View {
        Section(header: FormHeader("Memory")) {
            Toggle(isOn: $state.companion.memoryEnabled) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Remember my recent tasks and preferences")
                    Text("Kept only on this Mac in ~/.tantis/memory.json (readable by you alone). A short summary goes to the model you picked with each request, so it plans with your context. Nothing else leaves the Mac.")
                        .font(T.callout).foregroundStyle(P.ink2)
                }
            }
            if memoryContents.isEmpty {
                Text("Nothing remembered yet.").font(T.callout).foregroundStyle(P.ink3)
            } else {
                ForEach(memoryContents.preferences) { e in
                    LabeledContent("Preference") { Text(e.text).font(T.callout).lineLimit(2).textSelection(.enabled) }
                }
                ForEach(memoryContents.tasks) { e in
                    LabeledContent("Task") { Text(e.text).font(T.callout).lineLimit(1).truncationMode(.middle).textSelection(.enabled) }
                }
            }
            Button("Clear memory") {
                state.clearMemory()
                memoryContents = state.memory.load()
            }
            .disabled(memoryContents.isEmpty)
        }
        .onAppear { memoryContents = state.memory.load() }
    }

    /// Per-app notes (#143): the brain keeps them and sends an app's notes
    /// only while that app is the one Tantis works in or the one in front.
    var appNotesSection: some View {
        Section(header: FormHeader("Notes for one app")) {
            Text("Instructions the model follows in one app only, such as how to sign emails in your mail app. An app's notes are sent only with requests while that app is the one Tantis works in or the one in front, never for other apps. They never turn confirmations off.")
                .font(T.callout).foregroundStyle(P.ink2)
            Text(Disclosure.appNotesLine(recipient: state.notesRecipient)).font(T.callout).foregroundStyle(P.ink2)
            if !appNotes.answer.enabled {
                Text("Notes are off in the brain's config (app_notes = false), so none are sent.")
                    .font(T.callout).foregroundStyle(P.ink3)
            }
            ForEach(appNotes.answer.appNames, id: \.self) { app in
                LabeledContent(app) {
                    HStack(alignment: .top) {
                        VStack(alignment: .leading, spacing: 2) {
                            // Keyed by position, never by the text: two equal notes
                            // would make SwiftUI log a fault that quotes them.
                            ForEach(Array((appNotes.answer.apps[app] ?? []).enumerated()), id: \.offset) { _, line in
                                Text(line).font(T.callout).lineLimit(2).textSelection(.enabled)
                            }
                        }
                        Button("Remove") { removeNotesApp = app }
                            .disabled(appNotes.working)
                    }
                }
            }
            Picker("App", selection: $noteApp) {
                Text("Choose a running app").tag("")
                ForEach(appNotes.choices, id: \.self) { Text($0).tag($0) }
            }
            TextField("Note", text: $noteText, prompt: Text("One line, up to 200 characters"))
            Button("Add note") {
                appNotes.add(app: noteApp, note: noteText) { ok in if ok { noteText = "" } }
            }
            .disabled(appNotes.working || noteApp.isEmpty || noteText.trimmingCharacters(in: .whitespaces).isEmpty)
            if let why = appNotes.error { Text(why).font(T.callout).foregroundStyle(.red) }
        }
        .confirmationDialog(
            "Remove all notes for \(removeNotesApp ?? "this app")?",
            isPresented: Binding(get: { removeNotesApp != nil }, set: { if !$0 { removeNotesApp = nil } }),
            titleVisibility: .visible
        ) {
            Button("Remove all notes", role: .destructive) {
                if let app = removeNotesApp { appNotes.remove(app: app) }
                removeNotesApp = nil
            }
            Button("Cancel", role: .cancel) { removeNotesApp = nil }
        } message: {
            Text("Every note for this app is deleted. This cannot be undone.")
        }
        .onAppear {
            appNotes.refreshChoices()
            appNotes.refresh()
        }
    }

    var about: some View {
        Form {
            Section {
                HStack(spacing: 12) {
                    DropMark(size: 36)
                    VStack(alignment: .leading) {
                        Text("Tantis").font(T.title)
                        Text("Version \(Tantis.version). Open source, model-agnostic.").font(T.callout).foregroundStyle(P.ink2)
                    }
                }
            }
        }
    }
}
