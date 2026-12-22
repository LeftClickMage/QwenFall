import Carbon
import Foundation

/// Return or Enter allows and Delete declines while a confirmation is on
/// screen. They are global shortcuts, so the key never also reaches the app in
/// front, where Return could send a message, and they are on only while
/// QwenFall asks. The answer goes out when the key comes up: an allowed
/// `press return` would otherwise run into this shortcut itself, and a held
/// Delete would go on in the app in front. `onDown` stops the clock until then.
final class AnswerKeys {
    /// Keys pressed this soon after the question were meant for the app in front.
    static let grace = 0.5
    static let signature = OSType(0x4646_414B)
    /// The place in this list + 1 is the shortcut's id.
    static let keys: [(code: Int, approves: Bool)] = [
        (kVK_Return, true), (kVK_ANSI_KeypadEnter, true), (kVK_Delete, false), (kVK_ForwardDelete, false),
    ]

    /// Whether the question has been on screen long enough.
    let ready: (_ approves: Bool) -> Bool
    let onDown: () -> Void
    let onAnswer: (Bool) -> Void
    private var refs: [EventHotKeyRef] = []
    private var handler: EventHandlerRef?
    private var down: UInt32?

    init(ready: @escaping (Bool) -> Bool, onDown: @escaping () -> Void = {}, onAnswer: @escaping (Bool) -> Void) {
        self.ready = ready
        self.onDown = onDown
        self.onAnswer = onAnswer
        var types = [kEventHotKeyPressed, kEventHotKeyReleased].map {
            EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32($0))
        }
        InstallEventHandler(GetApplicationEventTarget(), { _, event, data in
            guard let data, let event else { return OSStatus(eventNotHandledErr) }
            var hid = EventHotKeyID()
            GetEventParameter(event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID), nil,
                              MemoryLayout<EventHotKeyID>.size, nil, &hid)
            guard hid.signature == AnswerKeys.signature else { return OSStatus(eventNotHandledErr) }
            Unmanaged<AnswerKeys>.fromOpaque(data).takeUnretainedValue()
                .key(hid.id, pressed: GetEventKind(event) == UInt32(kEventHotKeyPressed))
            return noErr
        }, types.count, &types, Unmanaged.passUnretained(self).toOpaque(), &handler)
    }

    private func key(_ id: UInt32, pressed: Bool) {
        guard Self.keys.indices.contains(Int(id) - 1) else { return }
        let approves = Self.keys[Int(id) - 1].approves
        if pressed {
            down = ready(approves) ? id : nil
            if down != nil { onDown() }
        } else if down == id {
            isOn = false
            onAnswer(approves)
        }
    }

    var isOn: Bool {
        get { !refs.isEmpty }
        set {
            guard newValue != isOn else { return }
            down = nil
            if newValue {
                for (i, key) in Self.keys.enumerated() {
                    var ref: EventHotKeyRef?
                    let id = EventHotKeyID(signature: Self.signature, id: UInt32(i + 1))
                    RegisterEventHotKey(UInt32(key.code), 0, id, GetApplicationEventTarget(), 0, &ref)
                    if let ref { refs.append(ref) }
                }
            } else {
                refs.forEach { UnregisterEventHotKey($0) }
                refs = []
            }
        }
    }

    deinit {
        isOn = false
        if let handler { RemoveEventHandler(handler) }
    }
}
