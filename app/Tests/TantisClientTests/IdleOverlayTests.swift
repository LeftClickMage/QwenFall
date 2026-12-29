import Combine
import CoreGraphics
import Testing
@testable import TantisClient

/// With nothing to show, nothing is drawn anew (28 December 2026: 60 times a second, 1.8% of a core day and night).
@MainActor @Suite struct IdleOverlayTests {
    /// How often the views are told of a step over `seconds` of 60 steps a second, from `start` on.
    private func told(_ m: BuddyModel, from start: Double, seconds: Double, pointer: CGPoint = CGPoint(x: 500, y: 300)) -> Int {
        var n = 0
        let c = m.objectWillChange.sink { n += 1 }
        for i in 0..<Int(seconds * 60) { m.advance(pointer: pointer, now: start + Double(i) / 60) }
        c.cancel()
        return n
    }

    @Test func aHiddenCompanionAtRestSaysNothingAndWakesWithTheFirstThingToShow() {
        let m = BuddyModel()
        m.visible = false
        let t = BuddyModel.now + 10
        _ = told(m, from: t, seconds: 3)
        #expect(told(m, from: t + 3, seconds: 2) == 0)
        // The pointer moves: the companion follows it, unseen.
        #expect(told(m, from: t + 5, seconds: 1, pointer: CGPoint(x: 100, y: 100)) == 0)
        #expect(m.pose.tip.x < 300)
        m.say("Mail is open.")
        #expect(told(m, from: BuddyModel.now, seconds: 1) == 60)  // every step: the words come in one by one
    }

    @Test func aShownCompanionAtRestIsDrawnAsOftenAsItsBreathingShows() {
        let m = BuddyModel()
        let t = BuddyModel.now + 10
        _ = told(m, from: t, seconds: 4)
        let n = told(m, from: t + 4, seconds: Theme.Buddy.breathPeriod)
        #expect(Theme.Motion.reduce ? n == 0 : n > 20 && n < 90, "\(n) of \(Int(Theme.Buddy.breathPeriod * 60)) steps")
        m.set(state: .thinking)  // its shimmer has a clock of its own
        #expect(told(m, from: t + 10, seconds: 1) == 60)
    }

    @Test func theClockSlowsDownAtRestAndEveryChangeWakesIt() throws {
        let m = BuddyModel()
        m.visible = false
        let o = OverlayController(model: m)
        o.startClock()
        defer { o.hide() }
        func ahead() throws -> Double { try #require(o.nextStep).timeIntervalSinceNow }
        for _ in 0..<3 { o.tick() }
        #expect(try ahead() > 0.05)
        m.microphoneOpen = true
        #expect(try ahead() <= 0.001)  // "Listening" is not a tenth of a second late
        o.tick()
        #expect(try ahead() < 0.05)
    }

    @Test func aRippleAndADrawingAreShownToTheirEndWithMarks() {
        let m = BuddyModel()
        m.visible = false
        let o = OverlayController(model: m)  // never shown: no windows
        let t = BuddyModel.now + 10
        func stepped(_ from: Double) -> Int { (0..<60).filter { !o.rest(now: from + Double($0) / 60) }.count }
        #expect(o.marks && stepped(t) == 10)
        m.clickRipple(at: .zero)
        #expect(stepped(t + 1) == 60)
        #expect(told(m, from: BuddyModel.now, seconds: 0.5) == 30)
        #expect(told(m, from: BuddyModel.now + 5, seconds: 1) <= 1)  // gone, and then quiet
    }
}
