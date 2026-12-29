import AppKit
import SwiftUI
import Testing
@testable import TantisCore
@testable import TantisClient

/// The corner chat box that stands in for the companion when it is hidden.
@MainActor struct ChatBoxTests {
    func hiddenBuddy() -> BuddyModel {
        let m = BuddyModel()
        m.visible = false
        return m
    }

    /// Marks off: the window is there only while Tantis shows or asks something.
    @Test func withoutMarksTheWindowIsNeededOnlyForWhatTantisSays() {
        let t = BuddyModel.now
        func needs(_ change: (BuddyModel) -> Void) -> Bool {
            let m = hiddenBuddy()
            change(m)
            return OverlayController.needsWindow(m, at: t + 0.1)
        }
        #expect(!needs { _ in })
        #expect(!needs { $0.draw(.init(shape: "circle", rect: .zero, color: .red, until: t + 9)) })
        #expect(!needs { $0.clickRipple(at: .zero) })
        #expect(needs { $0.visible = true })
        #expect(needs { $0.microphoneOpen = true })
        #expect(needs { $0.say("Mail is open.") })
        #expect(needs { $0.answer("Four.") })
        #expect(needs { $0.setLabel("Thinking") })
        #expect(needs { $0.showError("No network") })
        #expect(needs { $0.autopilot = true })
        #expect(needs { $0.requestConfirm(id: "a", summary: "Enter Autopilot?", countdown: 3, autopilot: true) })
    }

    @Test func withoutMarksAnIdleOverlayRestsAndWakesAtOnce() {
        let o = OverlayController(model: hiddenBuddy())
        o.setMarks(false)  // never shown: no windows
        #expect(!o.marks && !o.drawing.enabled && o.panels.isEmpty && o.drawing.panels.isEmpty)
        let t = BuddyModel.now + 10
        #expect((0..<60).filter { !o.rest(now: t + Double($0) / 60) }.count == 10)
        o.model.requestConfirm(id: "a", summary: "Send it", countdown: 3)
        #expect((0..<6).allSatisfy { !o.rest(now: t + 1 + Double($0) / 60) })  // every step runs, so the countdown does too
        o.setMarks(true)
        #expect(o.marks && o.drawing.enabled)
    }

    @Test func staysAwayWhileTheBuddyIsShown() {
        let m = BuddyModel()
        m.microphoneOpen = true
        m.set(state: .listening)
        m.transcript("open the mail app")
        #expect(m.chatBox(at: BuddyModel.now) == nil)
    }

    @Test func aWrittenAnswerStandsInTheCornerAlsoWithTheBuddy() {
        let m = BuddyModel(), t = BuddyModel.now
        m.answer("Seal\n![A seal](https://example.com/seal.jpg)", sources: [.init(name: "a.org", url: "https://a.org/x")], pictures: true)
        #expect(m.visible && m.chatBox(at: t)?.pictures == true)
        #expect(m.chatBox(at: t)?.copyText == "Seal\nhttps://a.org/x")
        #expect(m.replyExtra(m.bubble!) > BuddyModel.pictureSeconds)
        #expect(m.photos?.row.map(\.alt) == ["A seal"] && m.photos?.pages.values.first?.host() == "a.org")  // the menu's card has it too
        m.microphoneOpen = true  // the next request is heard beside the pointer
        #expect(m.chatBox(at: t) == nil)
        m.microphoneOpen = false
        m.say("Mail is open.")  // a spoken line stays beside the pointer
        #expect(m.chatBox(at: t) == nil && m.photos == nil)
        m.answer("![x](https://example.com/x.jpg)")  // a model's words load nothing
        #expect(m.photos == nil)
    }

    @Test func showsWhileTheMicIsOpenButNotForTheBrainsRestingLabel() {
        let m = hiddenBuddy()
        m.setLabel("Listening")  // what the brain sends on connecting
        #expect(m.chatBox(at: BuddyModel.now) == nil)
        m.microphoneOpen = true
        #expect(m.chatBox(at: BuddyModel.now + 60) == ChatBoxContent(status: "Listening"))
    }

    /// `seconds` of frames, as the overlay steps them.
    func play(_ m: BuddyModel, from t: Double, seconds: Double) -> Double {
        for i in 0..<Int(seconds * 60) { m.advance(pointer: .zero, now: t + Double(i) / 60) }
        return t + seconds
    }

    func talking() -> BuddyModel {
        let m = hiddenBuddy()
        m.microphoneOpen = true
        m.set(state: .listening)
        return m
    }

    @Test func wordsComeInOneAtATimeWhileTheUserSpeaks() {
        let m = talking()
        m.transcript("open the mail app", final: false)
        var t = BuddyModel.now, seen = [0]
        for _ in 0..<60 {
            m.advance(pointer: .zero, now: t)
            t += 1.0 / 60
            if m.shownWords.count != seen.last { seen.append(m.shownWords.count) }
        }
        #expect(seen == [0, 1, 2, 3, 4])
        #expect(m.chatBox(at: t) == ChatBoxContent(words: ["open", "the", "mail", "app"]))
    }

    @Test func aWordHeardDifferentlyChangesInPlace() {
        let m = talking()
        m.transcript("the great dip", final: false)
        let t = play(m, from: BuddyModel.now, seconds: 1)
        m.transcript("the Great Depression and", final: false)
        m.advance(pointer: .zero, now: t)
        #expect(m.shownWords.prefix(3) == ["the", "Great", "Depression"])
    }

    @Test func afterTheReleaseTheWordsThenTheDotsThenOnlyTheReply() {
        let m = talking()
        m.transcript("open the mail app", final: false)
        let t = play(m, from: BuddyModel.now, seconds: 1)
        m.microphoneOpen = false
        m.set(state: .thinking)
        #expect(m.chatBox(at: t) == ChatBoxContent(words: ["open", "the", "mail", "app"], sent: true))
        m.transcript("Open the mail app.")  // the final text, for the record
        m.setLabel("Working", detail: "Opening Mail")  // the words wait for it
        #expect(m.chatBox(at: play(m, from: t, seconds: 1)) == ChatBoxContent(busy: true, activity: "Opening Mail", tells: true))
        m.setLabel("Listening")  // the task ended
        m.say("Mail is open.")
        #expect(m.chatBox(at: BuddyModel.now) == ChatBoxContent(reply: "Mail is open.", shown: 1))
        #expect(m.chatBox(at: BuddyModel.now + 1) == ChatBoxContent(reply: "Mail is open."))
        m.clearConversation()
        #expect(m.chatBox(at: BuddyModel.now) == nil && m.heard.isEmpty && m.shownWords.isEmpty)
    }

    /// 26 December: "it said the correct thing, but then jumped again with the same text". What was asked went into dots
    /// that nobody saw, and the box with the answer was taken for the one with the dots and came in again.
    @Test func whatComesBeforeTheDotsComesInOnlyOnce() {
        let comes: [(String, (BuddyModel) -> Void)] = [
            ("message", { $0.showError("I only heard “Yeah.” Tell me what to do.") }), ("answer", { $0.say("It is a quarter to five.") }),
            ("long answer", { $0.answer("It is a quarter to five.") }), ("summary", { $0.finish("Opened Notes") }),
            ("question", { $0.requestConfirm(id: "1", summary: "Quit Notes", countdown: 30) }),
        ]
        for (what, come) in comes {
            for wait in [0.0, 1.25] {  // at once, and while the words are already on their way into the dots
                let m = talking()
                m.transcript("yeah", final: false)
                _ = play(m, from: BuddyModel.now, seconds: 0.3)
                m.microphoneOpen = false
                m.set(state: .thinking)
                m.transcript("Yeah.")
                #expect(m.chatBox(at: BuddyModel.now)?.sent == true)
                let t = play(m, from: BuddyModel.now, seconds: wait)
                come(m)
                m.advance(pointer: .zero, now: t + 0.01)
                #expect(m.chatBox(at: t + 0.01)?.sent != true, "\(what)")
                let turn = m.sentCount
                _ = play(m, from: t + 0.02, seconds: 3)
                #expect(m.sentCount == turn, "\(what) after \(wait) s came in again")
            }
        }
    }

    /// Until 19 December they were gone at once, so nobody saw what the AI got.
    @Test func whatWasAskedStaysToBeReadThenGoesIntoTheDots() throws {
        let m = talking()
        m.transcript("find me a video by", final: false)
        var t = play(m, from: BuddyModel.now, seconds: 1)
        #expect(m.sent == nil)
        m.microphoneOpen = false
        m.set(state: .thinking)
        #expect(m.chatBox(at: t) == ChatBoxContent(words: ["find", "me", "a", "video", "by"], sent: true))
        m.transcript("Finally a video by Skeppy.")  // what the AI got
        let sent = try #require(m.sent)
        #expect(sent.words == ["Finally", "a", "video", "by", "Skeppy."] && sent.final && sent.popped == nil)
        t = sent.since
        m.advance(pointer: .zero, now: t + 1.1)
        #expect(m.sent?.popped == nil)
        m.setLabel("Listening")  // done already: they still take their time, and go into the dots
        #expect(m.chatBox(at: t + 1.2)?.words == sent.words)
        m.advance(pointer: .zero, now: t + 1.5)
        #expect(m.sent?.popped == t + 1.5 && m.chatBox(at: t + 1.6)?.words == sent.words)
        m.advance(pointer: .zero, now: t + 1.51 + SentWords.arrive)
        #expect(m.chatBox(at: t + 1.9) == ChatBoxContent(busy: true) && m.sentCount == 1)
        m.advance(pointer: .zero, now: t + 1.6 + SentWords.arrive + SentWords.dots)
        #expect(m.sent == nil && m.chatBox(at: t + 2.4) == nil)
    }

    @Test func anAnswerAQuestionAndAnErrorDoNotWaitForTheWords() {
        func asked() -> BuddyModel {
            let m = talking()
            m.transcript("open Orion", final: false)
            m.microphoneOpen = false
            m.set(state: .thinking)
            return m
        }
        let a = asked(), q = asked(), e = asked()
        #expect(a.chatBox(at: BuddyModel.now)?.sent == true)
        a.say("It is open.")
        #expect(a.chatBox(at: BuddyModel.now)?.reply == "It is open.")
        q.requestConfirm(id: "1", summary: "Press Send", countdown: 30)
        #expect(q.chatBox(at: BuddyModel.now)?.confirm == "Press Send")
        e.showError("Can't find Orion")
        #expect(e.chatBox(at: BuddyModel.now)?.status == "Can't find Orion")
    }

    @Test func wordsThatOnlyComeAfterTheReleaseAreShownToo() {
        let m = talking()
        m.microphoneOpen = false
        m.set(state: .thinking)
        #expect(m.sent == nil)
        m.transcript("Open Orion.")
        #expect(m.sent?.words == ["Open", "Orion."])
        m.clearConversation()  // the next request
        #expect(m.sent == nil)
        m.set(state: .thinking)
        m.transcript("typed, not said")
        #expect(m.sent == nil)
    }

    @Test func nothingIsSentInLiveAfterAStopOrWithoutWords() {
        let live = talking()
        live.transcript("what is this")
        live.set(state: .thinking)
        #expect(live.sent == nil)  // the microphone stays open
        let m = talking()
        m.transcript("open Orion", final: false)
        m.microphoneOpen = false
        m.set(state: .thinking)
        #expect(m.sent != nil)
        m.setLabel("Paused")
        #expect(m.sent == nil)
        let shown = BuddyModel()  // the companion has its own bubble
        shown.microphoneOpen = true
        shown.transcript("open Orion", final: false)
        shown.microphoneOpen = false
        shown.set(state: .thinking)
        #expect(shown.sent == nil)
    }

    @Test func aLongRequestStaysLongerAndOneWithoutAFinalTextGoesToo() {
        #expect(SentWords.reading(1) == 1.2 && SentWords.reading(10) > 2 && SentWords.reading(80) == 3)
        let s = SentWords(words: ["open"], start: 10, final: false)
        #expect(s.stepped(to: 14)?.popped == nil && s.stepped(to: 15.1)?.popped == 15.1)
    }

    /// Bigger and smaller around the middle of the dots, and then out of sight behind them.
    @Test func theWordsShrinkAroundTheMiddleOfTheDots() {
        let inset = CGSize(width: 16, height: 10), size = CGSize(width: 266, height: 62)  // the box and its distance to the corner
        let box = CGRect(x: 0, y: 10, width: 250, height: 52), dots = CGRect(x: 194, y: 10, width: 56, height: 32)
        func at(_ scale: CGFloat) -> CGAffineTransform {
            let t = AroundDots(scale: scale, inset: inset).effectValue(size: size)
            return CGAffineTransform(a: t.m11, b: t.m12, c: t.m21, d: t.m22, tx: t.m31, ty: t.m32)
        }
        let middle = CGPoint(x: dots.midX, y: dots.midY)
        for scale in [1, AroundDots.swollen, 0.5, AroundDots.gone] {
            let m = middle.applying(at(scale))
            #expect(abs(m.x - middle.x) < 0.01 && abs(m.y - middle.y) < 0.01)
        }
        #expect(dots.contains(box.applying(at(AroundDots.gone))) && box.applying(at(1)) == box)
    }

    @Test func aFormsQuestionsComeOneAfterTheOther() {
        let m = BuddyModel()
        var out: [([String: String], Bool)] = []
        m.onAnswers = { out.append(($0, $1)) }
        let car = FormQuestion(question: "Do you have a car?", choices: ["Yes", "No"]), why = FormQuestion(question: "Why us?")
        for visible in [true, false] {  // in the corner also with the companion on
            m.visible = visible
            m.ask([car, why])
            #expect(m.chatBox(at: BuddyModel.now)?.ask == AskContent(question: car, number: 1, of: 2))
            #expect(m.chatBox(at: BuddyModel.now)?.takesClicks == true && m.chatBox(at: BuddyModel.now)?.copyText == nil)
            m.pick("  ")
            #expect(m.asking?.at == 0)
            m.pick("Yes")
            m.askAgain()
            #expect(m.chatBox(at: BuddyModel.now)?.ask?.picked == "Yes")
            m.pick("No")
            m.pick(" Your work ")
            #expect(m.asking == nil && out.last?.0 == ["Do you have a car?": "No", "Why us?": "Your work"] && out.last?.1 == false)
        }
        out = []
        m.ask([car, why])
        m.putOff()
        #expect(out.isEmpty && m.asking == nil)
        m.ask([car, why])
        m.pick("No")
        m.putOff()
        #expect(out.count == 1 && out[0].0 == ["Do you have a car?": "No"] && out[0].1)
        m.ask([car])
        m.stopAsking()
        #expect(m.asking == nil && out.count == 1)
    }

    /// 25 December: "It gave me 1 second to respond and the bubble popped away." The words of a spoken request are cleared
    /// away when nothing has run for a few seconds, and the question went with them.
    @Test func aQuestionStaysUntilItIsAnswered() {
        for visible in [true, false] {
            let m = BuddyModel(), why = FormQuestion(question: "Why us?")
            m.visible = visible
            m.microphoneOpen = true
            m.transcript("Apply with Simplify")
            m.microphoneOpen = false
            m.set(state: .working)
            m.set(state: .done)
            m.ask([why])
            m.setLabel("Listening")
            for _ in 0..<3 {
                m.lastStateChange -= 3600
                m.heardAt -= 3600
                m.advance(pointer: .zero)
            }
            #expect(m.heard.isEmpty && m.chatBox(at: BuddyModel.now + 3600)?.ask?.question == why)
            // The talk key, pressed by mistake or to say the answer: it is out of the way meanwhile, and what was typed stays.
            m.askDraft = "Your wo"
            m.clearConversation()
            m.microphoneOpen = true
            #expect(m.chatBox(at: BuddyModel.now)?.ask == nil)
            m.microphoneOpen = false
            m.set(state: .thinking)
            #expect(m.chatBox(at: BuddyModel.now)?.ask == nil)
            m.showError(BuddyModel.nothingHeard)
            #expect(m.chatBox(at: BuddyModel.now)?.ask?.question == why && m.askDraft == "Your wo")
            m.stopAsking()
            #expect(m.asking == nil && m.askDraft.isEmpty)
        }
    }

    @Test func theQuestionIsInMessagesAndBack() throws {
        let raw = #"{"task_id": 3, "state": "done", "title": "x", "waits": true, "asks": [{"question": "Q?", "choices": ["Yes", "No"], "note": "n"}]}"#
        let t = try JSONDecoder().decode(TaskUpdated.self, from: Data(raw.utf8))
        #expect(t.asks == [FormQuestion(question: "Q?", choices: ["Yes", "No"], note: "n")])
        #expect(try JSONDecoder().decode(TaskUpdated.self, from: Data(#"{"task_id": 3, "state": "done", "title": "x"}"#.utf8)).asks == nil)
        var d = InputTextAppend(text: "x")
        #expect(!String(decoding: try JSONEncoder().encode(d), as: UTF8.self).contains("answers"))
        d.answers = ["Q?": "No"]
        #expect(try JSONDecoder().decode(InputTextAppend.self, from: JSONEncoder().encode(d)).answers == ["Q?": "No"])
    }

    @Test func theDotsAreAsBigAsTheWordsThink() {
        #expect(NSHostingView(rootView: ChatBox(content: ChatBoxContent(busy: true))).fittingSize == AroundDots.dots)
    }

    @Test func inLiveTheWordsMakeWayWhenTheyAreDone() {
        let m = talking()
        m.transcript("what is this", final: false)
        var t = play(m, from: BuddyModel.now, seconds: 1)
        m.transcript("what is this")
        m.set(state: .thinking)  // the microphone stays open
        #expect(m.chatBox(at: t) == ChatBoxContent(busy: true))
        m.set(state: .listening)
        t = BuddyModel.now + BuddyModel.restSeconds + 1
        #expect(m.chatBox(at: t) == ChatBoxContent(status: "Listening"))
    }

    /// Long speech keeps its last lines in view in a box that stops growing.
    @Test func longSpeechStopsGrowingTheBox() {
        func size(_ n: Int) -> CGSize { NSHostingView(rootView: ChatBox(content: ChatBoxContent(words: Array(repeating: "word", count: n)))).fittingSize }
        #expect(size(1).width < 80 && size(1).height < 50)
        #expect(size(3).width > size(1).width && size(20).height > size(3).height)
        #expect(size(200) == size(400) && size(400).width <= 332 && size(400).height < 170)
    }

    /// The tiny picture under the box: black left of `edge` (points from the
    /// right side of the screen's corner patch), `right` beside it.
    static func corner(blackPast edge: Int, right: UInt8 = 255) -> Data {
        var p = Data(repeating: right, count: 105 * 120 * 4)
        for y in 0..<120 { for x in 0..<(105 - edge / 4) { for c in 0..<4 { p[4 * (y * 105 + x) + c] = 0 } } }
        return p
    }

    static func patches(_ p: Data, before: [Bool]? = nil) -> DarkPatches? {
        DarkPatches.brightness(p, width: 105, right: 105).flatMap { DarkPatches($0, dark: DarkPatches.dark($0, before: before)) }
    }

    @Test func theLabelKnowsWhereItIsDarkUnderIt() throws {
        let p = try #require(Self.patches(Self.corner(blackPast: 60)))
        let (w, row) = (Int(DarkPatches.size.width), 20 * Int(DarkPatches.size.width))
        #expect(p.alpha[row + w - 80] == 255 && p.alpha[row + w - 40] == 0)
        #expect(Self.patches(Self.corner(blackPast: 0)) == nil && Self.patches(Self.corner(blackPast: 420)) == nil)
        // Grey takes a side, and keeps it while it is near the middle.
        let grey = try #require(Self.patches(Self.corner(blackPast: 60, right: 140)))
        #expect(grey.alpha[row + w - 40] == 0)
        let light = try #require(DarkPatches.brightness(Self.corner(blackPast: 420), width: 105, right: 105)).map { _ in Float(0.53) }
        #expect(DarkPatches.dark(light, before: nil).allSatisfy { !$0 } && DarkPatches.dark(light, before: light.map { _ in true }).allSatisfy { $0 })
        #expect(DarkPatches.brightness(Data(count: 400), width: 10, right: 10) == nil)
    }

    @Test func aBoxOverBothColoursIsMixed() {
        func split(_ edge: Int, _ right: UInt8 = 255) -> Double {
            let box = CGSize(width: 200, height: 100)
            return UnderBubble.split(Self.corner(blackPast: edge, right: right), width: 105, under: UnderBubble.frame(in: box), box: box, scale: UnderBubble.scale)
        }
        #expect(Under.mixed(0.06, before: false) && !Under.mixed(0.03, before: false) && Under.mixed(0.03, before: true) && !Under.mixed(0.01, before: true))
        #expect(split(0) == 0 && split(420) == 0 && abs(split(100) - 0.5) < 0.03 && split(188) < 0.1)
    }

    @Test func longWordsOverBothGoByTheSystemsLook() {
        let mixed = Under(dark: true, mixed: true), black = Under(dark: true)
        #expect(!Under.lightWords(mixed, short: false, scheme: .light) && Under.lightWords(mixed, short: false, scheme: .dark))
        #expect(Under.lightWords(black, short: false, scheme: .light) && Under.lightWords(mixed, short: true, scheme: .light))
        #expect(Under.lightWords(nil, short: false, scheme: .dark) && !Under.lightWords(nil, short: true, scheme: .light))
    }

    @Test func onlyAboutALineIsAShortLabel() {
        #expect(ChatBoxContent(status: "Listening").short && ChatBoxContent(words: ["open", "Notes"], busy: true).short)
        #expect(ChatBoxContent(reply: "It is 5 pm.").short && !ChatBoxContent(reply: "One\ntwo").short)
        #expect(!ChatBoxContent(reply: String(repeating: "word ", count: 12)).short && !ChatBoxContent(confirm: "Send it").short)
    }

    /// The label as drawn over black and white: light on the one, dark on the
    /// other. Drawn off screen the blur is a plain grey.
    @Test(.enabled(if: !Theme.Accessibility.reduceTransparency && !Theme.Accessibility.increaseContrast))
    func aShortLabelReadsOnBothSidesOfAnEdge() throws {
        let size = NSHostingView(rootView: ChatBox(content: ChatBoxContent(status: "Listening"))).fittingSize
        let edge = Int(size.width / 2)
        let under = Under(dark: false, mixed: true, patches: try #require(Self.patches(Self.corner(blackPast: edge))))
        func shot(_ under: Under?) throws -> (Data, Int, Int, CGImage) {
            let view = ZStack(alignment: .trailing) {
                Color.black
                Color.white.frame(width: CGFloat(edge))
                ChatBox(content: ChatBoxContent(status: "Listening"), under: under)
            }.environment(\.colorScheme, .light)
            // Not ImageRenderer: it draws a sign in place of the blur.
            let host = NSHostingView(rootView: view.frame(width: size.width, height: size.height))
            host.frame = CGRect(origin: .zero, size: size)
            host.layoutSubtreeIfNeeded()
            let rep = try #require(host.bitmapImageRepForCachingDisplay(in: host.bounds))
            host.cacheDisplay(in: host.bounds, to: rep)
            let image = try #require(rep.cgImage)
            let c = try #require(CGContext(data: nil, width: image.width, height: image.height, bitsPerComponent: 8, bytesPerRow: image.width, space: CGColorSpaceCreateDeviceGray(), bitmapInfo: 0))
            c.draw(image, in: CGRect(x: 0, y: 0, width: image.width, height: image.height))
            return (Data(bytes: try #require(c.data), count: image.width * image.height), image.width, image.height, image)
        }
        /// The middle of the box without its edges: brightest on the black side, darkest on the white.
        func reads(_ s: (Data, Int, Int, CGImage)) -> (light: UInt8, dark: UInt8) {
            var light: UInt8 = 0, dark: UInt8 = 255
            for y in s.2 / 4..<(s.2 * 3 / 4) {
                for x in (s.1 / 8)..<(s.1 / 2 - s.1 / 16) { light = max(light, s.0[y * s.1 + x]) }
                for x in (s.1 / 2 + s.1 / 16)..<(s.1 * 7 / 8) { dark = min(dark, s.0[y * s.1 + x]) }
            }
            return (light, dark)
        }
        let split = try shot(under), plain = try shot(Under(dark: false, mixed: true))
        if let to = ProcessInfo.processInfo.environment["TANTIS_SHOTS"] {
            try DrawShots.writePNG(split.3, to: URL(fileURLWithPath: to + "/split.png"))
            try DrawShots.writePNG(plain.3, to: URL(fileURLWithPath: to + "/plain.png"))
        }
        #expect(reads(split).light > 190 && reads(split).dark < 90)
        #expect(reads(plain).light < 190 && reads(plain).dark < 90)  // one colour

        // A long reply keeps one colour, on a bubble with a tint.
        let reply = ChatBoxContent(reply: String(repeating: "word ", count: 30))
        func ground(_ mixed: Bool) throws -> Int {
            let host = NSHostingView(rootView: ChatBox(content: reply, under: Under(dark: false, mixed: mixed, patches: under.patches)).environment(\.colorScheme, .light))
            host.frame = CGRect(origin: .zero, size: host.fittingSize)
            host.layoutSubtreeIfNeeded()
            let rep = try #require(host.bitmapImageRepForCachingDisplay(in: host.bounds))
            host.cacheDisplay(in: host.bounds, to: rep)
            if let to = ProcessInfo.processInfo.environment["TANTIS_SHOTS"], let i = rep.cgImage {
                try DrawShots.writePNG(i, to: URL(fileURLWithPath: to + "/reply-\(mixed).png"))
            }
            let c = try #require(rep.colorAt(x: rep.pixelsWide / 2, y: rep.pixelsHigh * 15 / 16)?.usingColorSpace(.deviceRGB))
            return Int(255 * c.greenComponent * c.alphaComponent)
        }
        #expect(try ground(true) > ground(false) + 15)
    }

    @Test func silenceShowsNothingButOtherErrorsDo() {
        let m = hiddenBuddy()
        m.showError("No speech heard")
        #expect(m.chatBox(at: BuddyModel.now) == nil)
        m.showError("Microphone unavailable")
        #expect(m.chatBox(at: BuddyModel.now) == ChatBoxContent(status: "Microphone unavailable"))
    }

    @Test func aConfirmationIsNeverHidden() {
        let m = hiddenBuddy()
        m.requestConfirm(id: "c1", summary: "Press Send", countdown: 10)
        #expect(m.chatBox(at: BuddyModel.now)?.confirm == "Press Send")
    }

    @Test func stoppedDoesNotStayForever() {
        let m = hiddenBuddy()
        m.set(state: .paused, text: "Stopped")
        #expect(m.chatBox(at: BuddyModel.now) == ChatBoxContent(status: "Stopped"))
        #expect(m.chatBox(at: BuddyModel.now + 4.5) != nil && m.chatBox(at: BuddyModel.now + 5.5) == nil)
    }

    @Test func aReplyStaysASecondLongerThanTheBubble() {
        let m = hiddenBuddy(), buddy = BuddyModel()
        for x in [m, buddy] { x.say("Mail is open.") }
        var t = BuddyModel.now
        while !buddy.bubble!.expired(at: t) { t += 0.01 }
        for x in [m, buddy] { x.advance(pointer: .zero, now: t + 0.9) }
        #expect(buddy.bubble == nil && m.bubble != nil)
        m.advance(pointer: .zero, now: t + 1.1)
        #expect(m.bubble == nil && m.chatBox(at: t + 1.1) == nil)
    }

    @Test func aWrittenAnswerStaysLongEnoughToReadAndUnderThePointer() {
        let m = hiddenBuddy()
        let essay = Array(repeating: "word", count: 100).joined(separator: " ")
        m.answer(essay)
        let t = BuddyModel.now
        #expect(m.chatBox(at: t)?.reply == essay && m.chatBox(at: t)?.written == true && m.chatBox(at: t)?.copyText == essay)
        m.advance(pointer: .zero, now: t + 21)
        #expect(m.bubble != nil)  // 100 words: 4 + 17.5 s
        m.boxRect = CGRect(x: 0, y: 0, width: 100, height: 100)
        m.advance(pointer: CGPoint(x: 50, y: 50), now: t + 60)
        #expect(m.bubble != nil)
        m.advance(pointer: CGPoint(x: 500, y: 500), now: t + 61)
        #expect(m.bubble != nil)  // the pointer has just left
        m.advance(pointer: CGPoint(x: 500, y: 500), now: t + 63)
        #expect(m.bubble == nil)
        m.say("Mail is open.")  // and so does a spoken reply
        m.advance(pointer: CGPoint(x: 50, y: 50), now: t + 100)
        #expect(m.bubble != nil)
        m.advance(pointer: CGPoint(x: 500, y: 500), now: t + 103)
        #expect(m.bubble == nil)
        m.answer("Yes.")
        m.dismissAnswer()  // Esc
        #expect(m.chatBox(at: t) == nil)
    }

    @Test func aLongAnswerFitsTheBoxAndScrolls() async throws {
        for (text, width, height) in [("$85.60", 0.0..<130.0, 0.0..<60.0),
                                      ("## Summary\n- One thing\n- Another **thing**", 100.0..<200.0, 60.0..<160.0),
                                      (Array(repeating: "The sea is wide and deep.", count: 50).joined(separator: " "), 380.0..<420.0, 430.0..<480.0)] {
            let m = hiddenBuddy()
            m.answer(text)
            let w = stage(m)
            m.advance(pointer: .zero, now: BuddyModel.now + 5)  // every word is out
            w.contentView?.layoutSubtreeIfNeeded()
            try? await Task.sleep(for: .seconds(0.3))  // the other tests go on meanwhile
            let box = try #require(m.pillRect)
            #expect(width.contains(box.width) && height.contains(box.height) && box.maxX == 1440 - 16 && box.minY == 40, "\(box)")
        }
    }

    @Test func aReplyComesInWordByWordAndGoesOnWhereItWas() {
        let m = hiddenBuddy()
        m.say("one two three four")
        m.say("one two three four five six")  // Live sends more of the same
        let t = BuddyModel.now
        #expect(m.chatBox(at: t)?.shown == 2 && m.chatBox(at: t + 0.13)?.shown == 3 && m.chatBox(at: t + 1)?.shown == nil)
        let long = BuddyModel.Speech(Array(repeating: "word", count: 400).joined(separator: " "))
        #expect(long.seconds <= 4 && long.shown(after: 2) == 201 && long.shown(after: 4.1) == nil)
        let cut = AnswerCard.first(4, of: AnswerBlock.parse("## Big title\n- **two bold** words\n- last"))
        #expect(cut.count == 2 && cut[1].1 == 2 && AnswerCard.words(AnswerCard.attributed("**two bold** words")).map { String($0.characters) } == ["two", "bold", "words"])
    }

    @Test func aClickCopiesOnlyAFinishedReply() {
        let m = hiddenBuddy()
        var copied: [String] = []
        m.copy = { copied.append($0) }
        m.microphoneOpen = true
        m.set(state: .listening)
        m.copyReply()  // "Listening"
        m.microphoneOpen = false
        m.set(state: .working)
        m.say("Half way.")
        m.copyReply()  // still working: Tantis may click under the box
        #expect(copied.isEmpty)
        m.setLabel("Listening")
        m.copyReply()
        #expect(copied == ["Half way."] && m.chatBox(at: BuddyModel.now)?.copied == true)
        m.say("Mail is open.")
        #expect(m.chatBox(at: BuddyModel.now)?.copied == false)
    }

    @Test func copiedShowsEvenWhenTheReplyWasAboutToGo() {
        let m = hiddenBuddy()
        m.copy = { _ in }
        m.say("Mail is open.")
        let late = BuddyModel.now + 60
        m.copyReply(at: late)
        m.advance(pointer: .zero, now: late + 1)
        #expect(m.chatBox(at: late + 1)?.copied == true)
        m.advance(pointer: .zero, now: late + 2)
        #expect(m.chatBox(at: late + 2) == nil)
    }

    @Test func sitsClearOfTheMenuBarAndTheDock() {
        let screen = CGRect(x: 0, y: 0, width: 1440, height: 900)
        let bottomDock = CGRect(x: 0, y: 80, width: 1440, height: 796), rightDock = CGRect(x: 0, y: 0, width: 1370, height: 876)
        #expect(OverlayController.chatBoxInset(frame: screen, visible: bottomDock) == CGSize(width: 16, height: 40))
        #expect(OverlayController.chatBoxInset(frame: screen, visible: rightDock) == CGSize(width: 86, height: 40))
    }

    /// The real overlay view at 1440 x 900.
    func stage(_ m: BuddyModel) -> NSWindow {
        let size = CGSize(width: 1440, height: 900)
        let w = NSPanel(contentRect: CGRect(origin: .zero, size: size), styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        w.isReleasedWhenClosed = false
        w.contentView = NSHostingView(rootView: OverlayRootView(model: m, origin: .zero, size: size, chatBoxInset: CGSize(width: 16, height: 40)))
        return w
    }

    func settle(_ w: NSWindow, _ m: BuddyModel, pointer: CGPoint = .zero) async {
        for _ in 0..<30 { m.advance(pointer: pointer) }
        w.contentView?.layoutSubtreeIfNeeded()
        try? await Task.sleep(for: .seconds(0.3))  // the other tests go on meanwhile
    }

    /// `pillRect` is where the box takes clicks.
    @Test func staysInTheTopRightCornerWhereverThePointerIs() async throws {
        let m = hiddenBuddy()
        m.requestConfirm(id: "c1", summary: "Press Send", countdown: 60)
        let w = stage(m)
        await settle(w, m, pointer: CGPoint(x: 1200, y: 100))
        let first = try #require(m.pillRect)
        #expect(first.maxX == 1440 - 16 && first.width > 120 && first.width < 260, "\(first)")
        #expect(first.minY == 40 && first.maxY < 200, "\(first)")
        await settle(w, m, pointer: CGPoint(x: 500, y: 500))
        #expect(m.pillRect == first)
    }

    @Test func aRealClickOnTheReplyCopiesIt() async throws {
        let m = hiddenBuddy()
        var copied: [String] = []
        m.copy = { copied.append($0) }
        let w = stage(m)
        // SwiftUI takes clicks only in a window on screen: this one cannot be
        // seen, and the user's own clicks pass through it.
        w.alphaValue = 0.01
        w.ignoresMouseEvents = true
        w.orderFrontRegardless()
        defer { w.orderOut(nil) }
        m.set(state: .working)
        await settle(w, m)
        #expect(m.pillRect == nil)  // clicks pass through the dots
        m.setLabel("Listening")
        m.say("Mail is open.")
        await settle(w, m)
        let box = try #require(m.pillRect)
        for type in [NSEvent.EventType.leftMouseDown, .leftMouseUp] {
            let e = NSEvent.mouseEvent(with: type, location: CGPoint(x: box.midX, y: 900 - box.midY), modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                       windowNumber: w.windowNumber, context: nil, eventNumber: 0, clickCount: 1, pressure: type == .leftMouseDown ? 1 : 0)
            w.sendEvent(try #require(e))
            try? await Task.sleep(for: .seconds(0.1))  // the other tests go on meanwhile
        }
        #expect(copied == ["Mail is open."])
    }

    /// What opens under a box begins right under the pointer, where the companion's label is.
    @Test func theLabelCatchesTheUsersClicksAndNotOurs() {
        let label = CGRect(x: 500, y: 400, width: 160, height: 26), line = CGPoint(x: 560, y: 412)
        #expect(OverlayController.catches(label, pointer: line))
        OwnWindows.willPoint(at: line)
        #expect(OverlayController.catches(label, pointer: CGPoint(x: 510, y: 405)))  // not there yet
        #expect(!OverlayController.catches(label, pointer: line))
        #expect(!OverlayController.catches(label, pointer: line))  // for as long as it stays there
        #expect(OverlayController.catches(label, pointer: CGPoint(x: 570, y: 412)))  // the user moved it
        #expect(OverlayController.catches(label, pointer: line))
        #expect(!OverlayController.catches(label, pointer: .zero) && !OverlayController.catches(nil, pointer: line))
    }

    @Test func realClicksAnswerAFormsQuestions() async throws {
        for visible in [false, true] {
            let m = hiddenBuddy()
            m.visible = visible
            var out: [[String: String]] = []
            m.onAnswers = { a, _ in out.append(a) }
            let w = stage(m)
            w.alphaValue = 0.01
            w.ignoresMouseEvents = true
            w.orderFrontRegardless()
            defer { w.orderOut(nil) }
            m.set(state: .idle)
            m.ask([FormQuestion(question: "Do you have a car?", choices: ["Yes", "No"]), FormQuestion(question: "Which one?", choices: ["A small car that is mine", "A car of someone else"])])
            for (x, y) in [(CGFloat(36), CGFloat(76)), (CGFloat(100), CGFloat(80))] {  // "Yes", and the first of two rows
                await settle(w, m)
                var box = try #require(m.pillRect)
                for _ in 0..<20 {  // it grows in, slower beside the other tests
                    await settle(w, m)
                    let now = try #require(m.pillRect)
                    if now == box, now.maxX == 1440 - 16, now.width > FormAsk.width { break }
                    box = now
                }
                for type in [NSEvent.EventType.leftMouseDown, .leftMouseUp] {
                    let e = NSEvent.mouseEvent(with: type, location: CGPoint(x: box.minX + x, y: 900 - box.minY - y), modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                               windowNumber: w.windowNumber, context: nil, eventNumber: 0, clickCount: 1, pressure: type == .leftMouseDown ? 1 : 0)
                    w.sendEvent(try #require(e))
                    try? await Task.sleep(for: .seconds(0.1))
                }
            }
            #expect(out == [["Do you have a car?": "Yes", "Which one?": "A small car that is mine"]], "companion \(visible)")
        }
        try await anAnswerIsTypedAndTheArrowSendsIt()
    }

    /// 25 December: a question without choices. "Make it a free response answer, and an arrow in the top right."
    /// Part of the test above: two windows that both want the keyboard are in each other's way.
    func anAnswerIsTypedAndTheArrowSendsIt() async throws {
        let m = hiddenBuddy()
        var out: [[String: String]] = []
        m.onAnswers = { a, _ in out.append(a) }
        let w = stage(m)
        w.alphaValue = 0.01
        w.ignoresMouseEvents = true
        w.orderFrontRegardless()
        defer { w.orderOut(nil) }
        m.set(state: .idle)
        m.ask([FormQuestion(question: "Why us?")])
        await settle(w, m)
        var box = try #require(m.pillRect)
        for _ in 0..<20 {
            await settle(w, m)
            let now = try #require(m.pillRect)
            if now == box, now.maxX == 1440 - 16, now.width > FormAsk.width { break }
            box = now
        }
        #expect(box.height > 130, "room for more than one line: \(box)")
        func click(_ x: CGFloat, _ y: CGFloat) async throws {
            for type in [NSEvent.EventType.leftMouseDown, .leftMouseUp] {
                let e = NSEvent.mouseEvent(with: type, location: CGPoint(x: x, y: 900 - y), modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                           windowNumber: w.windowNumber, context: nil, eventNumber: 0, clickCount: 1, pressure: type == .leftMouseDown ? 1 : 0)
                w.sendEvent(try #require(e))
                try? await Task.sleep(for: .seconds(0.1))
            }
        }
        // From the box's lower edge: 9 of its own, then the three lines of the answer (about 70), the arrow at their top right.
        let arrow = CGPoint(x: box.maxX - 13 - 6 - AnswerBox.arrow / 2, y: box.maxY - 9 - 70 + 6 + AnswerBox.arrow / 2)
        try await click(arrow.x, arrow.y)
        #expect(out.isEmpty, "nothing is typed yet")
        try await click(box.minX + 60, box.maxY - 40)
        let editor = try #require(w.firstResponder as? NSTextView, "the box takes the keyboard")
        editor.insertText("New York, four days", replacementRange: editor.selectedRange())
        await settle(w, m)
        #expect(m.askDraft == "New York, four days" && out.isEmpty)
        m.microphoneOpen = true  // it goes, and comes back with what was typed
        await settle(w, m)
        m.microphoneOpen = false
        for _ in 0..<5 { await settle(w, m) }
        try await click(arrow.x, arrow.y)
        #expect(out == [["Why us?": "New York, four days"]])
    }
}
