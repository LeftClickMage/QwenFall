import AVFoundation
import Foundation
import Testing
@testable import QwenFallClient

/// A microphone that opens when the test says so. No audio device or prompt.
final class FakeMic: MicInput, @unchecked Sendable {
    let lock = NSLock()
    private var _running = true, _closed = false
    let buffer: (AVAudioPCMBuffer) -> Void
    let changed: () -> Void
    init(_ buffer: @escaping (AVAudioPCMBuffer) -> Void, _ changed: @escaping () -> Void) { self.buffer = buffer; self.changed = changed }
    var isRunning: Bool { lock.withLock { _running } }
    var closed: Bool { lock.withLock { _closed } }
    func halt() { lock.withLock { _running = false } }
    func close() { lock.withLock { _running = false; _closed = true } }

    /// `ms` of sound.
    func speak(_ ms: Int) { buffer(Self.sound(ms)) }
    static func sound(_ ms: Int) -> AVAudioPCMBuffer {
        let f = PCMConverter.outputFormat
        let b = AVAudioPCMBuffer(pcmFormat: f, frameCapacity: AVAudioFrameCount(24 * ms))!
        b.frameLength = b.frameCapacity
        for i in 0..<Int(b.frameLength) { b.int16ChannelData![0][i] = Int16(8000 * sin(Double(i) / 5)) }
        return b
    }
}

final class FakeMics: @unchecked Sendable {
    let lock = NSLock()
    private var _made: [FakeMic] = [], _asked = 0, _slow: Bool
    private let gate = DispatchSemaphore(value: 0)
    init(slow: Bool = false) { _slow = slow }
    var made: [FakeMic] { lock.withLock { _made } }
    var asked: Int { lock.withLock { _asked } }
    var slow: Bool { get { lock.withLock { _slow } } set { lock.withLock { _slow = newValue } } }
    /// Lets `n` openings that hang come back.
    func answer(_ n: Int = 1) { for _ in 0..<n { gate.signal() } }
    func open(_ device: UInt32?, _ buffer: @escaping (AVAudioPCMBuffer) -> Void, _ changed: @escaping () -> Void) throws -> MicInput {
        lock.withLock { _asked += 1 }
        if slow { gate.wait() }
        let m = FakeMic(buffer, changed)
        lock.withLock { _made.append(m) }
        return m
    }
}

/// Opening the microphone never holds up the main thread (19 December: Core
/// Audio did not come back, and the app was frozen for 14 minutes).
@MainActor @Suite struct SlowMicrophoneTests {
    final class Heard: @unchecked Sendable {
        let lock = NSLock()
        private var _bytes = 0
        var bytes: Int { lock.withLock { _bytes } }
        func add(_ n: Int) { lock.withLock { _bytes += n } }
    }

    func mic(_ mics: FakeMics, wait: Double = 30) -> (MicStreamer, Heard) {
        let m = MicStreamer(open: mics.open), heard = Heard()
        m.openWait = wait
        m.askingPermission = { false }
        m.onChunk = { heard.add($0.count) }
        m.onFailure = { Issue.record("\($0)") }
        return (m, heard)
    }

    func until(_ what: String, _ done: () -> Bool) async {
        for _ in 0..<1000 {
            if done() { return }
            try? await Task.sleep(for: .milliseconds(5))
        }
        Issue.record("never: \(what)")
    }

    @Test func startReturnsWhileTheMicrophoneIsStillOpening() async {
        let mics = FakeMics(slow: true), (m, heard) = mic(mics)
        var ready = 0
        m.onReady = { ready += 1 }
        m.start()
        await until("asked") { mics.asked == 1 }
        #expect(m.running && !m.opened && ready == 0)
        mics.answer()
        await until("ready") { ready == 1 }
        #expect(m.opened)
        mics.made[0].speak(50)
        #expect(heard.bytes == 40 * 48)
        m.stop()
        #expect(heard.bytes == 50 * 48)  // the rest goes out at once
        mics.made[0].speak(100)
        #expect(heard.bytes == 50 * 48)  // and nothing after it
        await until("closed") { mics.made[0].closed }
    }

    @Test func lettingGoBeforeItIsOpenClosesItLater() async {
        let mics = FakeMics(slow: true), (m, heard) = mic(mics)
        m.onReady = { Issue.record("ready after the release") }
        m.start()
        await until("asked") { mics.asked == 1 }
        m.stop()
        #expect(!m.running && !m.opened)
        mics.answer()
        await until("closed") { mics.made.first?.closed == true }
        mics.made[0].speak(100)
        #expect(heard.bytes == 0)
    }

    @Test func pressingAgainQuicklyGetsTheNewOne() async {
        let mics = FakeMics(slow: true), (m, heard) = mic(mics)
        m.patience = 30  // "quickly", also on a slow Mac: after a second the new press gets a queue of its own, and either may open first
        var ready = 0
        m.onReady = { ready += 1 }
        m.start()
        await until("asked") { mics.asked == 1 }
        m.stop()
        m.start()
        mics.answer(2)
        await until("ready") { ready == 1 }
        #expect(mics.made.count == 2 && mics.made[0].closed && !mics.made[1].closed)
        mics.made[0].speak(100)
        #expect(heard.bytes == 0)
        mics.made[1].speak(40)
        #expect(heard.bytes == 40 * 48)
        m.stop()
    }

    @Test func oneThatNeverAnswersIsGivenUpAndTheNextPressWorks() async {
        let mics = FakeMics(slow: true), (m, heard) = mic(mics, wait: 0.05)
        var failures: [MicStreamer.MicError?] = [], ready = 0
        m.onFailure = { failures.append($0 as? MicStreamer.MicError) }
        m.onReady = { ready += 1 }
        m.start()
        await until("given up") { failures.count == 1 }
        #expect(failures == [.noAnswer] && !m.running)
        mics.slow = false
        m.openWait = 30
        m.start()  // the first one still hangs
        await until("ready") { ready == 1 }
        mics.answer()
        await until("the late one is closed") { mics.made.count == 2 && mics.made[1].closed }
        mics.made[0].speak(40)
        #expect(m.running && !mics.made[0].closed && heard.bytes == 40 * 48)
        m.stop()
    }

    /// 19 December, 12:25: one press hung and was let go after a moment. Nobody
    /// gave up on it, and every later press waited behind it.
    @Test func onePressThatHangsAndIsLetGoDoesNotBlockTheNext() async {
        let mics = FakeMics(slow: true), (m, heard) = mic(mics)
        var ready = 0
        m.onReady = { ready += 1 }
        m.patience = 0.02
        m.start()
        await until("asked") { mics.asked == 1 }
        m.stop()
        try? await Task.sleep(for: .milliseconds(40))
        mics.slow = false
        m.start()
        await until("ready") { ready == 1 }
        mics.made.first?.speak(40)
        #expect(m.opened && heard.bytes == 40 * 48)
        mics.answer()
        await until("the late one is closed") { mics.made.count == 2 && mics.made[1].closed }
        #expect(m.running && !mics.made[0].closed)
        m.stop()
    }

    @Test func pressesThatHangAndAreLetGoCountAsStuck() async {
        let mics = FakeMics(slow: true), (m, _) = mic(mics)
        var failures: [MicStreamer.MicError?] = []
        m.onFailure = { failures.append($0 as? MicStreamer.MicError) }
        m.patience = 0.02
        for n in 1...3 {
            m.start()
            await until("asked \(n)") { mics.asked == n }
            m.stop()
            try? await Task.sleep(for: .milliseconds(40))
        }
        m.start()
        #expect(failures == [.stuck] && !m.running)
        mics.answer(3)
    }

    @Test func thePermissionQuestionIsNotTakenForOneThatHangs() async {
        let mics = FakeMics(slow: true), (m, _) = mic(mics)
        var ready = 0
        m.askingPermission = { true }
        m.onReady = { ready += 1 }
        m.patience = 0.01
        m.start()
        await until("asked") { mics.asked == 1 }
        m.stop()
        try? await Task.sleep(for: .milliseconds(30))
        m.start()
        #expect(mics.asked == 1)  // waits its turn
        mics.answer(2)
        await until("ready") { ready == 1 }
        m.stop()
    }

    @Test func oneThatOpensJustAsTimeRunsOutIsClosed() async {
        let mics = FakeMics(slow: true), (m, _) = mic(mics, wait: 0.01)
        var failed = false
        m.onFailure = { _ in failed = true }
        m.start()
        Thread.sleep(forTimeInterval: 0.05)  // the time is up, but the main thread is busy
        mics.answer()
        Thread.sleep(forTimeInterval: 0.05)  // and now it is open
        await until("given up") { failed }
        await until("closed") { mics.made.first?.closed == true }
    }

    @Test func afterThreeThatHangNoMoreAreTriedUntilTheyComeBack() async {
        let mics = FakeMics(slow: true), (m, _) = mic(mics, wait: 0.02)
        var failures: [MicStreamer.MicError?] = [], ready = 0
        m.onFailure = { failures.append($0 as? MicStreamer.MicError) }
        m.onReady = { ready += 1 }
        for n in 1...3 {
            m.start()
            await until("asked \(n)") { mics.asked == n }
            await until("given up \(n)") { failures.count == n }
        }
        m.start()
        #expect(failures.last == .stuck && !m.running && mics.asked == 3)
        mics.slow = false
        m.openWait = 30
        mics.answer(3)
        await until("works again") {
            if !m.running { m.start() }
            return ready > 0
        }
        m.stop()
    }

    @Test func aDeviceChangeOpensItAgainAndKeepsWhatWasSaid() async {
        let mics = FakeMics(), (m, heard) = mic(mics)
        var ready = 0
        m.onReady = { ready += 1 }
        m.start()
        await until("ready") { ready == 1 }
        mics.made[0].speak(30)  // less than a chunk
        mics.made[0].changed()  // still runs: left alone
        mics.made[0].halt()
        mics.made[0].changed()
        await until("ready again") { ready == 2 }
        #expect(mics.made.count == 2 && mics.made[0].closed && m.opened)
        mics.made[1].speak(10)
        #expect(heard.bytes == 40 * 48)
        m.stop()
    }

    @Test func thePermissionQuestionHasNoTimeLimit() async {
        let mics = FakeMics(slow: true), (m, _) = mic(mics, wait: 0.01)
        var ready = false, checks = 0
        m.askingPermission = { checks += 1; return true }
        m.onReady = { ready = true }
        m.start()
        await until("waited several times") { checks > 3 }
        #expect(m.running)
        mics.answer()
        await until("ready") { ready }
        m.stop()
    }
}

/// The microphone without `AVAudioEngine` (20 December). None of these opens it.
@Suite struct DirectMicTests {
    @Test func itIsOpenedAgainOnlyForAReason() {
        #expect(DirectMic.stillFits(alive: true, rate: 48_000, opened: 48_000, isDefault: true))
        #expect(DirectMic.stillFits(alive: true, rate: nil, opened: 48_000, isDefault: true))  // it does not say
        #expect(!DirectMic.stillFits(alive: false, rate: 48_000, opened: 48_000, isDefault: true))  // unplugged
        #expect(!DirectMic.stillFits(alive: true, rate: 24_000, opened: 48_000, isDefault: true))  // earbuds switched
        #expect(!DirectMic.stillFits(alive: true, rate: 48_000, opened: 48_000, isDefault: false))  // another default
    }

    @Test func everyMicrophoneFormatCanBeConverted() throws {
        for (rate, channels) in [(48_000.0, UInt32(1)), (44_100, 2), (16_000, 1), (48_000, 4)] {
            let f = try #require(DirectMic.format(rate: rate, channels: channels))
            let frames = AVAudioFrameCount(rate / 10)
            let b = try #require(AVAudioPCMBuffer(pcmFormat: f, frameCapacity: frames))
            b.frameLength = frames
            for c in 0..<Int(channels) { for i in 0..<Int(frames) { b.floatChannelData![c][i] = Float(sin(Double(i) / 20)) / 2 } }
            // Changing the rate holds back a little of the first buffer and gives it with the next.
            let converter = try #require(PCMConverter(from: f))
            let out = (0..<6).map { _ in converter.convert(b) }
            for later in out.dropFirst() {
                #expect(abs(later.count - 2400) <= 40, "\(rate) Hz, \(channels) channels: \(out.map(\.count))")
                #expect(later.contains { abs(Int($0)) > 4000 })
            }
        }
        #expect(DirectMic.format(rate: 0, channels: 1) == nil && DirectMic.format(rate: 48_000, channels: 0) == nil)
    }
}

/// Asks macOS for the unit that hears, without a microphone or a prompt.
@Test func theSlowPartOfTheFirstOpeningIsDoneBeforehand() {
    #expect(DirectMic.warmUp())
    let began = Date()
    #expect(DirectMic.warmUp())
    #expect(Date().timeIntervalSince(began) < 0.5)
}
