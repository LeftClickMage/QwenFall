import Foundation
import Testing
@testable import QwenFallClient
@testable import QwenFallCore
@testable import QwenFallApp

/// After a lost connection the companion recovers by itself: it says so in a
/// few words (40 characters at most), the card has the whole reason, it
/// retries on its own and says when it is back or when it gave up. No socket
/// opens here: sessions are never started and the brain never runs.
@MainActor
struct CompanionRecoveryTests {
    /// An app whose brain "fails to start" on every retry, with retries run
    /// at once instead of after their delay.
    func app() -> (AppState, () -> Int, () -> [Double]) {
        let state = testState()
        state.autoStartBrain = true
        state.brainURL = "ws://127.0.0.1:8765/v1/session"
        var starts = 0
        var delays: [Double] = []
        state.ensureBrain = { _, done in
            starts += 1
            done(.failed("The brain could not start."))
        }
        state.scheduleReconnect = { delay, work in
            delays.append(delay)
            work.perform()
        }
        state.scheduleQuietRetry = { _, _ in }
        return (state, { starts }, { delays })
    }

    /// A session that is wired like a real one but never started.
    func session(_ state: AppState) -> ClientSession {
        let s = ClientSession(config: SessionConfig())
        state.session = s
        state.wire(s)
        return s
    }

    @Test func aLostConnectionRetriesByItselfThenSaysItGaveUp() {
        let (state, starts, delays) = app()
        let s = session(state)
        state.status = .connected
        state.overlay.model.set(state: .working, text: "Working")

        s.events.disconnected("The network connection was lost.")

        // Every try ran on its own, backing off, and then it stopped.
        #expect(starts() == 5)
        #expect(delays() == [0.5, 1, 2, 4, 8])
        #expect(state.reconnectAttempt == 0)
        // The companion says it plainly and within its limit; the card has the reason.
        #expect(state.overlay.model.state == .error)
        #expect(state.overlay.model.labelText == "Can't reach the brain")
        #expect(state.answerIsProblem)
        #expect(state.answer?.contains("after 5 tries") == true)
        #expect(state.answer?.contains("The brain could not start.") == true)
    }

    @Test func aLostScreenOpensANewSessionOnce() {
        let (state, starts, _) = app()
        let s = session(state)
        state.status = .connected
        s.events.screenLost()
        #expect(starts() == 1 && state.session !== s)
        s.events.screenLost()  // late, from the session that is gone
        #expect(starts() == 1)
    }

    @Test func aBrainThatIsNotThereYetIsTriedAgainQuietly() {
        let (state, starts, loud) = app()
        var quiet: [Double] = []
        var next: DispatchWorkItem?
        state.scheduleQuietRetry = { delay, work in quiet.append(delay); next = work }
        state.connect()  // opening the app: the brain does not start
        for _ in 0..<4 { next?.perform() }
        #expect(starts() == 5 && quiet == [1, 2, 5, 10, 10])
        #expect(loud().isEmpty && state.answer == nil)  // no message each time

        // The brain answers, but the first connection drops before it opens.
        let s = session(state)
        state.status = .connecting
        s.events.disconnected("The network connection was lost.")
        #expect(quiet.count == 6)
        session(state).events.connected(SessionCreated(session: "s1"))
        next?.perform()  // connected meanwhile: a late try changes nothing
        #expect(starts() == 5 && state.status == .connected)
    }

    @Test func afterGivingUpItKeepsTryingQuietly() {
        let (state, _, _) = app()
        var quiet = 0
        state.scheduleQuietRetry = { _, _ in quiet += 1 }
        let s = session(state)
        state.status = .connected
        s.events.disconnected("The network connection was lost.")
        #expect(quiet == 1 && state.answer?.contains("keeps trying") == true)
    }

    @Test func comingBackSaysSo() {
        let (state, _, _) = app()
        state.ensureBrain = { _, _ in }  // the retry is still connecting
        let s = session(state)
        state.status = .connected
        s.events.disconnected("The network connection was lost.")
        #expect(state.reconnectAttempt == 1)
        #expect(state.overlay.model.labelText == "Lost the brain. Reconnecting")
        #expect(state.answer?.contains("The network connection was lost.") == true)

        let back = session(state)  // the retry's session opens
        back.events.connected(SessionCreated(session: "s2"))
        #expect(state.status == .connected && state.reconnectAttempt == 0)
        #expect(state.overlay.model.state == .done && state.overlay.model.labelText == "Ready to help")
        #expect(state.overlay.model.bubble?.text == "QwenFall is ready to help!")  // nothing was running
    }

    @Test func aRestartForANewSettingOnlySaysItIsReady() {
        let (state, _, _) = app()
        state.ensureBrain = { _, _ in }
        let s = session(state)
        state.status = .connected
        state.restartingBrain = true  // brainSettingsChanged, with our own brain running
        s.events.disconnected("The network connection was lost.")
        #expect(state.reconnectAttempt == 0 && state.overlay.model.labelText != "Lost the brain. Reconnecting" && state.answer == nil)
        let back = session(state)
        back.events.connected(SessionCreated(session: "s2"))
        #expect(state.overlay.model.labelText == "Ready to help" && state.status == .connected && !state.restartingBrain)
        #expect(state.overlay.model.bubble?.text == "QwenFall is ready to help!")
    }

    @Test func aSessionRefusedBeforeItOpenedDoesNotLoop() {
        let (state, starts, _) = app()
        state.scheduleQuietRetry = { _, _ in Issue.record("tried again") }
        let s = session(state)
        state.status = .connecting  // never connected
        s.events.disconnected("Drive requires Input Monitoring")
        #expect(starts() == 0 && state.reconnectAttempt == 0)
        #expect(state.status == .unreachable("Drive requires Input Monitoring"))
    }

    @Test func aSessionClosedOnPurposeDoesNotRecover() {
        let (state, starts, _) = app()
        let old = session(state)
        state.status = .connected
        _ = session(state)  // replaced (a reconnect for a mode change)
        old.events.disconnected("closed (1000)")
        #expect(starts() == 0 && state.reconnectAttempt == 0 && state.status == .connected)
    }

    @Test func aLongErrorFitsTheCompanionAndTheCardHasItAll() throws {
        let (state, _, _) = app()
        let s = session(state)
        state.showAnswer("The invoice total is 120 EUR.")
        #expect(!state.answerIsProblem)
        let message = "Task failed: ProviderError: HTTP 429 from api.example.com: rate limit reached for requests per minute"
        s.handle(try Envelope(type: EventType.error, ts: 0, data: JSONValue.from(ErrorEvent(code: "task", message: message))))
        #expect(state.answer == message && state.answerIsProblem)
        // A short error is all on the companion: the answer stays.
        state.showAnswer("The invoice total is 120 EUR.")
        s.handle(try Envelope(type: EventType.error, ts: 0, data: JSONValue.from(ErrorEvent(code: "audio_empty", message: "No audio: hold the talk keys"))))
        #expect(state.answer == "The invoice total is 120 EUR." && !state.answerIsProblem)
    }
}
