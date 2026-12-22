import Carbon
import Foundation
import Testing
@testable import QwenFallClient
@testable import QwenFallCore

@Suite struct PlanningTakeoverTests {
    @MainActor @Test func stopPendingPlanningBeforeTheFirstCommand() {
        var cfg = SessionConfig()
        cfg.mode = .drive
        cfg.driveConsent = true
        cfg.captureEnabled = false
        let session = ClientSession(config: cfg)
        session.handle(Envelope(type: EventType.labelUpdated, ts: 0, data: ["label": "Thinking"]))
        #expect(session.inFlight == nil && session.queue.isEmpty)
        session.userInput(.interrupt)
        #expect(session.connection.sentEvents == 1)
        session.userInput(.interrupt)
        #expect(session.connection.sentEvents == 1)
        session.handle(Envelope(type: EventType.labelUpdated, ts: 0, data: ["label": "Paused"]))
        session.handle(Envelope(type: EventType.labelUpdated, ts: 1, data: ["label": "Thinking"]))
        session.userInput(.interrupt)
        #expect(session.connection.sentEvents == 2)
    }

    @MainActor @Test func takeoverUsesTheExistingInputThresholdAndStopsLateCommands() {
        var config = SessionConfig()
        config.mode = .dryRun
        let s = ClientSession(config: config)
        let tap = UserInputTap(clock: s.clock)
        tap.agentBusy = { s.acceptsTakeover }
        tap.onDecision = { d, _ in s.userInput(d) }
        s.handle(Envelope(type: EventType.labelUpdated, ts: 0, data: ["label": "Thinking"]))
        #expect(s.acceptsTakeover)
        #expect(tap.handle(ObservedInput(kind: .keyDown, userData: QwenFall.eventTag, time: 0)) == .ignore)
        for i in 0..<8 {
            tap.handle(ObservedInput(kind: .mouseMove, time: 0.01 * Double(i), x: 12 * Double(i), y: 0))
        }
        #expect(!s.acceptsTakeover && s.connection.sentEvents == 1)
        s.handle(Envelope(type: EventType.labelUpdated, ts: 1, data: ["label": "Working"]))
        s.handle(Envelope(type: EventType.commands, ts: 1,
                          data: ["cmds": [["cmd_id": "late", "line": "click 10 10", "mode": "dry-run"]]]))
        #expect(!s.acceptsTakeover && !s.busy && s.queue.isEmpty && s.connection.sentEvents == 1)
        s.handle(Envelope(type: EventType.labelUpdated, ts: 2, data: ["label": "Paused"]))
        #expect(!s.acceptsTakeover)
        s.handle(Envelope(type: EventType.labelUpdated, ts: 3, data: ["label": "Working"]))
        #expect(s.acceptsTakeover)
    }

    @MainActor @Test func typingDuringGuideBackgroundOrConfirmationDoesNotCancelTheTask() {
        for mode in InputMode.allCases {
            var config = SessionConfig()
            config.mode = mode
            let s = ClientSession(config: config)
            #expect(!s.acceptsTakeover)
            s.handle(Envelope(type: EventType.labelUpdated, ts: 0, data: ["label": "Thinking"]))
            #expect(s.acceptsTakeover == (mode == .dryRun || mode == .drive))
            s.handle(Envelope(type: EventType.labelUpdated, ts: 1, data: ["label": "Waiting for you"]))
            #expect(!s.acceptsTakeover)
            s.handle(Envelope(type: EventType.labelUpdated, ts: 2, data: ["label": "Listening"]))
            #expect(!s.acceptsTakeover)
        }
    }

    /// A session with its overlay and a tap that macOS gives no keys, as after
    /// a rebuild that lost the permission.
    @MainActor func deafSession(_ mode: InputMode = .drive) -> (ClientSession, BuddyModel) {
        var config = SessionConfig()
        config.mode = mode
        config.driveConsent = true
        let o = OverlayController()
        o.model.visible = false
        let s = ClientSession(config: config, overlay: o)
        let tap = UserInputTap(clock: s.clock)
        tap.agentBusy = { s.acceptsTakeover }
        tap.onDecision = { d, _ in s.userInput(d) }
        s.tap = tap
        return (s, o.model)
    }

    @MainActor func label(_ s: ClientSession, _ l: String) {
        s.handle(Envelope(type: EventType.labelUpdated, ts: 0, data: ["label": .string(l)]))
    }

    @MainActor @Test func escTwiceStopsEvenWhenTheTapHearsNoKeys() {
        for mode in [InputMode.drive, .background] {
            let (s, m) = deafSession(mode)
            #expect(!s.wantsEscapeKey)  // nothing to stop: Esc stays with the app in front
            label(s, "Thinking")
            #expect(s.wantsEscapeKey && m.chatBox(at: BuddyModel.now)?.busy == true)
            s.escapeKeyPressed()
            #expect(s.wantsEscapeKey)  // still there for the second press
            s.escapeKeyPressed()
            #expect(s.stopped && s.connection.sentEvents >= 1)
            #expect(m.chatBox(at: BuddyModel.now) == ChatBoxContent(status: "Stopped"))
        }
    }

    @MainActor @Test func escTwiceStopsWhileTheSpeechIsStillBeingTranscribed() {
        let (s, m) = deafSession()
        m.set(state: .thinking)  // talk keys just released; the brain has not answered yet
        #expect(s.wantsEscapeKey)
        s.escapeKeyPressed()
        s.escapeKeyPressed()
        #expect(s.stopped && s.connection.sentEvents == 1 && m.chatBox(at: BuddyModel.now)?.busy == false)
    }

    @MainActor @Test func aWrittenAnswerGoesInTheCornerBoxWhenTheCompanionIsHidden() {
        let (s, m) = deafSession()
        var card: [String] = []
        s.events.say = { card.append($0) }
        s.queue = [WireCommand(cmdID: "c1", line: "answer \"One\\nTwo\"", mode: "drive")]
        s.pump()
        #expect(m.bubble?.text == "One\nTwo" && m.bubble?.written == true && card == ["One\nTwo"])
        #expect(s.overlay?.drawing.store.items.isEmpty == true)
        s.escapePressed()
        #expect(m.bubble == nil)
    }

    @MainActor @Test func aLateLabelDoesNotBringTheDotsBackAfterAStop() {
        let (s, m) = deafSession()
        label(s, "Working")
        s.userInput(.killAll)
        for l in ["Thinking", "Working", "Paused"] {
            label(s, l)
            #expect(m.chatBox(at: BuddyModel.now) == ChatBoxContent(status: "Stopped"))
        }
        s.resumeInput()  // the next request
        label(s, "Thinking")
        #expect(m.chatBox(at: BuddyModel.now)?.busy == true)
    }

    @MainActor @Test func qwenfallsOwnEscIsNotTakenForTheUsers() {
        let (s, _) = deafSession()
        #expect(s.sendsEscape("press escape") && s.sendsEscape("press esc") && !s.sendsEscape("press return") && !s.sendsEscape("type \"escape\""))
        label(s, "Working")
        #expect(s.wantsEscapeKey)
        s.queue = [WireCommand(cmdID: "c1", line: "press escape", mode: "dry-run")]
        s.pump()
        #expect(!s.wantsEscapeKey)
    }

    /// What macOS sends when a registered shortcut is pressed.
    @MainActor @Test func theEscapeShortcutHearsItsOwnPressOnly() throws {
        var presses = 0
        let key = EscapeKey { presses += 1 }
        for signature in [0x4646_4C4C, 0x4646_4553] {  // the talk shortcut's, then Esc's
            var event: EventRef?
            CreateEvent(nil, OSType(kEventClassKeyboard), UInt32(kEventHotKeyPressed), GetCurrentEventTime(), 0, &event)
            var id = EventHotKeyID(signature: OSType(signature), id: 1)
            SetEventParameter(event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID), MemoryLayout<EventHotKeyID>.size, &id)
            SendEventToEventTarget(try #require(event), GetApplicationEventTarget())
        }
        #expect(presses == 1 && !key.isOn)
        key.isOn = true
        #expect(key.isOn)
        key.isOn = false
        #expect(!key.isOn)
    }

    /// Sends what macOS sends for a registered shortcut.
    @MainActor func hotKey(_ kind: Int, _ id: Int, signature: OSType = AnswerKeys.signature) throws {
        var event: EventRef?
        CreateEvent(nil, OSType(kEventClassKeyboard), UInt32(kind), GetCurrentEventTime(), 0, &event)
        var hid = EventHotKeyID(signature: signature, id: UInt32(id))
        SetEventParameter(event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID), MemoryLayout<EventHotKeyID>.size, &hid)
        SendEventToEventTarget(try #require(event), GetApplicationEventTarget())
    }

    @MainActor @Test func returnAllowsAndDeleteDeclinesWhenTheKeyComesUp() throws {
        for (i, key) in AnswerKeys.keys.enumerated() {
            var answers: [Bool] = []
            var ready = false, downs = 0
            let keys = AnswerKeys(ready: { _ in ready }, onDown: { downs += 1 }, onAnswer: { answers.append($0) })
            #expect(!keys.isOn)
            keys.isOn = true
            try hotKey(kEventHotKeyPressed, i + 1)  // typed into the app in front as the question came up
            try hotKey(kEventHotKeyReleased, i + 1)
            #expect(answers.isEmpty && keys.isOn)
            ready = true
            try hotKey(kEventHotKeyReleased, i + 1)  // a key that went down before
            try hotKey(kEventHotKeyPressed, 1, signature: 0x4646_4553)  // Esc's shortcut
            #expect(answers.isEmpty)
            try hotKey(kEventHotKeyPressed, i + 1)
            #expect(answers.isEmpty && keys.isOn && downs == 1)  // the clock stops until it is up
            try hotKey(kEventHotKeyReleased, i + 1)
            #expect(answers == [key.approves] && !keys.isOn)  // off before an allowed `press return` is sent
        }
    }
}
