import Foundation
import Testing
@testable import TantisClient
import TantisCore

/// When an input counts as posted. Nothing reaches the screen.
@Suite struct PostedAtTests {
    final class SlowPoster: EventPoster {
        var clock: () -> Double = { 0 }
        var times: [(OSEvent.Kind, Double)] = []
        func post(_ e: OSEvent, to target: PostTarget) throws {
            times.append((e.kind, clock()))
            if e.kind == .sleep { usleep(useconds_t(e.ms) * 1000) }
        }
    }

    @Test func aClickIsPostedWhenTheButtonGoesDown() throws {
        let poster = SlowPoster()
        let e = Executor(mode: .drive, poster: poster)
        let session = e.clock
        poster.clock = { session.now() }
        let mapping = Mapping(shotW: 1280, shotH: 831, display: DisplayGeometry(id: 1, x: 0, y: 0, widthPt: 1280, heightPt: 831, scale: 1))
        let before = session.now()
        let command = try #require(CommandParser.parse("click 100 100", width: 1280, height: 831)?.command)
        let out = e.execute(command, mapping: mapping)
        let at = try #require(out.postedAt)
        let down = try #require(poster.times.first { $0.0 == .mouseDown }?.1)
        #expect(out.ok && at <= down && down - at < 0.005)
        #expect(at - before >= Double(EventPlanner.clickArriveMs) / 1000 - 0.002)  // after the pointer had arrived
    }
}
