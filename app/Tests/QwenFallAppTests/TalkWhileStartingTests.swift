import Foundation
import Testing
@testable import QwenFallApp
@testable import QwenFallClient
import QwenFallCore

/// The talk keys right after the app opened, while the brain is still starting (26 December).
@MainActor @Suite(.serialized) struct TalkWhileStartingTests {
    final class Input: MicInput {
        var isRunning: Bool { true }
        func close() {}
    }

    /// The app while it connects. `tries` counts how often it began to.
    func starting(_ tries: @escaping () -> Void = {}) -> AppState {
        let s = testState()
        s.ensureBrain = { _, _ in tries() }  // it never answers
        s.mic = MicStreamer(open: { _, _, _ in Input() })
        s.mic.askingPermission = { false }
        s.connect()
        s.overlay.model.visible = false
        return s
    }

    func arrive(_ s: AppState) -> ClientSession {
        let session = ClientSession(config: SessionConfig(), overlay: s.overlay)
        s.session = session
        s.wire(session)
        return session
    }

    func created(_ session: ClientSession) {
        session.handle(Envelope(type: EventType.sessionCreated, ts: 0, data: ["session": "s_1", "protocol": 1]))
    }

    func until(_ what: String, _ done: () -> Bool) async {
        for _ in 0..<1000 {
            if done() { return }
            try? await Task.sleep(for: .milliseconds(5))
        }
        Issue.record("never: \(what)")
    }

    @Test func whatIsSaidBeforeTheBrainIsThereIsSentWhenItIs() async {
        var tries = 0
        let s = starting { tries += 1 }
        #expect(s.status == .connecting)
        s.startListening()
        #expect(tries == 1)  // the press does not begin the start all over again
        await until("listening") { s.overlay.model.state == .listening }
        #expect(s.overlay.model.chatBox(at: BuddyModel.now)?.status == BuddyModel.startingUp)
        for _ in 0..<3 { s.mic.onChunk?(Data(count: 1920)) }
        let session = arrive(s)
        s.mic.onChunk?(Data(count: 1920))  // the socket opens: still too early
        #expect(session.connection.sentFrames == 0)
        created(session)
        #expect(s.status == .connected && session.connection.sentFrames == 4)
        #expect(s.overlay.model.chatBox(at: BuddyModel.now)?.status == "Listening")
        s.mic.onChunk?(Data(count: 1920))
        #expect(session.connection.sentFrames == 5)
        s.stopListening()
        #expect(session.connection.sentFrames == 5 && s.overlay.model.state == .thinking)
    }

    @Test func letGoBeforeTheBrainIsThereItIsStillHeard() async {
        let s = starting()
        s.startListening()
        await until("listening") { s.overlay.model.state == .listening }
        for _ in 0..<3 { s.mic.onChunk?(Data(count: 1920)) }
        s.stopListening()
        #expect(s.overlay.model.state == .thinking)
        let session = arrive(s)
        var ends: [Int] = []
        session.connection.sentTap = { if $0.type == EventType.inputAudioEnd { ends.append(session.connection.sentFrames) } }
        created(session)
        #expect(ends == [3])  // once, behind all of the sound
    }

    @Test func whenTheBrainDoesNotStartItSaysSo() async {
        let s = starting()
        s.startListening()
        await until("listening") { s.overlay.model.state == .listening }
        s.mic.onChunk?(Data(count: 1920))
        s.stopListening()
        s.failPending("no brain")
        #expect(s.overlay.model.state == .error && s.overlay.model.labelText == "QwenFall was not ready. Try again.")
        #expect(!s.held.isHolding)
    }

    @Test func onlyTheLastRecordingIsKeptAndNotWithoutEnd() {
        let held = HeldAudio()
        held.begin(holding: true)
        for i in 0..<200 { #expect(held.keep(Data(repeating: UInt8(i), count: 48_000))) }
        var bytes = 0
        held.send { bytes += $0.count }
        #expect(bytes == HeldAudio.limit + 48_000)
        #expect(!held.keep(Data(count: 2)))  // sent at once from here on
        held.begin(holding: true)
        _ = held.keep(Data([1, 1]))
        held.begin(holding: true)
        var all = Data()
        held.send { all += $0 }
        #expect(all.isEmpty)
    }

    @Test func theLineFitsTheBox() { #expect(BuddyModel.startingUp.count <= 40) }
}
