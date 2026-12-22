import Foundation
import Testing
@testable import QwenFallClient
import QwenFallCore

/// No screen capture or system permission prompt. Only exercise the failure callback.
@MainActor
@Suite struct CaptureStartTests {
    @Test func reportsOneActionableErrorPerFailureAndAllowsRetry() {
        var config = SessionConfig()
        config.captureMode = .app
        config.targetApp = "PrivateTestTarget"
        let session = ClientSession(config: config)
        let source = ScreenCapturer(options: session.configCapture(), clock: session.clock) { _ in }
        session.capturer = source
        session.capturing = true
        var errors: [ErrorEvent] = []
        var logs: [String] = []
        session.events.error = { errors.append($0) }
        session.events.log = { logs.append($0) }
        let refused = NSError(domain: "QwenFall", code: 2, userInfo: [NSLocalizedDescriptionKey: "PrivateTestTarget"])
        session.captureStartFailed(source, error: refused, permitted: false)
        session.captureStartFailed(source, error: refused, permitted: false)
        #expect(!session.capturing)
        #expect(errors == [ErrorEvent(code: "capture_start", message: "Check Screen Recording permission")])
        session.captureStartFailed(source, error: refused, permitted: true)
        #expect(errors.last?.message == "Show the shared app's window")
        #expect(!logs.joined().contains("PrivateTestTarget"))
        #expect(session.configCapture().mode == .app)
        #expect(session.configCapture().targetApp == config.targetApp)
    }

    @Test func distinguishesMissingSelectionFromOtherCaptureFailures() {
        var config = SessionConfig()
        config.captureMode = .app
        let session = ClientSession(config: config)
        let source = ScreenCapturer(options: session.configCapture(), clock: session.clock) { _ in }
        session.capturer = source
        var errors: [String] = []
        session.events.error = { errors.append($0.message) }
        session.captureStartFailed(source, error: NSError(domain: "QwenFall", code: 2), permitted: true)
        session.captureStartFailed(source, error: NSError(domain: "Different", code: 2), permitted: true)
        #expect(errors == ["Choose an app to share", "Screen capture failed. Try reconnecting."])
        #expect(session.configCapture().mode == .app && session.configCapture().targetApp == nil)
    }

    @Test func ignoresLateFailureAfterReplacementOrClose() {
        let session = ClientSession(config: SessionConfig())
        let old = ScreenCapturer(options: CaptureOptions(), clock: session.clock) { _ in }
        let current = ScreenCapturer(options: CaptureOptions(), clock: session.clock) { _ in }
        session.capturer = current
        session.capturing = true
        var errors: [ErrorEvent] = []
        session.events.error = { errors.append($0) }
        let failure = NSError(domain: "Test", code: 1)
        session.captureStartFailed(old, error: failure, permitted: false)
        #expect(session.capturing && errors.isEmpty)
        session.close()
        session.captureStartFailed(current, error: failure, permitted: true)
        #expect(session.capturing && errors.isEmpty)
    }

    @Test func aCaptureThatReplacesAnotherCountsOn() {
        var seqs: [UInt32] = []
        let c = ScreenCapturer(options: CaptureOptions(), clock: SessionClock(), after: 41) { seqs.append($0.seq) }
        for _ in 0..<2 { c.send(Data([1]), width: 4, height: 4, changed: nil, area: Displays.geometry(for: 1), windows: nil) }
        #expect(seqs == [42, 43])
    }

    @Test func aTaskIsOpenUntilItEnds() {
        let s = ClientSession(config: SessionConfig())
        s.track(TaskUpdated(taskID: "a", state: "queued", title: "A"))
        s.track(TaskUpdated(taskID: "a", state: "active", title: "A"))
        #expect(s.openTasks == ["a"])
        s.track(TaskUpdated(taskID: "a", state: "done", title: "A"))
        #expect(s.openTasks.isEmpty)
    }

    @Test func theCompanionStaysOnTheMainScreen() {
        let size = CGSize(width: 1000, height: 800)
        #expect(OverlayRootView.companion(CGPoint(x: 990, y: 5), on: size) == CGPoint(x: 990, y: 5))
        #expect(OverlayRootView.companion(CGPoint(x: 1900, y: 400), on: size) == CGPoint(x: 840, y: 400))
        #expect(OverlayRootView.companion(CGPoint(x: -500, y: -900), on: size) == CGPoint(x: 160, y: 90))
    }

    /// Nothing here looks at the screen: the start of a capture is counted instead.
    private func onDemand(_ change: (inout SessionConfig) -> Void = { _ in }) -> ClientSession {
        var config = SessionConfig()
        config.captureOnDemand = true
        change(&config)
        let session = ClientSession(config: config)
        session.beginCapture = { _ in }
        session.mayCapture = { true }
        session.prepareCapture = { _ in }
        return session
    }

    @Test func looksFromThePressOfTheTalkKeysAndNotBefore() {
        let session = onDemand()
        session.paceCapture(connected: true)
        #expect(session.capturer == nil && !session.capturing)
        session.look()
        session.paceCapture(connected: true)
        let first = session.capturer
        #expect(first != nil && session.capturing)
        session.paceCapture(connected: true)
        #expect(session.capturer === first)
        session.wish = ScreenWish()  // a while later
        session.paceCapture(connected: true)
        #expect(session.capturer == nil && !session.capturing && first?.stopped == true)
        session.look()
        session.paceCapture(connected: true)
        #expect(session.capturer != nil && session.capturer !== first)
    }

    @Test func aTaskFromElsewhereLooksToo() {
        let session = onDemand()
        session.track(TaskUpdated(taskID: "1", state: "active", title: "from MCP"))
        session.paceCapture(connected: true)
        #expect(session.capturer != nil)
        session.track(TaskUpdated(taskID: "1", state: "done", title: "from MCP"))
        session.wish = ScreenWish()
        session.paceCapture(connected: true)
        #expect(session.capturer == nil)
    }

    @Test func privateModeAndOtherClientsStayAsTheyWere() {
        #expect(!SessionConfig().looksOnDemand)
        #expect(!onDemand { $0.captureMode = .app; $0.targetApp = "Notes" }.config.looksOnDemand)
        #expect(!onDemand { $0.captureEnabled = false }.config.looksOnDemand)
    }

    @Test func theNextCaptureIsReadyAndUsed() async {
        let session = onDemand()
        session.paceCapture(connected: true)
        let ready = session.standby
        #expect(ready != nil && session.capturer == nil && !session.capturing)
        session.paceCapture(connected: true)
        #expect(session.standby === ready)  // made once
        session.look()
        session.paceCapture(connected: true)
        #expect(session.capturer === ready && session.standby == nil)
    }

    @Test func aReadyCaptureThatFailsIsReplacedByANewOne() async throws {
        let session = onDemand()
        session.paceCapture(connected: true)
        let ready = session.standby
        session.beginCapture = { c in if c === ready { throw NSError(domain: "test", code: 1) } }
        session.look()
        session.paceCapture(connected: true)
        let until = Date().addingTimeInterval(3)
        while session.capturer === ready, Date() < until { try await Task.sleep(nanoseconds: 5_000_000) }
        #expect(session.capturer != nil && session.capturer !== ready && session.capturing && ready?.stopped == true)
    }

    @Test func noPermissionNothingMadeReady() {
        let session = onDemand()
        session.mayCapture = { false }
        session.paceCapture(connected: true)
        #expect(session.standby == nil)
    }
}
