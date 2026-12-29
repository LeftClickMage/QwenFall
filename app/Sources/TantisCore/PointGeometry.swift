import Foundation

/// Where a mark's label goes: under the mark, above it when there is no room below, and never off the display.
public enum PointGeometry {
    public static let pad = 6.0

    /// The ring around a target: a little wider than the control, and never smaller than can be seen.
    public static func ring(_ r: CGRect) -> CGRect {
        let w = max(r.width + 2 * pad, 34), h = max(r.height + 2 * pad, 34)
        return CGRect(x: r.midX - w / 2, y: r.midY - h / 2, width: w, height: h)
    }

    public static func label(_ size: CGSize, for ring: CGRect, on screen: CGRect) -> CGRect {
        var y = ring.maxY + 6
        if y + size.height > screen.maxY - 4 { y = ring.minY - size.height - 6 }
        let x = min(max(ring.midX - size.width / 2, screen.minX + 4), screen.maxX - size.width - 4)
        return CGRect(x: x, y: min(max(y, screen.minY + 4), screen.maxY - size.height - 4), width: size.width, height: size.height)
    }
}
