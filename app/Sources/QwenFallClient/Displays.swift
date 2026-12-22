import AppKit
import CoreGraphics
import QwenFallCore

public enum Displays {
    /// Active displays in Quartz global points, main display first.
    public static func all() -> [DisplayGeometry] {
        var count: UInt32 = 0
        CGGetActiveDisplayList(0, nil, &count)
        var ids = [CGDirectDisplayID](repeating: 0, count: Int(count))
        CGGetActiveDisplayList(count, &ids, &count)
        let main = CGMainDisplayID()
        return ids.sorted { a, _ in a == main }.map(geometry(for:))
    }

    public static func geometry(for id: CGDirectDisplayID) -> DisplayGeometry {
        let b = CGDisplayBounds(id)
        var scale = 1.0
        if let mode = CGDisplayCopyDisplayMode(id), mode.width > 0 {
            scale = Double(mode.pixelWidth) / Double(mode.width)
        }
        return DisplayGeometry(id: id, x: b.origin.x, y: b.origin.y, widthPt: b.width, heightPt: b.height, scale: scale)
    }

    public static var main: DisplayGeometry { geometry(for: CGMainDisplayID()) }

    public static func containing(_ p: CGPoint) -> DisplayGeometry? { all().first { $0.contains(p.x, p.y) } }

    /// The display with the middle of an app's front window: its topmost ordinary
    /// one. Nil without one; small helper windows do not count.
    public static func ofFrontWindow(pid: pid_t) -> DisplayGeometry? {
        guard let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]]
        else { return nil }
        let displays = all()
        for w in list where w[kCGWindowLayer as String] as? Int == 0 && w[kCGWindowOwnerPID as String] as? pid_t == pid {
            guard let b = w[kCGWindowBounds as String] as? NSDictionary, let r = CGRect(dictionaryRepresentation: b as CFDictionary),
                  r.width >= 100, r.height >= 100, let d = displays.first(where: { $0.contains(r.midX, r.midY) }) else { continue }
            return d
        }
        return nil
    }

    /// Mapping for a frame of the given display, with the default long-edge cap.
    public static func mapping(for d: DisplayGeometry, maxEdge: Int = CaptureOptions().maxEdge) -> Mapping {
        let (w, h) = Mapping.frameSize(widthPt: d.widthPt, heightPt: d.heightPt, scale: d.scale, maxEdge: maxEdge)
        return Mapping(shotW: w, shotH: h, display: d)
    }

    public static func info(_ d: DisplayGeometry) -> DisplayInfo {
        DisplayInfo(id: d.id, widthPt: d.widthPt, heightPt: d.heightPt, scale: d.scale, originX: d.x, originY: d.y)
    }

    /// The NSScreen for a display id.
    public static func screen(for id: CGDirectDisplayID) -> NSScreen? {
        NSScreen.screens.first {
            ($0.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber)?.uint32Value == id
        }
    }

    /// Quartz global (top-left origin) -> AppKit global (bottom-left of the main screen).
    public static func toAppKit(_ p: CGPoint) -> CGPoint {
        let mainH = CGDisplayBounds(CGMainDisplayID()).height
        return CGPoint(x: p.x, y: mainH - p.y)
    }

    public static var pointer: CGPoint { CGEvent(source: nil)?.location ?? .zero }
}
