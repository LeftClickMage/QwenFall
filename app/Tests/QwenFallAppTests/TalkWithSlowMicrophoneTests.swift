import AVFoundation
import Foundation
import Testing
@testable import QwenFallApp
@testable import QwenFallClient
import QwenFallCore

/// Push to talk with a microphone that takes its time, or never opens.
@MainActor @Suite(.serialized) struct TalkWithSlowMicrophoneTests {
    final class Input: MicInput {
        var isRunning: Bool { true }
        func close() {}
    }

    /// `gate`: the microphone opens when it is signalled; nil: at once.
    func connected(gate: DispatchSemaphore?, wait: Double = 30) -> AppState {
        let s = testState()
        s.session = ClientSession(config: SessionConfig())
        s.status = .connected
        s.mic = MicStreamer(open: { _, _, _ in gate?.wait(); return Input() })
        s.mic.openWait = wait
        s.mic.askingPermission = { false }
        return s
    }

    func until(_ what: String, _ done: () -> Bool) async {
        for _ in 0..<1000 {
            if done() { return }
            try? await Task.sleep(for: .milliseconds(5))
        }
        Issue.record("never: \(what)")
    }

    @Test func listeningShowsOnceItHearsAndTheReleaseSendsTheEnd() async {
        let gate = DispatchSemaphore(value: 0), s = connected(gate: gate)
        s.startListening()
        #expect(s.listening && s.overlay.model.state != .listening)
        gate.signal()
        await until("listening") { s.overlay.model.state == .listening }
        let sent = s.session!.connection.sentEvents
        s.stopListening()
        #expect(!s.listening && s.session!.connection.sentEvents == sent + 1 && s.overlay.model.state == .thinking)
    }

    /// 26 December: the brain's resting "Listening" showed for two seconds in which nothing was heard.
    @Test func itNeverSaysListeningBeforeItHears() async {
        for resting in [BuddyState.listening, .idle] {
            let gate = DispatchSemaphore(value: 0), s = connected(gate: gate)
            let m = s.overlay.model
            m.visible = false
            m.set(state: resting)
            s.startListening()
            let t = BuddyModel.now
            #expect(m.chatBox(at: t) == nil)  // most openings are over before anybody could read it
            #expect(m.chatBox(at: t + 0.5)?.status == BuddyModel.openingMicrophone)
            gate.signal()
            await until("listening") { m.chatBox(at: BuddyModel.now)?.status == "Listening" }
            #expect(m.chatBox(at: BuddyModel.now + 5)?.status == "Listening")
            s.stopListening()
            #expect(m.microphoneOpeningSince == nil)
        }
    }

    @Test func aTapBeforeItIsOpenSendsNothing() {
        let gate = DispatchSemaphore(value: 0), s = connected(gate: gate)
        defer { gate.signal() }
        s.startListening()
        let sent = s.session!.connection.sentEvents
        s.stopListening()
        #expect(!s.listening && s.session!.connection.sentEvents == sent && s.overlay.model.state == .idle)
    }

    func label(_ s: AppState, _ l: String) {
        s.session!.handle(Envelope(type: EventType.labelUpdated, ts: 0, data: ["label": .string(l)]))
    }

    /// testState has no overlay in its session, so the session gets the app's.
    @Test func pressingTheTalkKeysAgainStopsTheTaskAndListens() async {
        let s = connected(gate: nil)
        s.session = ClientSession(config: SessionConfig(), overlay: s.overlay)
        label(s, "Working")
        s.startListening()
        #expect(s.listening && s.session!.connection.sentEvents == 1)
        await until("listening") { s.overlay.model.state == .listening }
        label(s, "Paused")
        #expect(s.overlay.model.state == .listening)
        s.stopListening()
        #expect(s.overlay.model.state == .thinking && s.session!.connection.sentEvents == 2)
        s.startListening()  // again, before the words were read
        #expect(s.listening && s.session!.connection.sentEvents == 3)
    }

    @Test func aShortPressStopsTheTaskAndSaysSo() {
        let gate = DispatchSemaphore(value: 0), s = connected(gate: gate)
        defer { gate.signal() }
        s.session = ClientSession(config: SessionConfig(), overlay: s.overlay)
        label(s, "Working")
        s.startListening()
        s.stopListening()
        #expect(s.overlay.model.state == .paused && s.overlay.model.labelText == "Stopped")
    }

    @Test func inLiveThePressStopsTheTaskAndLiveStaysOn() {
        let s = connected(gate: nil)
        s.session = ClientSession(config: SessionConfig(), overlay: s.overlay)
        s.live = true
        label(s, "Working")
        s.startListening()
        #expect(s.live && !s.listening && s.session!.connection.sentEvents == 1)
    }

    @Test func oneThatNeverOpensIsSaidAndTalkingCanBeTriedAgain() async {
        let gate = DispatchSemaphore(value: 0), s = connected(gate: gate, wait: 0.02)
        defer { gate.signal() }
        s.startListening()
        await until("given up") { !s.listening }
        #expect(s.overlay.model.state == .error && s.overlay.model.labelText == "Microphone not answering. Try again.")
        s.stopListening()  // the key comes up later: nothing more happens
        #expect(s.overlay.model.state == .error)
    }

    @Test func liveTurnsOffWhenTheMicrophoneNeverOpens() async {
        let gate = DispatchSemaphore(value: 0), s = connected(gate: gate, wait: 0.02)
        defer { gate.signal() }
        s.consent = Disclosure.Consent(accepted: Set(s.recipients(includeLive: true)))
        s.setLive(true)
        #expect(s.live)
        await until("off") { !s.live }
        #expect(s.overlay.model.state == .error && !s.mic.running)
    }

    @Test func everyMessageFitsTheBox() {
        for e in [MicStreamer.MicError.noInput, .noAnswer, .stuck] { #expect(AppState.microphoneProblem(e).count <= 40) }
    }
}
