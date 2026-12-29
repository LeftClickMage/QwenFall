import Foundation
import ScreenCaptureKit
import Testing
@testable import TantisClient
import TantisCore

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
        let refused = NSError(domain: "Tantis", code: 2, userInfo: [NSLocalizedDescriptionKey: "PrivateTestTarget"])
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
        session.captureStartFailed(source, error: NSError(domain: "Tantis", code: 2), permitted: true)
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

    /// macOS restarted its capture service in between: the start gives no error, and no picture comes.
    @Test func aCaptureWithoutPicturesIsReplacedUntilOneComes() {
        let session = onDemand()
        session.paceCapture(connected: true)
        let ready = session.standby
        session.look()
        session.paceCapture(connected: true)
        var seen = [session.capturer]
        #expect(seen[0] === ready)
        session.superviseCapture()
        #expect(session.capturer === ready)  // it gets its time
        for wait in [1.1, 2.1, 4.1, 8.1, 10.1, 10.1] {  // never gives up, but slows down
            session.superviseCapture(now: session.clock.now() + wait - 0.6)
            #expect(session.capturer === seen.last!)
            session.superviseCapture(now: session.clock.now() + wait)
            #expect(seen.last!?.stopped == true && session.capturer !== seen.last! && session.capturing)
            seen.append(session.capturer)
        }
    }

    @Test func aCaptureThatFallsSilentInTheMiddleOfATaskIsReplaced() {
        let session = onDemand()
        session.look()
        session.paceCapture(connected: true)
        let c = session.capturer
        c?.arrived(at: session.clock.now())
        session.superviseCapture(now: session.clock.now() + 2)
        #expect(session.capturer === c)
        session.superviseCapture(now: session.clock.now() + 3.1)
        #expect(session.capturer !== c && c?.stopped == true && session.capturing)
    }

    @Test func aCaptureThatMacOSEndsIsReplacedButNotWhenTheUserEndsIt() async throws {
        let session = onDemand()
        session.look()
        session.paceCapture(connected: true)
        let c = session.capturer
        c?.ended(NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userStopped.rawValue))
        try await Task.sleep(nanoseconds: 50_000_000)
        session.superviseCapture(now: session.clock.now() + 60)
        #expect(session.capturer === c)
        let other = onDemand()
        other.look()
        other.paceCapture(connected: true)
        other.startCapture()
        let d = other.capturer
        d?.ended(NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.failedApplicationConnectionInterrupted.rawValue))
        let until = Date().addingTimeInterval(3)
        while other.capturer === d, Date() < until { try await Task.sleep(nanoseconds: 5_000_000) }
        #expect(other.capturer !== d && d?.stopped == true && other.capturing)
    }

    @Test func aStartThatFailsIsTriedAgainBeforeAnythingIsSaid() async throws {
        let session = onDemand()
        var tries = 0, errors: [String] = []
        session.events.error = { errors.append($0.message) }
        session.beginCapture = { _ in tries += 1; throw NSError(domain: "test", code: 1) }
        session.look()
        session.paceCapture(connected: true)
        let until = Date().addingTimeInterval(15)  // nothing waits here but the main thread, which the other tests keep busy (3 to 5 s)
        while errors.isEmpty, Date() < until { try await Task.sleep(nanoseconds: 5_000_000) }
        #expect(tries == 4 && errors == ["Screen capture failed. Try reconnecting."])
        session.beginCapture = { _ in }
        session.superviseCapture(now: session.clock.now() + 11)  // and after that it still goes on
        #expect(session.capturing)
    }

    @Test func aReadyCaptureIsMadeAgainWhenTheServiceRestarted() {
        let session = onDemand()
        session.paceCapture(connected: true)
        let ready = session.standby
        ready?.service = ProcessIdentity.of(getpid())
        session.paceCapture(connected: true)
        #expect(session.standby === ready)
        ready?.service?.startSec -= 1  // the same number, another process
        session.paceCapture(connected: true)
        #expect(session.standby != nil && session.standby !== ready && ready?.stopped == true)
    }

    @Test func aProcessIsFoundByItsName() {
        let me = ProcessIdentity.of(getpid())
        var name = [CChar](repeating: 0, count: 64)
        proc_name(getpid(), &name, 64)
        #expect(me != nil && ProcessIdentity.named(String(cString: name)) != nil)
        #expect(ProcessIdentity.named("no such process here") == nil)
    }

    @Test func noPermissionNothingMadeReady() {
        let session = onDemand()
        session.mayCapture = { false }
        session.paceCapture(connected: true)
        #expect(session.standby == nil)
    }
}
