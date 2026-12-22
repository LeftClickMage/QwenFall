import AppKit

/// The logo: a soap bubble falling from the top left on a dark navy tile. The
/// film is clear in the middle and shows its colours toward the white edge; the
/// light is mirrored on the far side. `scripts/make_icon.sh` makes the app icon
/// with this file too, so it uses AppKit only.
enum Logo {
    static func draw(in ctx: CGContext, box: CGRect) {
        let w = box.width
        ctx.saveGState()
        ctx.addPath(CGPath(roundedRect: box, cornerWidth: w * 0.225, cornerHeight: w * 0.225, transform: nil))
        ctx.clip()
        ctx.drawLinearGradient(gradient([(0, rgb(0x1B2A4E)), (0.5, rgb(0x111C38)), (1, rgb(0x080E1F))]),
                               start: CGPoint(x: box.midX, y: box.minY), end: CGPoint(x: box.midX, y: box.maxY), options: [])
        ctx.restoreGState()
        // The same room on all four sides.
        bubble(ctx, CGPoint(x: box.minX + 0.502 * w, y: box.minY + 0.502 * w), 0.31 * w)
    }

    static func image(size: CGFloat) -> NSImage {
        NSImage(size: NSSize(width: size, height: size), flipped: true) { r in
            if let c = NSGraphicsContext.current?.cgContext { draw(in: c, box: r) }
            return true
        }
    }

    private static let space = CGColorSpace(name: CGColorSpace.sRGB)!

    private static func rgb(_ hex: UInt32, _ a: CGFloat = 1) -> CGColor {
        CGColor(colorSpace: space, components: [CGFloat((hex >> 16) & 255) / 255, CGFloat((hex >> 8) & 255) / 255, CGFloat(hex & 255) / 255, a])!
    }
    private static func gradient(_ stops: [(CGFloat, CGColor)]) -> CGGradient {
        CGGradient(colorsSpace: space, colors: stops.map(\.1) as CFArray, locations: stops.map(\.0))!
    }

    /// In a context whose y runs down.
    private static func bubble(_ ctx: CGContext, _ c: CGPoint, _ r: CGFloat) {
        let small = r < 11
        ctx.saveGState()
        defer { ctx.restoreGState() }
        ctx.translateBy(x: c.x, y: c.y)
        ctx.rotate(by: .pi / 4)  // x runs along the fall, which stretches the bubble a little
        ctx.scaleBy(x: 1.03 * r, y: 0.98 * r)
        // Round in front, drawn out and narrower behind.
        func drop(_ k: CGFloat) -> CGPath {
            let p = CGMutablePath()
            p.addLines(between: (0..<120).map { at(CGFloat($0) / 60 * .pi, k) })
            p.closeSubpath()
            return p
        }
        func at(_ a: CGFloat, _ k: CGFloat) -> CGPoint {
            let back = max(0, -cos(a)), pull: CGFloat = 0.07
            return CGPoint(x: k * cos(a) * (1 + pull * back * back), y: k * sin(a) * (1 - 0.6 * pull * back * back))
        }
        ctx.saveGState()
        ctx.addPath(drop(1))
        ctx.clip()
        // Clear in the middle, brighter only close to the edge.
        ctx.setFillColor(rgb(0x9CC4FF, small ? 0.12 : 0.04))
        ctx.addPath(drop(1))
        ctx.fillPath()
        // Soap film: colours that turn around the edge and are gone before the middle.
        let film: [UInt32] = [0x55D6FF, 0x8CF0C8, 0xFFD08A, 0xFF8FCB, 0xB98CFF, 0x7FA2FF]
        ctx.beginTransparencyLayer(auxiliaryInfo: nil)
        for (i, hue) in film.enumerated() {
            let a = CGFloat(i) / CGFloat(film.count) * 2 * .pi, spot = CGPoint(x: cos(a), y: sin(a))
            ctx.drawRadialGradient(gradient([(0, rgb(hue)), (0.35, rgb(hue, 0.75)), (1, rgb(hue, 0))]), startCenter: spot, startRadius: 0, endCenter: spot, endRadius: 1.15, options: [])
        }
        ctx.setBlendMode(.destinationIn)
        ctx.drawRadialGradient(gradient([(0, rgb(0, 0.03)), (0.5, rgb(0, 0.05)), (0.72, rgb(0, 0.14)), (0.88, rgb(0, 0.36)), (1, rgb(0, 0.7))]),
                               startCenter: .zero, startRadius: 0, endCenter: .zero, endRadius: 1.02, options: [.drawsAfterEndLocation])
        ctx.endTransparencyLayer()
        ctx.restoreGState()
        // The edge, white all the way round.
        ctx.addPath(drop(1))
        ctx.addPath(drop(1 - (small ? max(0.14, min(0.45, 0.9 / r)) : 0.03)))
        ctx.setFillColor(rgb(0xFFFFFF, 0.97))
        ctx.fillPath(using: .evenOdd)
        // A glint: the edge again, a little inside it toward the light, thin at both ends.
        let turns = (0...48).map { CGFloat($0) / 48 }, wide: CGFloat = small ? 0.1 : 0.042
        func angle(_ t: CGFloat) -> CGFloat { .pi * (0.93 + 0.45 * t) }
        ctx.addLines(between: turns.map { at(angle($0), 0.84) } + turns.reversed().map { at(angle($0), 0.84 - wide * sin(.pi * $0)) })
        ctx.setFillColor(rgb(0xFFFFFF, 0.97))
        ctx.fillPath()
        guard !small else { return }
        // Its mirror image on the far side, smaller and fainter.
        func far(_ t: CGFloat) -> CGFloat { .pi * (-0.1 + 0.3 * t) }
        ctx.addLines(between: turns.map { at(far($0), 0.85) } + turns.reversed().map { at(far($0), 0.85 - 0.035 * sin(.pi * $0)) })
        ctx.setFillColor(rgb(0xFFFFFF, 0.7))
        ctx.fillPath()
    }
}
