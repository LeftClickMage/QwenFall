import AudioToolbox
import AVFoundation
import Combine
import Foundation

/// Converts any PCM buffer to 24 kHz mono 16-bit little-endian samples.
public final class PCMConverter {
    public static let outputFormat = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: 24_000, channels: 1, interleaved: true)!
    let converter: AVAudioConverter

    public init?(from input: AVAudioFormat) {
        guard let c = AVAudioConverter(from: input, to: Self.outputFormat) else { return nil }
        // A discrete microphone layout has no speaker positions for a mono
        // downmix. Core Audio may return full buffers of zeros in that case.
        // Take the first input channel, leaving standard layouts unchanged.
        if input.channelCount > 1,
           input.channelLayout?.layoutTag == (kAudioChannelLayoutTag_DiscreteInOrder | input.channelCount) {
            c.channelMap = [0]
        }
        converter = c
    }

    public func convert(_ buffer: AVAudioPCMBuffer) -> [Int16] {
        let ratio = Self.outputFormat.sampleRate / buffer.format.sampleRate
        let capacity = AVAudioFrameCount(Double(buffer.frameLength) * ratio + 32)
        guard let out = AVAudioPCMBuffer(pcmFormat: Self.outputFormat, frameCapacity: capacity) else { return [] }
        var fed = false
        var err: NSError?
        converter.convert(to: out, error: &err) { _, status in
            if fed {
                status.pointee = .noDataNow
                return nil
            }
            fed = true
            status.pointee = .haveData
            return buffer
        }
        guard err == nil, let p = out.int16ChannelData else { return [] }
        return Array(UnsafeBufferPointer(start: p[0], count: Int(out.frameLength)))
    }
}

/// Collects samples and emits fixed-size chunks (default 40 ms at 24 kHz).
public struct PCMChunker {
    public let samplesPerChunk: Int
    var pending: [Int16] = []

    public init(chunkMs: Int = 40, sampleRate: Int = 24_000) {
        precondition((20...40).contains(chunkMs), "chunks are 20-40 ms")
        samplesPerChunk = sampleRate * chunkMs / 1000
    }

    /// Little-endian PCM16 chunks ready to send.
    public mutating func push(_ samples: [Int16]) -> [Data] {
        pending += samples
        var out: [Data] = []
        while pending.count >= samplesPerChunk {
            let chunk = pending.prefix(samplesPerChunk)
            pending.removeFirst(samplesPerChunk)
            out.append(Self.littleEndian(Array(chunk)))
        }
        return out
    }

    public mutating func flush() -> Data? {
        guard !pending.isEmpty else { return nil }
        defer { pending.removeAll() }
        return Self.littleEndian(pending)
    }

    public static func littleEndian(_ s: [Int16]) -> Data {
        var d = Data(capacity: s.count * 2)
        for v in s {
            let u = UInt16(bitPattern: v)
            d.append(UInt8(u & 0xFF))
            d.append(UInt8(u >> 8))
        }
        return d
    }
}

/// RMS level in 0...1 (dBFS -50...0 mapped linearly), drives the listening rings.
public enum AudioLevel {
    public static func rms(_ s: [Int16]) -> Double {
        guard !s.isEmpty else { return 0 }
        var sum = 0.0
        for v in s { let f = Double(v) / 32768; sum += f * f }
        return (sum / Double(s.count)).squareRoot()
    }

    public static func level(_ s: [Int16]) -> Double {
        let r = rms(s)
        guard r > 0 else { return 0 }
        let db = 20 * log10(r)
        return min(1, max(0, (db + 50) / 50))
    }
}

/// Request access without opening an audio stream.
@MainActor
public final class MicrophonePermission: ObservableObject {
    @Published public private(set) var status: AVAuthorizationStatus
    @Published public private(set) var requesting = false
    private let readStatus: () -> AVAuthorizationStatus
    private let request: () async -> Bool

    public convenience init() {
        self.init(readStatus: { MicStreamer.permission },
                  request: { await AVCaptureDevice.requestAccess(for: .audio) })
    }

    init(readStatus: @escaping () -> AVAuthorizationStatus, request: @escaping () async -> Bool) {
        self.readStatus = readStatus
        self.request = request
        status = readStatus()
    }

    public func refresh() {
        let current = readStatus()
        if current != status { status = current }
    }

    public func resolve(openSettings: () -> Void) async {
        guard !requesting else { return }
        refresh()
        guard status == .notDetermined else {
            openSettings()
            return
        }
        requesting = true
        defer { requesting = false }
        _ = await request()
        refresh()
    }
}

/// A microphone that is open. Used only on `MicStreamer`'s queue.
protocol MicInput: AnyObject {
    var isRunning: Bool { get }
    func close()
}

/// The real one: Core Audio's input unit on the microphone alone.
///
/// Until 20 December this was an `AVAudioEngine`. That also sets up the
/// speakers, and on about half of the presses macOS then changed the engine's
/// configuration and stopped it just after it had started. It was opened again
/// each time, up to ten times in a row (1.9 s), and the first words were lost.
final class DirectMic: MicInput {
    /// Gets the sound on Core Audio's thread and hands it on from a queue.
    private final class Sink {
        let unit: AudioUnit, format: AVAudioFormat, buffer: (AVAudioPCMBuffer) -> Void
        let queue = DispatchQueue(label: "ai.qwenfall.microphone.sound", qos: .userInteractive)

        init(unit: AudioUnit, format: AVAudioFormat, buffer: @escaping (AVAudioPCMBuffer) -> Void) {
            self.unit = unit
            self.format = format
            self.buffer = buffer
        }

        func render(_ flags: UnsafeMutablePointer<AudioUnitRenderActionFlags>, _ time: UnsafePointer<AudioTimeStamp>, _ frames: UInt32) -> OSStatus {
            guard let sound = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: frames) else { return noErr }
            sound.frameLength = frames
            let status = AudioUnitRender(unit, flags, time, 1, frames, sound.mutableAudioBufferList)
            if status == noErr { queue.async { [buffer] in buffer(sound) } }
            return status
        }
    }

    private static let system = AudioObjectID(kAudioObjectSystemObject)
    private let unit: AudioUnit
    private let sink: Unmanaged<Sink>
    private let device: AudioObjectID, rate: Double
    /// It was opened as the system's default input, and goes along when that changes.
    private let followsDefault: Bool
    private let watchQueue = DispatchQueue(label: "ai.qwenfall.microphone.devices")
    private var watches: [(AudioObjectID, AudioObjectPropertyAddress, AudioObjectPropertyListenerBlock)] = []
    private var closed = false

    /// The kind of unit that hears. The first question for it in the life of an app can take two seconds: macOS answers
    /// from a helper of its own (AudioComponentRegistrar), which it has to start when it is not there. On 26 December
    /// that was the first press after QwenFall had opened, and the first words were lost.
    private static let component: AudioComponent? = {
        var what = AudioComponentDescription(componentType: kAudioUnitType_Output, componentSubType: kAudioUnitSubType_HALOutput,
                                             componentManufacturer: kAudioUnitManufacturer_Apple, componentFlags: 0, componentFlagsMask: 0)
        return AudioComponentFindNext(nil, &what)
    }()

    /// Everything about the first opening that takes long, and no microphone: nothing is heard or asked for.
    /// False when there is no such unit.
    @discardableResult static func warmUp() -> Bool {
        var unit: AudioUnit?
        guard let component, AudioComponentInstanceNew(component, &unit) == noErr, let unit else { return false }
        AudioComponentInstanceDispose(unit)
        return true
    }

    /// `device`: Core Audio device to open; nil = the system default input.
    /// `changed`: devices came or went, or the microphone got another format.
    init(device wanted: UInt32?, buffer: @escaping (AVAudioPCMBuffer) -> Void, changed: @escaping () -> Void) throws {
        // A device that vanished since Settings listed it: the default.
        let picked = wanted.flatMap { Self.alive($0) ? $0 : nil }
        guard let device = picked ?? Self.defaultInput() else { throw MicStreamer.MicError.noInput }
        var made: AudioUnit?
        guard let component = Self.component else { throw MicStreamer.MicError.noInput }
        try Self.check(AudioComponentInstanceNew(component, &made))
        guard let unit = made else { throw MicStreamer.MicError.noInput }
        var sink: Unmanaged<Sink>?
        do {
            // Bus 1 is the microphone, bus 0 the speakers, which stay out of it.
            try Self.set(unit, kAudioOutputUnitProperty_EnableIO, kAudioUnitScope_Input, 1, UInt32(1))
            try Self.set(unit, kAudioOutputUnitProperty_EnableIO, kAudioUnitScope_Output, 0, UInt32(0))
            try Self.set(unit, kAudioOutputUnitProperty_CurrentDevice, kAudioUnitScope_Global, 0, device)
            var own = AudioStreamBasicDescription(), size = UInt32(MemoryLayout<AudioStreamBasicDescription>.size)
            try Self.check(AudioUnitGetProperty(unit, kAudioUnitProperty_StreamFormat, kAudioUnitScope_Input, 1, &own, &size))
            // The microphone's own rate and channels: the unit does not convert rates.
            guard let format = Self.format(rate: own.mSampleRate, channels: own.mChannelsPerFrame) else { throw MicStreamer.MicError.noInput }
            try Self.set(unit, kAudioUnitProperty_StreamFormat, kAudioUnitScope_Output, 1, format.streamDescription.pointee)
            let held = Unmanaged.passRetained(Sink(unit: unit, format: format, buffer: buffer))
            sink = held
            try Self.set(unit, kAudioOutputUnitProperty_SetInputCallback, kAudioUnitScope_Global, 0,
                         AURenderCallbackStruct(inputProc: { me, flags, time, _, frames, _ in
                             Unmanaged<Sink>.fromOpaque(me).takeUnretainedValue().render(flags, time, frames)
                         }, inputProcRefCon: held.toOpaque()))
            try Self.check(AudioUnitInitialize(unit))
            try Self.check(AudioOutputUnitStart(unit))
            self.unit = unit
            self.sink = held
            self.device = device
            rate = own.mSampleRate
            followsDefault = picked == nil
        } catch {
            AudioComponentInstanceDispose(unit)
            sink?.release()
            throw error
        }
        watch(device, kAudioDevicePropertyDeviceIsAlive, changed)
        watch(device, kAudioDevicePropertyNominalSampleRate, changed)
        if followsDefault { watch(Self.system, kAudioHardwarePropertyDefaultInputDevice, changed) }
        // Earbuds can change while they open, before anybody watched.
        if !isRunning { changed() }
    }

    deinit { close() }

    /// False when it has to be opened again to go on hearing.
    var isRunning: Bool {
        !closed && Self.stillFits(alive: Self.alive(device), rate: Self.rate(device), opened: rate,
                                  isDefault: !followsDefault || Self.defaultInput() == device)
    }

    static func stillFits(alive: Bool, rate: Double?, opened: Double, isDefault: Bool) -> Bool {
        alive && isDefault && (rate == nil || rate == opened)
    }

    func close() {
        guard !closed else { return }
        closed = true
        for (object, address, block) in watches {
            var a = address
            AudioObjectRemovePropertyListenerBlock(object, &a, watchQueue, block)
        }
        watches = []
        AudioOutputUnitStop(unit)
        AudioUnitUninitialize(unit)
        AudioComponentInstanceDispose(unit)
        sink.release()  // no callback comes after that
    }

    /// Nil when there is nothing to hear. More than two channels have no
    /// speaker positions: `PCMConverter` takes the first.
    static func format(rate: Double, channels: UInt32) -> AVAudioFormat? {
        guard rate > 0, channels > 0 else { return nil }
        if channels <= 2 { return AVAudioFormat(standardFormatWithSampleRate: rate, channels: channels) }
        guard let layout = AVAudioChannelLayout(layoutTag: kAudioChannelLayoutTag_DiscreteInOrder | channels) else { return nil }
        return AVAudioFormat(standardFormatWithSampleRate: rate, channelLayout: layout)
    }

    private func watch(_ object: AudioObjectID, _ selector: AudioObjectPropertySelector, _ changed: @escaping () -> Void) {
        var a = Self.address(selector)
        let block: AudioObjectPropertyListenerBlock = { _, _ in changed() }
        if AudioObjectAddPropertyListenerBlock(object, &a, watchQueue, block) == noErr { watches.append((object, a, block)) }
    }

    private static func address(_ selector: AudioObjectPropertySelector) -> AudioObjectPropertyAddress {
        AudioObjectPropertyAddress(mSelector: selector, mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
    }

    private static func read<T>(_ object: AudioObjectID, _ selector: AudioObjectPropertySelector, _ start: T) -> T? {
        var a = address(selector), value = start, size = UInt32(MemoryLayout<T>.size)
        return AudioObjectGetPropertyData(object, &a, 0, nil, &size, &value) == noErr ? value : nil
    }

    private static func alive(_ device: AudioObjectID) -> Bool { read(device, kAudioDevicePropertyDeviceIsAlive, UInt32(0)) == 1 }
    private static func rate(_ device: AudioObjectID) -> Double? { read(device, kAudioDevicePropertyNominalSampleRate, Double(0)) }
    private static func defaultInput() -> AudioObjectID? {
        read(system, kAudioHardwarePropertyDefaultInputDevice, AudioObjectID(0)).flatMap { $0 == kAudioObjectUnknown ? nil : $0 }
    }

    private static func set<T>(_ unit: AudioUnit, _ property: AudioUnitPropertyID, _ scope: AudioUnitScope, _ bus: AudioUnitElement, _ value: T) throws {
        var v = value
        try check(AudioUnitSetProperty(unit, property, scope, bus, &v, UInt32(MemoryLayout<T>.size)))
    }

    private static func check(_ status: OSStatus) throws {
        if status != noErr { throw NSError(domain: NSOSStatusErrorDomain, code: Int(status)) }
    }
}

/// Microphone -> 24 kHz mono PCM16 chunks. Starting it opens the mic (and may
/// prompt for permission); nothing starts it until the user holds the talk key.
///
/// Opening and closing run on a queue of their own. On 19 December Core Audio
/// never came back from opening the microphone after the sound device changed,
/// and on the main thread that froze the app, Esc and Quit included. An
/// attempt that takes too long is given up with its queue, and the next one
/// gets a new queue.
///
/// `start`, `stop` and the properties belong to the main thread.
public final class MicStreamer {
    public enum MicError: Error {
        case noInput
        /// It did not open in time.
        case noAnswer
        /// Several attempts never came back. Each holds a thread, so no more are made.
        case stuck
    }

    typealias Open = (_ device: UInt32?, _ buffer: @escaping (AVAudioPCMBuffer) -> Void, _ changed: @escaping () -> Void) throws -> MicInput

    /// A queue and the microphone open on it; `input` is used only there.
    private final class Line {
        let queue = DispatchQueue(label: "ai.qwenfall.microphone", qos: .userInteractive)
        var input: MicInput?
        /// Openings that have not come back, and since when the oldest is under way. Main thread.
        var waiting = 0
        var since: Date?
    }

    static let maxStuck = 3

    private let open: Open
    private var line = Line()
    private var stuck = 0
    /// Guards `turn`, the converter and the chunker: buffers arrive on an audio thread.
    private let lock = NSLock()
    /// Which opening counts. Buffers and results of an earlier one are ignored.
    private var turn = 0
    var converter: PCMConverter?
    var chunker = PCMChunker()

    /// Called in order, on the audio thread or, for the rest at `stop`, the main thread.
    public var onChunk: ((Data) -> Void)?
    public var onLevel: ((Double) -> Void)?
    /// The microphone is open: what is said from now on is heard. Main thread.
    public var onReady: (() -> Void)?
    /// It could not be opened, or not again after a device change. Main thread.
    public var onFailure: ((Error) -> Void)?
    /// The Core Audio device to open, looked up on the microphone's queue; nil = the system default input.
    public var device: () -> UInt32? = { nil }
    /// From `start` until `stop` or a failure.
    public private(set) var running = false
    /// It has been open at some point since `start`.
    public private(set) var opened = false
    private var ready = false
    /// Longer than Bluetooth earbuds take to switch to their microphone.
    var openWait = 4.0
    /// A press that finds an earlier opening still hanging after this long does not queue behind it.
    var patience = 1.0
    /// macOS is asking the user for the microphone, which can take any time.
    var askingPermission: () -> Bool = { MicStreamer.permission == .notDetermined }

    /// When the app opens, so the first press of the talk keys is as quick as the others. Not on the microphone's own
    /// queue: a press meanwhile opens it as soon as the same answer is there.
    public static func warmUp() { DispatchQueue.global(qos: .userInitiated).async { DirectMic.warmUp() } }

    public convenience init() { self.init(open: { try DirectMic(device: $0, buffer: $1, changed: $2) }) }

    init(open: @escaping Open) { self.open = open }

    public static var permission: AVAuthorizationStatus { AVCaptureDevice.authorizationStatus(for: .audio) }

    /// Returns at once; `onReady` or `onFailure` follows, unless `stop` comes first.
    public func start() {
        guard !running else { return }
        // One that was let go while it hung: nobody waits for it any more, so
        // this press would queue behind it, and so would every later one (19
        // December, 12:25, after two presses 40 ms apart).
        if let since = line.since, Date().timeIntervalSince(since) > patience, !askingPermission() { abandonLine() }
        guard stuck < Self.maxStuck else {
            onFailure?(MicError.stuck)
            return
        }
        running = true
        opened = false
        lock.withLock { chunker = PCMChunker() }
        begin()
    }

    private func begin() {
        ready = false
        let t = lock.withLock { () -> Int in
            turn += 1
            converter = nil  // the next microphone can have another format
            return turn
        }
        let line = line, open = open, device = device
        line.waiting += 1
        if line.since == nil { line.since = Date() }
        line.queue.async { [weak self] in
            defer {
                DispatchQueue.main.async {
                    line.waiting -= 1
                    line.since = line.waiting > 0 ? Date() : nil
                }
            }
            line.input?.close()
            line.input = nil
            guard self?.isCurrent(t) == true else { return }  // released meanwhile
            do {
                let input = try open(device(), { self?.receive($0, t) }, { self?.devicesChanged(t, line) })
                guard self?.isCurrent(t) == true else { return input.close() }
                line.input = input
                DispatchQueue.main.async { self?.didOpen(t) }
            } catch {
                DispatchQueue.main.async { self?.fail(t, error) }
            }
        }
        giveUpLater(t)
    }

    private func giveUpLater(_ t: Int) {
        DispatchQueue.main.asyncAfter(deadline: .now() + openWait) { [weak self] in
            guard let self, self.running, !self.ready, self.isCurrent(t) else { return }
            if self.askingPermission() { return self.giveUpLater(t) }
            self.abandonLine()
            self.fail(t, MicError.noAnswer)
        }
    }

    /// Leaves an opening that hangs to its own queue; the next one gets a new queue.
    private func abandonLine() {
        stuck += 1
        // Should it come back after all, also in this very moment, it is closed.
        let late = line
        late.queue.async { [weak self] in
            late.input?.close()
            late.input = nil
            DispatchQueue.main.async { self?.stuck -= 1 }
        }
        line = Line()
    }

    private func isCurrent(_ t: Int) -> Bool { lock.withLock { turn == t } }

    private func didOpen(_ t: Int) {
        guard running, isCurrent(t) else { return }
        ready = true
        opened = true
        onReady?()
    }

    private func fail(_ t: Int, _ error: Error) {
        guard running, isCurrent(t) else { return }
        end()
        onFailure?(error)
    }

    /// Devices that come and go stop the engine: open the microphone again.
    private func devicesChanged(_ t: Int, _ line: Line) {
        line.queue.async { [weak self] in
            guard let input = line.input, !input.isRunning else { return }
            DispatchQueue.main.async {
                guard let self, self.running, self.isCurrent(t) else { return }
                self.begin()
            }
        }
    }

    public func stop() {
        guard running else { return }
        end()
    }

    /// No buffer gets through after this, so the rest of the audio goes out last.
    private func end() {
        running = false
        ready = false
        lock.withLock {
            turn += 1
            if let tail = chunker.flush() { onChunk?(tail) }
        }
        let line = line
        line.queue.async {
            line.input?.close()
            line.input = nil
        }
    }

    private func receive(_ buf: AVAudioPCMBuffer, _ t: Int) {
        lock.withLock { if turn == t { process(buf) } }
    }

    /// Public so tests can feed generated buffers without a microphone.
    public func handle(_ buf: AVAudioPCMBuffer) { lock.withLock { process(buf) } }

    private func process(_ buf: AVAudioPCMBuffer) {
        if converter == nil { converter = PCMConverter(from: buf.format) }
        guard let samples = converter?.convert(buf), !samples.isEmpty else { return }
        onLevel?(AudioLevel.level(samples))
        for c in chunker.push(samples) { onChunk?(c) }
    }
}
