import Foundation
import Testing
@testable import TantisClient
@testable import TantisCore

/// Drive: the mouse is the user's until Autopilot starts, at once or after the
/// delay from Settings, and then only Esc twice or the talk keys take it back.
@Suite struct AutopilotTests {
    @MainActor func session(_ mode: InputMode = .drive, delay: Double = 2) -> (ClientSession, BuddyModel, UserInputTap) {
        var config = SessionConfig()
        config.autopilotDelay = delay
        config.mode = mode
        config.driveConsent = true
        let o = OverlayController()
        o.model.visible = false
        let s = ClientSession(config: config, overlay: o)
        let tap = UserInputTap(clock: s.clock)
        tap.agentBusy = { s.acceptsTakeover }
        tap.allowed = { s.allows($0) }
        tap.onDecision = { d, _ in s.userInput(d) }
        s.tap = tap
        o.model.onConfirm = { _, _ in }
        return (s, o.model, tap)
    }

    @MainActor func label(_ s: ClientSession, _ l: String) {
        s.handle(Envelope(type: EventType.labelUpdated, ts: 0, data: ["label": .string(l)]))
    }

    @MainActor func ask(_ s: ClientSession, autopilot: Bool = true) {
        label(s, "Waiting for you")
        s.handle(Envelope(type: EventType.confirmRequest, ts: 0, data: [
            "confirm_id": "a", "cmd_id": "c1", "summary": "Enter Autopilot", "countdown_s": 60, "autopilot": .bool(autopilot),
        ]))
    }

    /// A real movement: far more than any tolerance.
    @MainActor func shake(_ tap: UserInputTap, from t: Double = 0) {
        for i in 0..<20 { tap.handle(ObservedInput(kind: .mouseMove, time: t + 0.01 * Double(i), x: 40 * Double(i), y: 0)) }
        tap.handle(ObservedInput(kind: .scroll, time: t + 0.3))
    }

    @MainActor @Test func movingTheMouseDoesNotStopATask() {
        let (s, _, tap) = session()
        for l in ["Thinking", "Working"] {
            label(s, l)
            shake(tap)
            tap.handle(ObservedInput(kind: .mouseDown, time: 1))  // nothing has run yet
            #expect(s.acceptsTakeover && s.connection.sentEvents == 0)
        }
        tap.handle(ObservedInput(kind: .keyDown, keyCode: 0, time: 2))
        #expect(s.acceptsTakeover && s.connection.sentEvents == 0)  // nor does typing yet
        tap.handle(ObservedInput(kind: .keyDown, keyCode: Keys.escapeKeyCode, time: 3))
        #expect(!s.acceptsTakeover && s.connection.sentEvents == 1)
    }

    @MainActor func free(_ s: ClientSession, _ detail: String) {
        s.handle(Envelope(type: EventType.labelUpdated, ts: 0, data: ["label": "Working", "detail": .string(detail), "hands_free": true]))
    }

    /// The owner, 27 December: blue means hands off, so it ends with the last press, not minutes later with the paper.
    @MainActor @Test func theBoxIsClearOnceNothingMoreIsPressed() {
        let (s, m, tap) = session()
        label(s, "Working")
        ask(s)
        m.answerConfirm(true)
        label(s, "Working")
        #expect(s.autopilot && m.chatBox(at: BuddyModel.now)?.autopilot == true)
        let sent = s.connection.sentEvents
        free(s, "Planning the paper")
        #expect(!s.autopilot && s.handsFree)
        let box = m.chatBox(at: BuddyModel.now)
        #expect(box?.autopilot == false && box?.busy == true)  // still at work, in clear glass
        // The user goes on with their own work, and the paper is written all the same.
        for l in ["Working", "Writing the abstract", "Reading it through once more"] {
            label(s, l)
            shake(tap, from: 10)
            tap.handle(ObservedInput(kind: .mouseDown, time: 11))
            tap.handle(ObservedInput(kind: .keyDown, keyCode: 0, time: 12))
            #expect(s.connection.sentEvents == sent && s.handsFree && !s.autopilot, "\(l)")
        }
        label(s, "Listening")
        #expect(!s.handsFree)
    }

    /// Something has to be pressed after all: it asks, and is blue again.
    @MainActor @Test func itTurnsBlueAgainWhenTheMouseIsNeeded() {
        let (s, m, _) = session(delay: 0)
        label(s, "Working")
        ask(s)
        #expect(s.autopilot)
        free(s, "Writing the summary")
        #expect(!s.autopilot)
        ask(s)
        #expect(s.autopilot && m.chatBox(at: BuddyModel.now)?.autopilot == true)
    }

    /// A page was only opened, without Autopilot: a click stops that, but not the writing after it.
    @MainActor @Test func theNextTaskIsNotFreeBecauseTheLastOneWas() {
        let (s, _, tap) = session()
        free(s, "Writing the summary")
        label(s, "Listening")
        label(s, "Working")
        #expect(!s.handsFree)
        tap.handle(ObservedInput(kind: .keyDown, keyCode: Keys.escapeKeyCode, time: 3))
        #expect(!s.acceptsTakeover)
    }

    @MainActor @Test func lettingGoOfTheTalkKeysDoesNotStopWhatWasSaid() {
        let option: UInt64 = 0x80000
        for mode in [InputMode.drive, .dryRun] {
            let (s, _, tap) = session(mode)
            tap.handle(ObservedInput(kind: .flagsChanged, time: 0, flags: option))
            tap.handle(ObservedInput(kind: .keyDown, keyCode: 49, time: 0.1))
            label(s, "Thinking")  // the words were ready before both keys were up
            tap.handle(ObservedInput(kind: .keyDown, keyCode: 49, time: 0.2, repeats: true))
            tap.handle(ObservedInput(kind: .flagsChanged, time: 0.25, flags: 0))
            #expect(s.acceptsTakeover && s.connection.sentEvents == 0)
        }
    }

    @MainActor @Test func speakingAgainStopsWhateverRuns() {
        for mode in InputMode.allCases {
            for l in ["Thinking", "Working", "Copying 2 of 6", "Waiting for you"] {
                let (s, m, _) = session(mode)
                #expect(!s.talkStarted() && s.connection.sentEvents == 0)  // nothing to stop
                label(s, l)
                #expect(s.talkStarted() && s.yielding && s.connection.sentEvents == 1, "\(mode) \(l)")
                #expect(m.state == .idle && m.chatBox(at: BuddyModel.now)?.busy != true)
            }
        }
    }

    @MainActor @Test func speakingAgainStopsAutopilotToo() {
        let (s, m, tap) = session()
        label(s, "Working")
        ask(s)
        m.answerConfirm(true)
        label(s, "Working")
        s.queue = [WireCommand(cmdID: "c1", line: "press tab", mode: "dry-run"), WireCommand(cmdID: "c2", line: "press tab", mode: "dry-run")]
        shake(tap)
        #expect(s.autopilot && s.acceptsTakeover)
        #expect(s.talkStarted() && !s.autopilot && s.queue.isEmpty && !s.busy)
    }

    /// The words of the last request are still being read; no label came yet.
    @MainActor @Test func speakingAgainStopsTheReadingOfTheLastWords() {
        let (s, m, _) = session()
        m.set(state: .thinking)
        #expect(s.talkStarted() && s.connection.sentEvents == 1)
    }

    @MainActor @Test func aQuestionWaitsForTheSpokenAnswer() {
        let (s, m, _) = session()
        label(s, "Working")
        ask(s, autopilot: false)
        let sent = s.connection.sentEvents
        #expect(!s.talkStarted() && m.confirm != nil && s.connection.sentEvents == sent)
    }

    /// What the stopped task still sends must not cover "Listening".
    @MainActor @Test func nothingOfTheStoppedTaskShowsWhileTheUserSpeaks() {
        let (s, m, _) = session()
        var said: [String] = [], errors = 0
        s.events.say = { said.append($0) }
        s.events.error = { _ in errors += 1 }
        label(s, "Working")
        s.talkStarted()
        s.resumeInput()
        m.clearConversation()
        m.set(state: .listening)
        func old() {
            for l in ["Working", "Listening", "Copying 3 of 6"] { label(s, l) }
            s.handle(Envelope(type: EventType.say, ts: 0, data: ["text": "old"]))
            s.handle(Envelope(type: EventType.error, ts: 0, data: ["code": "timeout", "message": "old"]))
            s.handle(Envelope(type: EventType.liveTranscript, ts: 0, data: ["role": "user", "text": "old", "final": true]))
            s.handle(Envelope(type: EventType.taskUpdated, ts: 0, data: ["task_id": "1", "title": "old", "state": "done", "summary": "old"]))
            s.handle(Envelope(type: EventType.commands, ts: 0, data: ["cmds": [["cmd_id": "late", "line": "click 10 10", "mode": "dry-run"]]]))
            #expect(m.state == .listening && m.bubble == nil && said.isEmpty && errors == 0 && !s.busy && s.queue.isEmpty)
        }
        old()
        s.talkStarted()  // once more before the brain answered
        m.set(state: .listening)
        label(s, "Paused")
        #expect(s.yielding)
        old()
        label(s, "Paused")
        #expect(!s.yielding && m.state == .listening)
        label(s, "Thinking")  // the new request
        #expect(m.state == .thinking && s.acceptsTakeover)
        s.handle(Envelope(type: EventType.say, ts: 0, data: ["text": "new"]))
        #expect(said == ["new"])
    }

    @MainActor @Test func copyingShowsHowFarItIs() {
        let (s, m, _) = session()
        label(s, "Copying 2 of 6")
        #expect(m.state == .working && m.labelText == "Copying 2 of 6" && s.stoppable)
    }

    @MainActor @Test func aClickStopsATaskThatIsTyping() {
        let (s, _, tap) = session()
        label(s, "Working")
        s.queue = [WireCommand(cmdID: "c1", line: "press tab", mode: "dry-run")]
        s.pump()
        shake(tap)
        #expect(s.acceptsTakeover)
        tap.handle(ObservedInput(kind: .mouseDown, time: 1))
        #expect(!s.acceptsTakeover)
    }

    @MainActor @Test func typingStopsATaskThatIsTyping() {
        let (s, _, tap) = session()
        label(s, "Working")
        s.queue = [WireCommand(cmdID: "c1", line: "press tab", mode: "dry-run")]
        s.pump()
        tap.handle(ObservedInput(kind: .keyDown, keyCode: 0, time: 1))
        #expect(!s.acceptsTakeover)
    }

    @MainActor @Test func yesTurnsTheBoxNavyAndOnlyEscTwiceStops() {
        let (s, m, tap) = session()
        label(s, "Working")
        ask(s)
        shake(tap)
        #expect(!m.showsTrail)  // nothing moves on screen before a yes
        #expect(m.chatBox(at: BuddyModel.now) == ChatBoxContent(confirm: "Enter Autopilot", startsAutopilot: true))  // still clear glass
        m.answerConfirm(true)
        label(s, "Working")
        #expect(m.showsTrail)
        #expect(s.autopilot && m.chatBox(at: BuddyModel.now) == ChatBoxContent(busy: true, autopilot: true))
        shake(tap, from: 1)
        for kind in [ObservedInput.Kind.mouseDown, .mouseDrag, .flagsChanged] { tap.handle(ObservedInput(kind: kind, time: 2)) }
        tap.handle(ObservedInput(kind: .keyDown, keyCode: 0, time: 2))
        tap.handle(ObservedInput(kind: .keyDown, keyCode: Keys.escapeKeyCode, time: 3))
        #expect(s.autopilot && s.acceptsTakeover && !s.stopped)
        tap.handle(ObservedInput(kind: .keyDown, keyCode: Keys.escapeKeyCode, time: 3.4))
        #expect(s.stopped && !s.autopilot && m.chatBox(at: BuddyModel.now) == ChatBoxContent(status: "Stopped"))
    }

    /// Moves the question's clock back, so its time is up by `late` seconds.
    @MainActor func runOut(_ m: BuddyModel, late: Double = 0.1) {
        m.confirm?.start = BuddyModel.now - (m.confirm?.total ?? 0) - late
        m.advance(pointer: .zero)
    }

    @MainActor @Test func withoutADelayAutopilotStartsAtOnce() {
        let (s, m, _) = session(delay: 0)
        var sent: [Bool] = []
        m.onConfirm = { _, ok in sent.append(ok) }
        label(s, "Working")
        ask(s)
        #expect(s.autopilot && sent == [true] && m.confirm == nil)
        #expect(m.chatBox(at: BuddyModel.now) == ChatBoxContent(busy: true, autopilot: true))
        ask(s, autopilot: false)  // every other question still waits for an answer
        #expect(m.confirm != nil && sent == [true])
    }

    @MainActor @Test func theDelayCanChangeOnAnOpenSession() {
        let (s, m, _) = session(delay: 0)
        s.autopilotDelay = 5
        label(s, "Working")
        ask(s)
        #expect(m.confirm?.total == 5 && !s.autopilot)
    }

    @MainActor @Test func autopilotStartsByItselfAfterTheDelay() {
        let (s, m, _) = session()
        var sent: [Bool] = []
        m.onConfirm = { _, ok in sent.append(ok) }
        label(s, "Working")
        ask(s)
        #expect(m.confirm?.total == 2)  // not the brain's 60 s
        m.advance(pointer: .zero)
        #expect(m.confirm != nil && !s.autopilot && sent.isEmpty)
        runOut(m)
        #expect(s.autopilot && sent == [true])
    }

    @MainActor @Test func everyOtherQuestionStillEndsWithNo() {
        let (s, m, _) = session()
        var sent: [Bool] = []
        m.onConfirm = { _, ok in sent.append(ok) }
        label(s, "Working")
        ask(s, autopilot: false)
        m.confirm?.start = BuddyModel.now - 100
        m.advance(pointer: .zero)
        #expect(!s.autopilot && sent == [false])
    }

    @MainActor @Test func nothingStartsAutopilotOnceItWasStopped() {
        let ways: [(String, (ClientSession, BuddyModel) -> Void)] = [
            ("Delete", { _, m in m.answerConfirm(false) }),
            ("Esc", { s, _ in s.escapeKeyPressed() }),
            ("the talk key", { s, _ in s.talkStarted() }),
            ("Stop", { s, _ in s.userStop() }),
            ("a spoken stop, or the end of the task", { s, _ in self.label(s, "Listening") }),
        ]
        for (name, stop) in ways {
            let (s, m, _) = session()
            var sent: [Bool] = []
            m.onConfirm = { _, ok in sent.append(ok) }
            label(s, "Working")
            ask(s)
            stop(s, m)
            #expect(m.confirm == nil && sent == [false], "\(name)")
            m.advance(pointer: .zero)
            #expect(!s.autopilot, "\(name)")
        }
    }

    @MainActor @Test func aMacThatSleptThroughTheCountdownDoesNotStartIt() {
        let (s, m, _) = session()
        label(s, "Working")
        ask(s)
        runOut(m, late: 30)
        #expect(m.confirm == nil && !s.autopilot)
    }

    @MainActor @Test func holdingTheKeyDownStopsTheClock() {
        let (s, m, _) = session()
        label(s, "Working")
        ask(s)
        m.hoverConfirm(true)
        m.confirm?.start -= 10
        m.confirm?.hoverStart? -= 10
        m.advance(pointer: .zero)
        #expect(m.confirm != nil && !s.autopilot)
    }

    @MainActor func block(_ s: ClientSession, _ reason: String) {
        s.handle(Envelope(type: EventType.safetyFinished, ts: 0, data: ["cmd_id": "c1", "outcome": "block", "reason": .string(reason)]))
    }

    @MainActor @Test func theTagStaysForTheWholeTask() {
        let (s, m, _) = session()
        label(s, "Working")
        ask(s)
        m.answerConfirm(true)
        label(s, "Working")
        func tagged() -> Bool { m.chatBox(at: BuddyModel.now).map { $0.autopilot && $0.busy } ?? false }
        for state in BuddyState.allCases {  // nothing the box shows takes it away
            m.set(state: state)
            #expect(tagged(), "\(state)")
        }
        m.say("Halfway there.")
        #expect(tagged() && m.chatBox(at: BuddyModel.now)?.reply == "Halfway there.")
        ask(s, autopilot: false)  // another question in between
        #expect(m.chatBox(at: BuddyModel.now) == ChatBoxContent(confirm: "Enter Autopilot", autopilot: true))
        m.answerConfirm(true)
        m.visible = true  // also next to the companion
        #expect(tagged())
        m.visible = false
        label(s, "Listening")
        #expect(m.chatBox(at: BuddyModel.now)?.autopilot != true)
    }

    @MainActor @Test func anErrorInTheMiddleGivesWayToTheDotsAgain() {
        let (s, m, _) = session()
        label(s, "Working")
        block(s, "repeated action")
        #expect(m.state == .working)  // skipped, not an error
        block(s, "Blocked for safety")
        #expect(m.state == .error)
        m.advance(pointer: .zero, now: BuddyModel.now + 10)
        #expect(m.state == .working && m.chatBox(at: BuddyModel.now)?.busy == true)
        block(s, "Blocked for safety")
        label(s, "Listening")
        m.showError("Task stopped")
        m.advance(pointer: .zero, now: BuddyModel.now + 10)
        #expect(m.state == .idle)
    }

    @MainActor @Test func itEndsWithTheTask() {
        let (s, m, _) = session()
        for end in ["Listening", "Paused"] {
            label(s, "Working")
            ask(s)
            m.answerConfirm(true)
            #expect(s.autopilot)
            label(s, end)
            #expect(!s.autopilot)
        }
    }

    @MainActor func done(_ s: ClientSession, _ summary: String?) {
        var data: [String: JSONValue] = ["task_id": "1", "state": "done", "title": "turn off Bluetooth"]
        if let summary { data["summary"] = .string(summary) }
        s.handle(Envelope(type: EventType.taskUpdated, ts: 0, data: .object(data)))
        label(s, "Listening")
    }

    @MainActor @Test func theSummaryComesInWordByWordThenTheNavyGoes() {
        let (s, m, _) = session()
        label(s, "Working")
        ask(s)
        m.answerConfirm(true)
        done(s, "Bluetooth turned off")
        let t = BuddyModel.now
        // Word by word in the navy, half a second still, then it drains and stays clear a little.
        #expect(!s.autopilot && m.chatBox(at: t) == ChatBoxContent(summary: "Bluetooth turned off", shown: 1, autopilot: true))
        #expect(m.chatBox(at: t + 0.7) == ChatBoxContent(summary: "Bluetooth turned off", autopilot: true))
        #expect(m.chatBox(at: t + 0.8) == ChatBoxContent(summary: "Bluetooth turned off"))
        #expect(m.chatBox(at: t + 3.2)?.summary != nil && m.chatBox(at: t + 3.3) == nil)
    }

    @MainActor @Test func noSummaryNextToAReplyOrAfterTheNextRequestOrAStop() {
        let (s, m, _) = session()
        done(s, nil)  // a question or an instant command
        #expect(m.chatBox(at: BuddyModel.now) == nil)
        m.say("Two of them are unread.")
        done(s, "Done")
        #expect(m.chatBox(at: BuddyModel.now + 1) == ChatBoxContent(reply: "Two of them are unread."))
        for next in [{ m.clearConversation() }, { self.label(s, "Thinking") }, { self.label(s, "Paused") }] {
            m.clearConversation()
            done(s, "Done")
            #expect(m.chatBox(at: BuddyModel.now)?.summary == "Done")
            next()
            #expect(m.chatBox(at: BuddyModel.now)?.summary == nil)
        }
    }

    @Test func theWaterComesAndGoesAtTheRight() {
        let box = CGRect(x: 0, y: 0, width: 200, height: 40)
        func wet(_ level: CGFloat) -> [Bool] {
            let p = Water(level: level).path(in: box)
            return [10, 190].map { p.contains(CGPoint(x: $0, y: 20)) }
        }
        #expect(wet(0) == [false, false] && wet(0.5) == [false, true] && wet(1) == [true, true])
        #expect(Pour(level: 0).path(in: box).isEmpty && !Pour(level: 0.4).path(in: box).isEmpty && Pour(level: 1).path(in: box).isEmpty)
    }

    @Test func theBoxWobblesAndComesToRest() {
        let size = CGSize(width: 200, height: 40)
        #expect(Wobble(turns: 1).effectValue(size: size).isIdentity && Wobble(turns: 2).effectValue(size: size).isIdentity)
        let wide = Wobble(turns: 1.08).effectValue(size: size)
        #expect(wide.m11 > 1 && wide.m22 < 1 && abs(200 * wide.m11 + wide.m31 - 200) < 0.001)  // the right edge stays
        #expect(abs(Wobble(turns: 1.75).give) < abs(Wobble(turns: 1.08).give) / 3)
    }

    @Test func theWordsGoByTheBrightnessUnderTheBox() {
        // White under a box at the top right, black everywhere else.
        var p = Data(repeating: 0, count: 210 * 240 * 4)
        for y in 0..<20 { for x in 110..<210 { for c in 0..<4 { p[4 * (y * 210 + x) + c] = 255 } } }
        func light(_ box: CGSize) -> Double { UnderBubble.light(p, width: 210, under: UnderBubble.frame(in: box), box: box, scale: 0.5) }
        #expect(light(CGSize(width: 200, height: 40)) > 0.99 && light(CGSize(width: 412, height: 464)) < 0.2)
        let r = UnderBubble.frame(in: CGSize(width: 412, height: 464))  // the largest box fits
        #expect(r.minX <= 0 && r.maxX == 412 && r.minY == 0 && r.maxY >= 464)
    }

    @MainActor @Test func noAndOtherQuestionsDoNotStartIt() {
        let (s, m, _) = session()
        ask(s)
        m.answerConfirm(false)
        #expect(!s.autopilot)
        ask(s, autopilot: false)
        m.answerConfirm(true)
        #expect(!s.autopilot)
    }

    @MainActor @Test func onlyDriveWithABoxToAskInOffersIt() {
        #expect(session().0.capabilities.contains("autopilot"))
        #expect(!session(.background).0.capabilities.contains("autopilot"))
        #expect(!session(.dryRun).0.allows(ObservedInput(kind: .mouseMove, time: 0)))
        var config = SessionConfig()
        config.mode = .drive
        config.driveConsent = true
        let bare = ClientSession(config: config)
        #expect(!bare.capabilities.contains("autopilot") && !bare.allows(ObservedInput(kind: .mouseMove, time: 0)))
    }
}
