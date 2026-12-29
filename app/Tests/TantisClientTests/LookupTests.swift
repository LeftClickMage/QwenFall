import AppKit
import Foundation
import SwiftUI
import Testing
@testable import TantisClient
@testable import TantisCore

/// Hidden Lookup: the box fills with violet, the mouse stays the user's, and it asks only when Settings say so.
@Suite struct LookupTests {
    @MainActor func session(_ mode: InputMode = .drive, ask: Bool = false) -> (ClientSession, BuddyModel, UserInputTap) {
        var config = SessionConfig()
        config.mode = mode
        config.driveConsent = true
        config.askBeforeLookup = ask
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

    @MainActor func label(_ s: ClientSession, _ l: String, lookup: Bool? = nil) {
        var data: [String: JSONValue] = ["label": .string(l)]
        if let lookup { data["lookup"] = .bool(lookup) }
        s.handle(Envelope(type: EventType.labelUpdated, ts: 0, data: .object(data)))
    }

    static let asked = "Look up \u{201C}how to descale a kettle\u{201D} online"  // what would leave the Mac is read before it does

    @MainActor func ask(_ s: ClientSession) {
        s.handle(Envelope(type: EventType.confirmRequest, ts: 0, data: [
            "confirm_id": "a", "cmd_id": "c1", "summary": .string(Self.asked), "countdown_s": 60, "lookup": true,
        ]))
    }

    /// What went to the brain as answers.
    @MainActor func replies(_ s: ClientSession) -> (() -> [Bool]) {
        let box = Box()
        s.connection.sentTap = { if $0.type == EventType.confirmReply, let r = try? $0.payload(ConfirmReply.self) { box.all.append(r.approved) } }
        return { box.all }
    }
    final class Box { var all: [Bool] = [] }

    @MainActor @Test func theLabelBeginsAndEndsIt() {
        let (s, m, _) = session()
        label(s, "Working")
        #expect(!m.lookup && m.chatBox(at: BuddyModel.now)?.liquid == nil)
        label(s, "Working", lookup: true)
        #expect(m.lookup && m.chatBox(at: BuddyModel.now)?.liquid == .violet)
        label(s, "Working")  // absent: no change
        #expect(m.lookup)
        label(s, "Working", lookup: false)
        #expect(!m.lookup)
    }

    @MainActor @Test func listeningPausedStopErrorAndDoneEndIt() {
        let ends: [(String, (ClientSession) -> Void)] = [
            ("Listening", { self.label($0, "Listening") }),
            ("Paused", { self.label($0, "Paused") }),
            ("stop", { $0.userStop() }),
            ("talk keys", { _ = $0.talkStarted() }),
            ("error", { $0.handle(Envelope(type: EventType.error, ts: 0, data: ["code": "model", "message": "no model"])) }),
            ("done", { $0.handle(Envelope(type: EventType.taskUpdated, ts: 0, data: ["task_id": "t", "title": "x", "state": "done"])) }),
            ("disconnect", { $0.close() }),
        ]
        for (name, end) in ends {
            let (s, m, _) = session()
            label(s, "Working", lookup: true)
            #expect(m.lookup, "\(name)")
            end(s)
            #expect(!m.lookup, "\(name)")
        }
    }

    @MainActor @Test func aRequestThatIsRefusedMeanwhileDoesNotEndIt() {
        let (s, m, _) = session()
        label(s, "Working", lookup: true)
        s.handle(Envelope(type: EventType.error, ts: 0, data: ["code": "bad_event", "message": "Invalid event or busy session"]))
        #expect(m.lookup)
        label(s, "Working", lookup: false)
        #expect(!m.lookup)
    }

    @MainActor @Test func mouseAndKeysDoNotStopItButEscTwiceDoes() {
        for mode in [InputMode.drive, .dryRun] {
            let (s, _, tap) = session(mode)
            label(s, "Working", lookup: true)
            for i in 0..<20 { tap.handle(ObservedInput(kind: .mouseMove, time: 0.01 * Double(i), x: 40 * Double(i), y: 0)) }
            tap.handle(ObservedInput(kind: .mouseDown, time: 1))
            tap.handle(ObservedInput(kind: .keyDown, keyCode: 0, time: 2))
            tap.handle(ObservedInput(kind: .keyDown, keyCode: Keys.escapeKeyCode, time: 3))
            #expect(s.connection.sentEvents == 0 && !s.stopped, "\(mode)")
            tap.handle(ObservedInput(kind: .keyDown, keyCode: Keys.escapeKeyCode, time: 3.2))
            #expect(s.stopped, "\(mode)")
        }
    }

    @MainActor @Test func autopilotWinsAndOneLiquidFollowsTheOther() {
        let (s, m, _) = session()
        label(s, "Working", lookup: true)
        m.autopilot = true
        #expect(m.chatBox(at: BuddyModel.now)?.liquid == .navy)
        m.endAutopilot()
        #expect(m.chatBox(at: BuddyModel.now)?.liquid == .violet)
        m.autopilot = true
        label(s, "Working", lookup: false)
        #expect(m.chatBox(at: BuddyModel.now)?.liquid == .navy)
    }

    @MainActor @Test func theBoxStaysUpWithTheCompanionOnAndHasNoTrail() {
        let m = BuddyModel()
        m.beginLookup()
        #expect(m.chatBox(at: BuddyModel.now) == ChatBoxContent(busy: true, lookup: true))
        #expect(m.showsTrail)  // the companion's own, as ever
        m.visible = false
        #expect(!m.showsTrail && !m.autopilot)
    }

    @MainActor @Test func itSaysWhatItDoesAndNoMore() {
        let m = BuddyModel()
        m.visible = false
        m.showsActivity = true
        m.beginLookup()
        m.setLabel("Working", detail: "Looking it up")
        m.advance(pointer: .zero, now: BuddyModel.now + 1)
        let c = m.chatBox(at: BuddyModel.now + 1)
        #expect(c?.activity == "Looking it up" && c?.takesClicks == false)
    }

    @MainActor @Test func aWrittenAnswerIsReadOnClearGlass() {
        let m = BuddyModel()
        m.visible = false
        m.beginLookup()
        m.answer("## Title\n- a long enough answer")
        #expect(m.chatBox(at: BuddyModel.now)?.liquid == nil)
    }

    @MainActor @Test func theClientSaysItCan() {
        #expect(session().0.capabilities.contains("lookup"))
        #expect(!ClientSession(config: SessionConfig()).capabilities.contains("lookup"))  // no overlay
    }

    @MainActor @Test func withAskingOffItAnswersYesAtOnce() {
        let (s, m, _) = session()
        let sent = replies(s)
        label(s, "Waiting for you")
        ask(s)
        #expect(sent() == [true] && m.confirm == nil && m.state == .working)
    }

    @MainActor @Test func withoutAnOverlayAskingOffStillSaysYes() {
        let s = ClientSession(config: SessionConfig())
        let sent = replies(s)
        ask(s)
        #expect(sent() == [true])
    }

    @MainActor @Test func withAskingOnItIsANormalQuestionAndSilenceIsNo() {
        for (answer, expected) in [(true as Bool?, true), (false, false), (nil, false)] {
            let (s, m, _) = session(ask: true)
            var got: [Bool] = []
            m.onConfirm = { _, ok in got.append(ok) }
            label(s, "Waiting for you")
            ask(s)
            #expect(got.isEmpty && m.asksAloud)  // a spoken yes or no counts
            #expect(m.confirm?.summary == Self.asked && m.confirm?.autopilot == false)
            #expect(m.chatBox(at: BuddyModel.now)?.confirm == Self.asked)
            if let answer { m.answerConfirm(answer) } else { m.advance(pointer: .zero, now: BuddyModel.now + 60) }
            #expect(got == [expected])
            #expect(m.state == .working)  // the task goes on without it too
        }
    }
}

/// White words stay at 4.5:1 on the liquids wherever they are, over the lightest and the darkest window.
@Suite struct LiquidContrastTests {
    typealias RGB = (Double, Double, Double)

    static func rgb(_ c: Color) -> RGB {
        let n = NSColor(c).usingColorSpace(.sRGB)!
        return (n.redComponent, n.greenComponent, n.blueComponent)
    }
    static func over(_ top: RGB, _ alpha: Double, _ under: RGB) -> RGB {
        (top.0 * alpha + under.0 * (1 - alpha), top.1 * alpha + under.1 * (1 - alpha), top.2 * alpha + under.2 * (1 - alpha))
    }
    static func luminance(_ c: RGB) -> Double {
        func lin(_ v: Double) -> Double { v <= 0.03928 ? v / 12.92 : pow((v + 0.055) / 1.055, 2.4) }
        return 0.2126 * lin(c.0) + 0.7152 * lin(c.1) + 0.0722 * lin(c.2)
    }
    static func ratio(_ a: RGB, _ b: RGB) -> Double {
        let (x, y) = (luminance(a), luminance(b))
        return (max(x, y) + 0.05) / (min(x, y) + 0.05)
    }
    static let white: RGB = (1, 1, 1), black: RGB = (0, 0, 0)

    @Test func whiteWordsOnBothLiquids() {
        for liquid in [Liquid.navy, .violet] {
            for window in [Self.white, Self.black] {
                var behind = Self.over(Self.rgb(liquid.color), liquid.depth, window)
                if liquid.magic > 0 {  // the soft light and a speck behind a letter, both at their brightest
                    behind = Self.over(Self.rgb(Theme.Palette.glow), Glint.glow, behind)
                    behind = Self.over(Self.rgb(Theme.Palette.lavender), Glint.deep, behind)
                }
                #expect(Self.ratio(Self.white, behind) >= 4.5, "\(liquid.magic)")
            }
        }
    }

    @Test func theBrightGlintsStayInTheMargin() {
        for size in [CGSize(width: 56, height: 32), CGSize(width: 290, height: 52), CGSize(width: 420, height: 480)] {
            let words = CGRect(origin: .zero, size: size).insetBy(dx: Glint.margin.width, dy: Glint.margin.height)
            let all = Glint.all(in: size)
            #expect(all.count >= 6 && all.count <= 28)
            for g in all where g.alpha > Glint.deep {
                #expect(!words.intersects(CGRect(x: g.center.x - g.radius, y: g.center.y - g.radius, width: 2 * g.radius, height: 2 * g.radius).insetBy(dx: 0.5, dy: 0.5)), "\(size) \(g)")
            }
        }
    }
}
