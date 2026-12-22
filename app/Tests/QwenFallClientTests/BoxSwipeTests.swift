import AppKit
import SwiftUI
import Testing
@testable import QwenFallClient

@MainActor
@Suite(.serialized) struct BoxSwipeTests {
    /// A finished answer in the corner, 400 points wide.
    func answered(_ text: String = "The volume is 8 pi.") -> BuddyModel {
        let m = BuddyModel()
        m.visible = false
        m.answer(text)
        m.boxRect = CGRect(x: 1000, y: 40, width: 400, height: 200)
        return m
    }

    /// Two fingers go `dx`, `dy` in all, in ten steps.
    func swipe(_ m: BuddyModel, _ dx: CGFloat, _ dy: CGFloat = 0, seconds: Double = 0.1, rest: Double = 0.01) -> [Bool] {
        var t = BuddyModel.now
        _ = m.scrolled(BoxScroll(.began, time: t))
        let took = (0..<10).map { _ in
            t += seconds / 10
            return m.scrolled(BoxScroll(.moved, dx: dx / 10, dy: dy / 10, time: t))
        }
        _ = m.scrolled(BoxScroll(.ended, time: t + rest))
        return took
    }

    func run(_ m: BuddyModel, seconds: Double = 1) {
        let t = BuddyModel.now
        for i in 1...Int(seconds * 60) { m.advance(pointer: .zero, now: t + Double(i) / 60) }
    }

    @Test func twoFingersToTheRightTakeTheAnswerAway() {
        let m = answered()
        #expect(swipe(m, 200).last == true)
        #expect(m.swipe?.leaving == true && m.bubble != nil)  // still on its way
        #expect(m.scrolled(BoxScroll(.momentum, dx: 20, time: BuddyModel.now)))  // not for the window under it
        run(m)
        #expect(m.bubble == nil && m.swipe == nil)
    }

    @Test func aFlickIsEnoughAndASlowNudgeGoesBack() {
        let flick = answered()
        _ = swipe(flick, 60, seconds: 0.05)
        #expect(flick.swipe?.leaving == true)
        let nudge = answered()
        _ = swipe(nudge, 60, seconds: 0.6, rest: 0.3)
        #expect(nudge.swipe?.leaving == false)
        run(nudge)
        #expect(nudge.bubble != nil && nudge.swipe == nil)
    }

    @Test func scrollingALongAnswerOrToTheLeftMovesNothing() {
        for (dx, dy) in [(20.0, -200.0), (60, 80), (-200, 0)] {
            let m = answered()
            #expect(!swipe(m, dx, dy).contains(true) && m.swipe == nil)
        }
    }

    @Test func aQuestionAndABusyBoxStay() {
        let asks = answered()
        asks.requestConfirm(id: "c1", summary: "Press Send", countdown: 60)
        #expect(!swipe(asks, 200).contains(true) && asks.confirm != nil)
        let busy = answered()
        busy.set(state: .working)
        #expect(!swipe(busy, 200).contains(true) && busy.swipe == nil)
    }

    @Test func aNoticeGoesWithItsStatus() {
        let m = answered()
        func notice() {
            m.set(state: .error, text: "Connection lost")
            m.say("The connection to the brain was lost.")
        }
        notice()
        _ = swipe(m, 200)
        run(m, seconds: 0.5)
        #expect(m.chatBox(at: BuddyModel.now) == nil)
        m.set(state: .error, text: "Microphone unavailable")  // the next one shows
        #expect(m.chatBox(at: BuddyModel.now)?.status == "Microphone unavailable")
    }

    /// Drawn off screen, frame by frame: the box came back for a tenth of a
    /// second in its old place, and faded there.
    @Test(arguments: [false, true]) func onceItIsOffTheScreenNothingOfItComesBack(notice: Bool) async throws {
        guard !Theme.Motion.reduce else { return }
        let m = BuddyModel(), size = CGSize(width: 600, height: 120)
        m.visible = false
        let w = NSWindow(contentRect: CGRect(x: -5000, y: -5000, width: size.width, height: size.height), styleMask: .borderless, backing: .buffered, defer: false)
        w.isReleasedWhenClosed = false
        let host = NSHostingView(rootView: OverlayRootView(model: m, origin: .zero, size: size, chatBoxInset: CGSize(width: 16, height: 16), marks: false))
        w.contentView = host
        w.orderFrontRegardless()
        defer { w.close() }
        /// How many of some points have anything drawn on them. Quick, as other
        /// tests that watch the clock share the main thread.
        func drawn() throws -> Int {
            let rep = try #require(host.bitmapImageRepForCachingDisplay(in: host.bounds))
            host.cacheDisplay(in: host.bounds, to: rep)
            let bytes = UnsafeBufferPointer(start: try #require(rep.bitmapData), count: rep.bytesPerRow * rep.pixelsHigh)
            let pixel = rep.bitsPerPixel / 8
            var n = 0
            for y in stride(from: 0, to: rep.pixelsHigh, by: 6) {
                for x in stride(from: 0, to: rep.pixelsWide, by: 12) {
                    let at = y * rep.bytesPerRow + x * pixel
                    if bytes[at..<at + pixel].contains(where: { $0 > 8 }) { n += 1 }  // empty is all zeros
                }
            }
            return n
        }
        func frames(_ n: Int) async {
            for _ in 0..<n {
                m.advance(pointer: .zero)
                try? await Task.sleep(for: .milliseconds(10))
            }
        }
        if notice { m.set(state: .error, text: "Connection lost") }
        m.say("It is raining in Paris today and tomorrow.")
        await frames(80)
        #expect(try drawn() > 50)
        _ = swipe(m, 200)
        for _ in 0..<300 where m.swipe != nil { await frames(1) }
        #expect(m.swipe == nil && m.bubble == nil)
        for i in 0..<12 {
            #expect(try drawn() == 0, "frame \(i)")
            await frames(1)
        }
        m.say("Mail is open.")  // the next one comes in at its place
        await frames(60)
        #expect(try drawn() > 20)
        #expect(m.edge.x == 0)
        #expect(abs((m.boxRect?.maxX ?? 0) - (size.width - 16)) < 1, "\(String(describing: m.boxRect))")  // the last of its spring
    }

    /// Drawn off screen while two fingers push it: where it met the edge the
    /// bubble shrank to half its height and grew again, the words did not.
    @Test func theBubbleKeepsItsHeightWhereItMeetsTheEdge() async throws {
        guard !Theme.Motion.reduce else { return }
        let m = BuddyModel(), size = CGSize(width: 600, height: 120)
        m.visible = false
        let w = NSWindow(contentRect: CGRect(x: -5000, y: -5000, width: size.width, height: size.height), styleMask: .borderless, backing: .buffered, defer: false)
        w.isReleasedWhenClosed = false
        let host = NSHostingView(rootView: OverlayRootView(model: m, origin: .zero, size: size, chatBoxInset: CGSize(width: 16, height: 16), marks: false))
        w.contentView = host
        w.orderFrontRegardless()
        defer { w.close() }
        /// From the first to the last drawn point, 60 points in from the left end of the box.
        func tall() throws -> CGFloat {
            let box = try #require(m.boxRect)
            let rep = try #require(host.bitmapImageRepForCachingDisplay(in: host.bounds))
            host.cacheDisplay(in: host.bounds, to: rep)
            let bytes = UnsafeBufferPointer(start: try #require(rep.bitmapData), count: rep.bytesPerRow * rep.pixelsHigh)
            let pixel = rep.bitsPerPixel / 8, scale = CGFloat(rep.pixelsHigh) / size.height
            let x = Int((box.minX + m.edge.x + 60) * scale)
            let rows = (0..<rep.pixelsHigh).filter { y in
                let at = y * rep.bytesPerRow + x * pixel
                return bytes[at..<at + pixel].contains { $0 > 60 }  // not its shadow
            }
            return CGFloat((rows.last ?? 0) - (rows.first ?? 0)) / scale
        }
        func frames(_ n: Int) async {
            for _ in 0..<n {
                m.advance(pointer: .zero)
                try? await Task.sleep(for: .milliseconds(8))
            }
        }
        m.say("It is raining in Paris today and tomorrow.")
        await frames(120)
        let rest = try tall()
        #expect(rest > 30)
        _ = m.scrolled(BoxScroll(.began, time: BuddyModel.now))
        for i in 0..<30 {
            _ = m.scrolled(BoxScroll(.moved, dx: 5, time: BuddyModel.now))
            await frames(1)
            let now = try tall()
            #expect(abs(now - rest) < 3, "step \(i) at \(m.edge.x): \(now), not \(rest)")
        }
    }

    /// It goes on from where the fingers left it, however late the next step comes.
    @Test func lettingGoIsNoJump() {
        let m = answered()
        let t0 = BuddyModel.now - 0.2
        m.advance(pointer: .zero, now: t0)
        _ = m.scrolled(BoxScroll(.began, time: t0))
        for i in 1...10 { _ = m.scrolled(BoxScroll(.moved, dx: 20, time: t0 + Double(i) / 100)) }  // 2000 points a second
        let lifted = t0 + 0.101
        _ = m.scrolled(BoxScroll(.ended, time: lifted))
        #expect(m.edge.x == 200)
        _ = m.stepSwipe(frame: lifted - 0.004)  // a frame from before they lifted
        #expect(m.edge.x == 200)
        var before = m.edge.x
        for i in 0..<8 {
            let t = lifted + 0.003 + Double(i) / 120
            #expect(m.stepSwipe(frame: t))
            m.advance(pointer: .zero, now: t + 0.001)  // the 60 Hz clock keeps out of it
            let speed = (m.edge.x - before) / (i == 0 ? 0.003 : 1.0 / 120)
            #expect((1990...2400).contains(speed), "frame \(i): \(speed)")
            before = m.edge.x
        }
        m.advance(pointer: .zero, now: lifted + 0.2)  // no more frames: the clock takes over
        #expect(m.edge.x > before)
    }

    @Test func aReplySwipedAwayStaysAwayWhileItGoesOn() {
        let m = answered()
        m.say("It is raining")
        _ = swipe(m, 200)
        run(m, seconds: 0.5)
        #expect(m.bubble == nil)
        m.say("It is raining in Paris.")
        #expect(m.bubble == nil)
        m.say("Mail is open.")
        #expect(m.bubble?.text == "Mail is open.")
    }

    /// The height of the water `x` points from the edge of the screen, and of the plain box there.
    func height(_ size: CGSize, offset: CGFloat, at x: CGFloat) -> (water: CGFloat, box: CGFloat) {
        let box = CGRect(origin: CGPoint(x: 200, y: 200), size: size), water = EdgeWater(offset: offset).path(in: box)
        let plain = ChatBox.shape.path(in: box)
        let ys = stride(from: box.minY - 40, to: box.maxY + 40, by: 0.5), at = CGFloat(box.maxX + 16 - offset - x)
        return (CGFloat(ys.filter { water.contains(CGPoint(x: at, y: $0)) }.count) / 2, CGFloat(ys.filter { plain.contains(CGPoint(x: at, y: $0)) }.count) / 2)
    }

    @Test func nothingChangesBeforeItMeetsTheEdge() {
        let box = CGRect(x: 0, y: 0, width: 400, height: 200), plain = EdgeWater().path(in: box)
        for offset in [CGFloat(1), 8, 15.9, 16] { #expect(EdgeWater(offset: offset).path(in: box) == plain) }
        #expect(EdgeWater().path(in: CGRect(x: 0, y: 0, width: 100, height: 40)) == ChatBox.shape.path(in: CGRect(x: 0, y: 0, width: 100, height: 40)))
    }

    @Test func atTheEdgeItGivesOnlyALittleAndOnlyThere() {
        guard !Theme.Motion.reduce else { return }
        for size in [CGSize(width: 150, height: 36), CGSize(width: 400, height: 200), CGSize(width: 406, height: 458)] {
            let past = EdgeWater.past(size.height)
            var before: CGFloat = 0
            for pushed in stride(from: CGFloat(1), to: size.width - 40, by: 1) {
                let offset = 16 + pushed
                let atEdge = height(size, offset: offset, at: 0.5)
                // Past the box's own round end, it climbs gently into the corners and a little past them: never more.
                let more = atEdge.water - atEdge.box
                #expect(more >= -1.5 && more - before < 2.5 && atEdge.water <= size.height + 2 * past + 1, "\(size) \(pushed): \(before) \(more)")
                before = more
                // Away from the edge it is the box as it was.
                if pushed + 70 < size.width { #expect(abs(height(size, offset: offset, at: 40).water - size.height) < 1.5, "\(size) \(pushed)") }
                let r = EdgeWater(offset: offset, room: EdgeWater.room).path(in: CGRect(origin: .zero, size: size).insetBy(dx: -EdgeWater.room, dy: -EdgeWater.room)).boundingRect
                #expect(r.minY >= -EdgeWater.room && r.maxY <= size.height + EdgeWater.room)
            }
            #expect(height(size, offset: size.width - 40, at: 0.5).water > size.height + past)  // it did climb past the corners
        }
    }

    @Test func itGoesBackWithoutASwing() {
        var swipe = BoxSwipe(offset: 60), before: CGFloat = 60, steps = 0
        swipe.release(width: 1000)
        while swipe.step(1.0 / 60), steps < 120 {
            #expect(swipe.offset <= before)
            before = swipe.offset
            steps += 1
        }
        #expect(steps < 45 && swipe.offset == 0)
        #expect(EdgeWater().path(in: CGRect(x: 0, y: 0, width: 100, height: 40)) == ChatBox.shape.path(in: CGRect(x: 0, y: 0, width: 100, height: 40)))
    }

    @Test func itGoesOnAsFastAsTheFingersLetItGo() {
        func seconds(_ velocity: CGFloat) -> (Double, CGFloat) {
            var swipe = BoxSwipe(offset: 120, velocity: velocity), t = 0.0, slowest = CGFloat.infinity
            swipe.release(width: 400)
            while swipe.offset < 416 { _ = swipe.step(1.0 / 120); t += 1.0 / 120; slowest = min(slowest, swipe.velocity) }
            return (t, slowest)
        }
        let flick = seconds(4000), push = seconds(500)
        #expect(flick.1 >= 4000 && flick.0 < 0.08)  // never slower than the fingers
        #expect(push.1 >= 640 && (0.2..<0.45).contains(push.0), "\(push)")
    }
}
