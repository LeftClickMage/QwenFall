import Carbon
import Foundation

/// Esc as a global shortcut, for when the input tap cannot hear keys. macOS
/// creates a tap also for an app without Input Monitoring or Accessibility
/// (say after a rebuild), but takes the keys out of it, and then Esc would not
/// stop anything. A shortcut needs no permission. It does take Esc away from
/// the app in front, so it is on only while there is something to stop.
final class EscapeKey {
    let onPress: () -> Void
    private var ref: EventHotKeyRef?
    private var handler: EventHandlerRef?
    private static let id = EventHotKeyID(signature: OSType(0x4646_4553), id: 1)

    init(onPress: @escaping () -> Void) {
        self.onPress = onPress
        var type = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
        InstallEventHandler(GetApplicationEventTarget(), { _, event, data in
            guard let data, let event else { return OSStatus(eventNotHandledErr) }
            var hid = EventHotKeyID()
            GetEventParameter(event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID), nil,
                              MemoryLayout<EventHotKeyID>.size, nil, &hid)
            // The other shortcuts have their own handlers.
            guard hid.signature == EscapeKey.id.signature, hid.id == EscapeKey.id.id else { return OSStatus(eventNotHandledErr) }
            Unmanaged<EscapeKey>.fromOpaque(data).takeUnretainedValue().onPress()
            return noErr
        }, 1, &type, Unmanaged.passUnretained(self).toOpaque(), &handler)
    }

    var isOn: Bool {
        get { ref != nil }
        set {
            if newValue, ref == nil {
                RegisterEventHotKey(UInt32(kVK_Escape), 0, Self.id, GetApplicationEventTarget(), 0, &ref)
            } else if !newValue, let r = ref {
                UnregisterEventHotKey(r)
                ref = nil
            }
        }
    }

    deinit {
        isOn = false
        if let handler { RemoveEventHandler(handler) }
    }
}
