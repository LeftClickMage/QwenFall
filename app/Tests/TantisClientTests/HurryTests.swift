import CoreMedia
import Testing
@testable import TantisClient
import TantisCore

/// The rate of the pictures right after an input. No screen capture.
@Suite struct HurryTests {
    @Test func lastsUntilTheFirstChangeOrItsTime() {
        var h = Hurry()
        var said: [Bool] = []
        said.append(h.end(at: 1, changed: true))  // nothing was hurried
        said.append(h.begin(at: 1))
        said.append(h.begin(at: 1.2))  // up already: only longer
        said.append(h.end(at: 1.7, changed: false))
        said.append(h.end(at: 1.8, changed: false))
        said.append(h.begin(at: 2))
        said.append(h.end(at: 2.05, changed: true))
        #expect(said == [false, true, false, false, true, true, true])
        #expect(!h.on)
    }

    @Test func raisesTheFrameRateAndGivesItBack() {
        let c = ScreenCapturer(options: CaptureOptions(), clock: SessionClock()) { _ in }
        func every() -> CMTime { c.configuration(for: c.fullDisplay).minimumFrameInterval }
        #expect(every() == CMTime(value: 1, timescale: 4))
        _ = c.hurried.begin(at: 1)
        #expect(every() == CMTime(value: 1, timescale: 20))
        _ = c.hurried.end(at: 1.1, changed: true)
        #expect(every() == CMTime(value: 1, timescale: 4))
    }
}
