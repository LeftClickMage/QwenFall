import AppKit
import SwiftUI

/// What the chat box fills with. The animation is one (`Water`, `Pour`,
/// `Wobble`); the liquid is what differs.
struct Liquid: Equatable {
    var color: Color
    /// How much of the colour is in it; the rest is what is under the box.
    var depth: Double
    /// The light along its front.
    var light: Color
    /// 0 plain water, 1 with glints in it.
    var magic: Double

    /// Autopilot: Tantis has the mouse.
    static let navy = Liquid(color: Theme.Palette.navy, depth: Water.depth, light: .white, magic: 0)
    /// Hidden Lookup: a page nobody sees. Deeper than the navy, so that the
    /// glints in it leave white words at 4.5:1 over a white page too.
    static let violet = Liquid(color: Theme.Palette.violet, depth: 0.8, light: Theme.Palette.lavender, magic: 1)
}

/// One speck of light in the violet. Those in the margin, where no word ever
/// is (13 points at the sides, 9 above and below), may be bright; those behind
/// the words stay faint enough for them to be read.
struct Glint: Equatable {
    var center: CGPoint
    var radius: CGFloat
    var alpha: Double
    /// Seconds from dark to dark, and where in that it is at time 0.
    var period: Double
    var phase: Double

    static let deep = 0.28, rim = 0.85
    static let margin = CGSize(width: 13, height: 9)
    /// The soft light that drifts through it, at its brightest.
    static let glow = 0.16

    /// The same places every time, spread by the golden ratio. Top left is 0.
    static func all(in size: CGSize) -> [Glint] {
        guard size.width > 30, size.height > 20 else { return [] }
        func part(_ i: Int, _ k: Double) -> CGFloat { CGFloat((Double(i) * k + 0.13).truncatingRemainder(dividingBy: 1)) }
        let inner = CGRect(origin: .zero, size: size).insetBy(dx: margin.width, dy: margin.height)
        // One along the margin every 34 points or so, above and below in turn.
        let edge = min(14, max(3, Int(size.width / 34)))
        var all = (0..<edge).map { i in
            let x = 14 + (size.width - 28) * (CGFloat(i) + 0.2 + 0.6 * part(i, 0.618)) / CGFloat(edge)
            let r: CGFloat = i % 3 == 0 ? 3.5 : 2.5
            return Glint(center: CGPoint(x: x, y: i % 2 == 0 ? 4.5 : size.height - 4.5), radius: r, alpha: rim,
                         period: 2.6 + 2.2 * Double(part(i, 0.414)), phase: 5 * Double(part(i, 0.732)))
        }
        all += (0..<edge).map { i in
            Glint(center: CGPoint(x: inner.minX + inner.width * part(i, 0.618), y: inner.minY + inner.height * part(i, 0.414)),
                  radius: i % 4 == 0 ? 4.5 : 3, alpha: deep, period: 3.4 + 2.6 * Double(part(i, 0.732)), phase: 6 * Double(part(i, 0.236)))
        }
        return all
    }
}

/// Glints and a slow soft light inside the violet. Core Animation moves them
/// in the window server, so they cost Tantis nothing for each frame.
struct Magic: NSViewRepresentable {
    var still = false

    func makeNSView(context: Context) -> Sparkle { Sparkle(still: still) }
    func updateNSView(_ v: Sparkle, context: Context) {}

    final class Sparkle: NSView {
        let still: Bool
        private var built = CGSize.zero

        init(still: Bool) {
            self.still = still
            super.init(frame: .zero)
            layer = CALayer()
            wantsLayer = true
            layer?.cornerRadius = 20
            layer?.cornerCurve = .continuous
            layer?.masksToBounds = true
        }
        required init?(coder: NSCoder) { nil }
        override var isFlipped: Bool { true }
        override func hitTest(_ point: NSPoint) -> NSView? { nil }

        override func layout() {
            super.layout()
            guard bounds.size != built, let layer else { return }
            built = bounds.size
            CATransaction.begin()
            CATransaction.setDisableActions(true)
            layer.sublayers?.forEach { $0.removeFromSuperlayer() }
            // Layers of a view count from the bottom, whatever the view says.
            let size = bounds.size, up = !layer.contentsAreFlipped()
            func at(_ p: CGPoint) -> CGPoint { CGPoint(x: p.x, y: up ? size.height - p.y : p.y) }
            let glow = NSColor(Theme.Palette.glow), lavender = NSColor(Theme.Palette.lavender)
            for (i, x) in [0.2, 0.55, 0.85].enumerated() {
                let light = CAGradientLayer()
                light.type = .radial
                light.colors = [glow.withAlphaComponent(Glint.glow).cgColor, glow.withAlphaComponent(0).cgColor]
                light.startPoint = CGPoint(x: 0.5, y: 0.5)
                light.endPoint = CGPoint(x: 1, y: 1)
                light.bounds = CGRect(x: 0, y: 0, width: max(80, size.height * 2), height: max(44, size.height * 1.5))
                let from = at(CGPoint(x: size.width * x, y: size.height * (i == 1 ? 0.8 : 0.25)))
                light.position = from
                layer.addSublayer(light)
                if !still {
                    let drift = CABasicAnimation(keyPath: "position")
                    drift.fromValue = from
                    drift.toValue = at(CGPoint(x: size.width * (x + (i == 1 ? -0.25 : 0.2)), y: size.height * (i == 1 ? 0.2 : 0.8)))
                    repeatForever(drift, seconds: [7, 9, 11][i], phase: Double(i) * 3, back: true)
                    light.add(drift, forKey: "drift")
                }
            }
            for (i, g) in Glint.all(in: size).enumerated() {
                let star = CAShapeLayer()
                star.path = Self.star(g.radius)
                star.fillColor = lavender.withAlphaComponent(g.alpha).cgColor
                star.position = at(g.center)
                star.opacity = still ? (i % 3 == 0 ? 0.5 : 1) : 0
                layer.addSublayer(star)
                if still { continue }
                let twinkle = CAKeyframeAnimation(keyPath: "opacity")
                twinkle.values = [0, 1, 0.15, 0]
                twinkle.keyTimes = [0, 0.35, 0.7, 1]
                repeatForever(twinkle, seconds: g.period, phase: g.phase)
                star.add(twinkle, forKey: "twinkle")
                let swell = CAKeyframeAnimation(keyPath: "transform.scale")
                swell.values = [0.4, 1, 0.55, 0.4]
                swell.keyTimes = twinkle.keyTimes
                repeatForever(swell, seconds: g.period, phase: g.phase)
                star.add(swell, forKey: "swell")
                if g.alpha == Glint.deep {  // those in the deep rise slowly
                    let rise = CABasicAnimation(keyPath: "position.y")
                    rise.byValue = up ? 6 : -6
                    repeatForever(rise, seconds: g.period, phase: g.phase)
                    star.add(rise, forKey: "rise")
                }
            }
            CATransaction.commit()
        }

        /// Goes on where the clock says, so a box that grows does not start it again.
        private func repeatForever(_ a: CAAnimation, seconds: Double, phase: Double, back: Bool = false) {
            a.duration = seconds
            a.autoreverses = back
            a.repeatCount = .infinity
            a.timeOffset = (CACurrentMediaTime() + phase).truncatingRemainder(dividingBy: back ? 2 * seconds : seconds)
            if back { a.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut) }
            a.preferredFrameRateRange = CAFrameRateRange(minimum: 8, maximum: 15, preferred: 12)  // it is slow
        }

        /// Four points with hollow sides.
        static func star(_ r: CGFloat) -> CGPath {
            let p = CGMutablePath(), k = r * 0.18
            p.move(to: CGPoint(x: 0, y: -r))
            for (tip, bend) in [(CGPoint(x: r, y: 0), CGPoint(x: k, y: -k)), (CGPoint(x: 0, y: r), CGPoint(x: k, y: k)),
                                (CGPoint(x: -r, y: 0), CGPoint(x: -k, y: k)), (CGPoint(x: 0, y: -r), CGPoint(x: -k, y: -k))] {
                p.addQuadCurve(to: tip, control: bend)
            }
            p.closeSubpath()
            return p
        }
    }
}
