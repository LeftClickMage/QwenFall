import AppKit
import SwiftUI
import Testing
@testable import TantisClient
@testable import TantisCore

/// One way in and one way out for the liquid, over everything a lookup or an Autopilot task puts in the box, drawn off
/// screen. 28 December 2026: the violet poured in, the words went into the dots, and it poured in a second time.
@MainActor @Suite(.serialized) struct LiquidFlowTests {
    final class Stage {
        let m = BuddyModel()
        let size = CGSize(width: 600, height: 240)
        let window: NSWindow
        var host: NSHostingView<OverlayRootView>!
        /// How wet the box was, frame by frame.
        var wet: [Double] = []
        var unseen = 0

        @MainActor init() {
            m.visible = false
            window = NSWindow(contentRect: CGRect(x: -5000, y: -5000, width: size.width, height: size.height), styleMask: .borderless, backing: .buffered, defer: false)
            window.isReleasedWhenClosed = false
            host = NSHostingView(rootView: OverlayRootView(model: m, origin: .zero, size: size, chatBoxInset: CGSize(width: 16, height: 16), marks: false))
            window.contentView = host
            window.orderFrontRegardless()
        }

        /// The part of what is drawn thickly that is violet or navy. nil when next to nothing is drawn: between the words,
        /// smaller than the dots by then, and the dots, a frame can fall in which there is no box to be dry.
        @MainActor func liquid() -> Double? {
            guard let rep = host.bitmapImageRepForCachingDisplay(in: host.bounds) else { return nil }
            host.cacheDisplay(in: host.bounds, to: rep)
            if let dir = ProcessInfo.processInfo.environment["LIQUID_PNG"], wet.count % 15 == 0 {
                try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: "\(dir)/\(String(format: "%04d", wet.count)).png"))
            }
            var drawn = 0, wet = 0
            for y in stride(from: 0, to: rep.pixelsHigh, by: 4) {
                for x in stride(from: 0, to: rep.pixelsWide, by: 4) {
                    guard let c = rep.colorAt(x: x, y: y), c.alphaComponent > 0.5 else { continue }
                    drawn += 1
                    if c.blueComponent > c.redComponent + 0.03, c.blueComponent > c.greenComponent + 0.08 { wet += 1 }
                }
            }
            if drawn < 40 { unseen += 1 }
            return drawn < 40 ? nil : Double(wet) / Double(drawn)
        }

        @MainActor func play(_ seconds: Double) async {
            let end = BuddyModel.now + seconds
            while BuddyModel.now < end {
                m.advance(pointer: .zero)
                try? await Task.sleep(for: .milliseconds(12))
                if m.chatBox(at: BuddyModel.now) != nil, let now = liquid() { wet.append(now) }
            }
        }

        /// How often it went from dry to wet, and back, as the pixels have it.
        var seen: (entries: Int, exits: Int) {
            var on = false, entries = 0, exits = 0
            for w in wet {
                if !on, w > 0.6 { (on, entries) = (true, entries + 1) }
                if on, w < 0.2 { (on, exits) = (false, exits + 1) }
            }
            return (entries, exits)
        }

        /// The request as it is spoken, up to the words that stay to be read.
        @MainActor func ask(_ words: String) async {
            m.clearConversation()
            m.microphoneOpen = true
            m.set(state: .listening)
            m.transcript(words, final: false)
            await play(0.5)
            m.microphoneOpen = false
            m.set(state: .thinking)
            m.transcript(words)
            await play(0.2)
        }

        @MainActor func lookUp(_ each: Double) async {
            for words in ["Searching", "Reading the pages", "Writing the answer"] {
                m.setLabel("Working", detail: words)
                await play(each)
            }
        }

        @MainActor func answer() async {
            m.setLabel("Working")
            m.endLookup()
            m.answer("The cheapest one is a small box camera.\n- It costs about 2,000 dollars\n- The lens is extra", sources: [.init(name: "example.com", url: "https://example.com")])
            m.set(state: .done)
            await play(1.3)
        }
    }

    @Test func aLookupEntersOnceAndLeavesOnce() async {
        let s = Stage()
        defer { s.window.close() }
        await s.ask("Can you look up the cheapest approved camera?")
        s.m.setLabel("Working", detail: "Looking it up")
        s.m.beginLookup()
        await s.play(3)  // the words are read, and go into the dots
        #expect(s.m.sent == nil || s.m.sent?.inside == true)
        #expect(s.m.sentCount == 1)
        s.m.beginLookup()  // said again: nothing comes in again
        await s.lookUp(0.8)
        await s.play(2.4)  // longer than words are told: they stay while it reads
        #expect(s.m.chatBox(at: BuddyModel.now)?.activity == "Writing the answer")
        await s.answer()
        #expect(s.m.pours == 1 && s.m.drains == 1)
        #expect(s.unseen < 12, "a box that is gone for longer would be seen to blink: \(s.unseen)")
        if !Theme.Motion.reduce { #expect(s.seen == (1, 1), "\(s.wet.map { Int($0 * 9) })") }
    }

    @Test func lookupWhileTheWordsAreAlreadyGoingIn() async {
        let s = Stage()
        defer { s.window.close() }
        await s.ask("Look it up")
        s.m.setLabel("Working", detail: "Looking it up")
        for _ in 0..<400 where s.m.sent?.popped == nil { await s.play(0.02) }
        s.m.beginLookup()
        await s.play(1.5)
        await s.answer()
        #expect(s.m.pours == 1 && s.m.drains == 1)
        if !Theme.Motion.reduce { #expect(s.seen == (1, 1), "\(s.wet.map { Int($0 * 9) })") }
    }

    @Test func aSecondLookupEntersAgain() async {
        let s = Stage()
        defer { s.window.close() }
        for n in 1...2 {
            await s.ask("Look up the weather")
            s.m.setLabel("Working", detail: "Looking it up")
            s.m.beginLookup()
            await s.play(2.6)
            await s.answer()
            #expect(s.m.pours == n && s.m.drains == n)
        }
        if !Theme.Motion.reduce { #expect(s.seen == (2, 2), "\(s.wet.map { Int($0 * 9) })") }
    }

    /// The question first, then the lookup, then the mouse: one liquid turns into the other without running out.
    @Test func askedFirstThenTheLookupThenAutopilot() async {
        let s = Stage()
        defer { s.window.close() }
        await s.ask("Find the next eclipse and put it in my calendar")
        s.m.requestConfirm(id: "a", summary: "Look up the next eclipse online", countdown: 60, lookup: true)
        await s.play(0.5)
        #expect(s.m.pours == 0)
        s.m.answerConfirm(true)
        s.m.setLabel("Working", detail: "Looking it up")
        s.m.beginLookup()
        await s.play(2.6)
        s.m.autopilot = true
        s.m.endLookup()
        s.m.setLabel("Working", detail: "Opening Calendar")
        await s.play(1.5)
        #expect(s.m.pours == 1 && s.m.drains == 0)
        s.m.set(state: .done)
        s.m.finish("Added it")
        s.m.autopilot = false
        await s.play(3)
        #expect(s.m.drains == 1)
        if !Theme.Motion.reduce { #expect(s.seen == (1, 1), "\(s.wet.map { Int($0 * 9) })") }
    }

    @Test func autopilotEntersOnceToo() async {
        let s = Stage()
        defer { s.window.close() }
        await s.ask("Turn off Bluetooth")
        s.m.autopilot = true
        s.m.setLabel("Working", detail: "Opening Settings")
        await s.play(3.2)
        #expect(s.m.sentCount == 1)
        s.m.endAutopilot()
        await s.play(1.4)
        #expect(s.m.pours == 1 && s.m.drains == 1)
        if !Theme.Motion.reduce { #expect(s.seen == (1, 1), "\(s.wet.map { Int($0 * 9) })") }
    }

    @Test func aListSentAsAPlainLineIsShownAsWrittenAndTheHistoryKeepsTheSites() {
        let o = OverlayController()
        o.model.visible = false
        let c = ClientSession(config: SessionConfig(), overlay: o)
        c.say(SayEvent(text: "Two ways:\n- one\n- two"))
        #expect(o.model.bubble?.written == true)
        c.say(SayEvent(text: "Link copied"))
        #expect(o.model.bubble?.written == false)
        let s = SayEvent(text: "It is in View.", written: true, sources: [.init(name: "a.com", url: "https://a.com"), .init(name: "b.com", url: "https://b.com")])
        #expect(ClientSession.kept(s) == "It is in View.\n\nFrom a.com and b.com.")
    }

    @Test func stoppedAndFailedLeaveOnce() async {
        for end in ["stop", "error"] {
            let s = Stage()
            defer { s.window.close() }
            await s.ask("Look up the weather")
            s.m.beginLookup()
            await s.play(2.6)
            if end == "stop" { s.m.dropLookup(); s.m.setLabel("Paused") } else { s.m.endLookup(); s.m.showError("No network") }
            await s.play(1.4)
            #expect(s.m.pours == 1 && s.m.drains == 1, "\(end)")
        }
    }
}
