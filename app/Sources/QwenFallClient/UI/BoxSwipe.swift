import AppKit
import SwiftUI

/// The chat box on its way into the edge of the screen, or back to its place.
/// The words only slide. What they float in runs out like water (`EdgeWater`).
struct BoxSwipe: Equatable {
    /// How far it is to the right of its place, in points.
    var offset: CGFloat = 0
    /// Points a second.
    var velocity: CGFloat = 0
    /// The fingers are still on it.
    var held = true
    /// Let go far or fast enough: it goes on by itself.
    var leaving = false
    private var width: CGFloat = 300

    /// Past its own width: the gap to the screen's edge, a Dock there.
    static let margin: CGFloat = 160

    init(offset: CGFloat = 0, velocity: CGFloat = 0) { (self.offset, self.velocity) = (offset, velocity) }

    /// Let go: into the edge, or back.
    mutating func release(width: CGFloat) {
        held = false
        self.width = max(220, width)
        leaving = offset + 0.12 * velocity > min(140, 0.4 * width)
        // It goes on as fast as the fingers let it go, as notifications do; a
        // slow push still goes in briskly.
        if leaving { velocity = max(velocity, 1.6 * self.width) }
    }

    /// One step. False once it is back in its place.
    mutating func step(_ dt: Double) -> Bool {
        if held {
            // `velocity` is the fingers' own, from the scroll events.
        } else if leaving {
            // Never slower than it was let go: the edge only draws it in faster.
            velocity += width * 4 * dt
            offset += velocity * dt
        } else {
            let k = 260.0  // straight back, without a swing
            velocity += (-k * offset - 2 * k.squareRoot() * velocity) * dt
            offset = max(0, offset + velocity * dt)
            if offset < 0.5, abs(velocity) < 20 { (offset, velocity) = (0, 0) }
        }
        return held || leaving || offset > 0
    }
}

/// One scroll event over the chat box. `dx` is where the fingers went (right
/// is positive), whatever way "natural scrolling" turns it.
struct BoxScroll {
    enum Phase { case began, moved, ended, momentum }
    var phase: Phase
    var dx: CGFloat = 0, dy: CGFloat = 0
    var time: Double

    init(_ phase: Phase, dx: CGFloat = 0, dy: CGFloat = 0, time: Double) {
        (self.phase, self.dx, self.dy, self.time) = (phase, dx, dy, time)
    }

    /// nil for a mouse wheel: it has no fingers to follow.
    init?(_ e: NSEvent, time: Double) {
        let way: CGFloat = e.isDirectionInvertedFromDevice ? 1 : -1
        let phase: Phase
        if !e.momentumPhase.isEmpty { phase = .momentum }
        else if e.phase.contains(.began) || e.phase.contains(.mayBegin) { phase = .began }
        else if e.phase.contains(.changed) { phase = .moved }
        else if e.phase.contains(.ended) || e.phase.contains(.cancelled) { phase = .ended }
        else { return nil }
        self.init(phase, dx: way * e.scrollingDeltaX, dy: way * e.scrollingDeltaY, time: time)
    }
}

/// Calls back once for every frame of the display, with the time of that frame.
/// The overlay's own clock has 60 steps a second, which shows on a faster one.
final class FrameLink: NSObject {
    private var link: CADisplayLink?
    /// False when it is no longer needed.
    private var each: ((Double) -> Bool)?

    func start(in view: NSView, _ each: @escaping (Double) -> Bool) {
        guard link == nil else { return }
        self.each = each
        link = view.displayLink(target: self, selector: #selector(tick))
        link?.add(to: .main, forMode: .common)
    }

    func stop() {
        link?.invalidate()
        (link, each) = (nil, nil)
    }

    @objc private func tick(_ l: CADisplayLink) { if each?(l.timestamp) != true { stop() } }
}

/// Tells a swipe to the right from scrolling in a long answer. The first few
/// points decide, and then it stays that until the fingers lift.
struct BoxGesture {
    var dx: CGFloat = 0, dy: CGFloat = 0
    var swiping: Bool?
    var velocity: CGFloat = 0
    var last: Double

    mutating func move(_ s: BoxScroll) {
        dx += s.dx
        dy += s.dy
        let dt = max(1.0 / 240, s.time - last)
        velocity = 0.5 * velocity + 0.5 * s.dx / dt
        last = s.time
        if swiping == nil, hypot(dx, dy) > 4 { swiping = dx > 1.5 * abs(dy) }
    }
}

/// The box moved as it is, without a new layout.
struct Slide: GeometryEffect {
    var x: CGFloat
    func effectValue(size: CGSize) -> ProjectionTransform { ProjectionTransform(CGAffineTransform(translationX: x, y: 0)) }
}

/// How far two fingers have pushed the chat box to the right. Only the views
/// that move or bend watch it, so the box and its words are not drawn again
/// for every step of a swipe.
final class EdgeOffset: ObservableObject {
    @Published var x: CGFloat = 0
}

/// The box slides with the fingers, as it is.
struct EdgeSlide: ViewModifier {
    @ObservedObject var edge: EdgeOffset
    func body(content: Content) -> some View { content.modifier(Slide(x: edge.x).ignoredByLayout()) }
}

/// The outline of the chat box: the plain rounded box, also on its way off
/// the screen. Only where it meets the edge does it give a little, like water
/// at a wall: from the flat side it climbs the edge into the round corners,
/// and a few points past them in a hollow curve. The rest stays as it is.
struct EdgeWater: InsettableShape {
    /// How far the box is to the right of its place, and from its place to the edge.
    var offset: CGFloat = 0
    var gap: CGFloat = 16
    /// The box lies this far inside the frame: room for the water past its corners.
    var room: CGFloat = 0
    var inset: CGFloat = 0

    static let room: CGFloat = 10
    func inset(by amount: CGFloat) -> Self { var s = self; s.inset += amount; return s }

    var pushed: CGFloat { max(0, offset - gap) }
    var atRest: Bool { pushed <= 0 || Theme.Motion.reduce }

    /// How far past its corner the water climbs the edge, at most.
    static func past(_ height: CGFloat) -> CGFloat { min(7, 3 + 0.03 * height) }

    /// How far up the edge the water reaches from where the flat side ends,
    /// `pushed` points in: into the corner first, then a little past it.
    static func climb(_ pushed: CGFloat, corner: CGFloat, height: CGFloat) -> CGFloat {
        let t = min(1, pushed / 36)
        return (corner + past(height)) * t * (2 - t)
    }

    func path(in frame: CGRect) -> Path {
        let box = frame.insetBy(dx: room, dy: room), r = box.insetBy(dx: inset, dy: inset)
        let corner = max(0, min(20 - inset, r.height / 2, r.width / 2))
        guard !atRest, r.width > 0, r.height > 0 else {
            return RoundedRectangle(cornerRadius: max(0, 20 - inset), style: .continuous).path(in: r)
        }
        let wall = box.maxX + gap - offset
        guard wall > r.minX + 1 else { return Path() }
        let climb = Self.climb(pushed, corner: corner, height: box.height)
        // The flat side ends `corner` from the top; the water reaches `climb` above that.
        let topAtWall = r.minY + corner - climb, bottomAtWall = r.maxY - corner + climb
        let reach = min(wall - r.minX - corner, corner + 0.8 * max(0, climb - corner) + 4)
        // The box's own top near its right end: flat, then its corner.
        func boxTop(_ x: CGFloat) -> CGFloat {
            let from = x - (r.maxX - corner)
            guard from > 0 else { return r.minY }
            guard from < corner else { return r.midY }
            return r.minY + corner - (corner * corner - from * from).squareRoot()
        }
        func top(_ x: CGFloat) -> CGFloat {
            let d = (wall - x) / max(1, reach)  // 0 at the edge, 1 where the curve ends
            return min(boxTop(x), topAtWall + (r.minY - topAtWall) * min(1, d * (2 - d)) + max(0, d - 1) * 1000)
        }
        // Closer together near the edge, where the round end bends the most.
        let steps = 14
        func at(_ i: Int) -> CGFloat { let u = 1 - CGFloat(i) / CGFloat(steps); return wall - reach * u * u }
        return Path { p in
            p.move(to: CGPoint(x: r.minX + corner, y: r.minY))
            for i in 0...steps { p.addLine(to: CGPoint(x: at(i), y: top(at(i)))) }
            p.addLine(to: CGPoint(x: wall + 40, y: topAtWall))  // past the edge of the screen
            p.addLine(to: CGPoint(x: wall + 40, y: bottomAtWall))
            for i in stride(from: steps, through: 0, by: -1) { p.addLine(to: CGPoint(x: at(i), y: r.maxY - (top(at(i)) - r.minY))) }
            p.addLine(to: CGPoint(x: r.minX + corner, y: r.maxY))
            p.addArc(center: CGPoint(x: r.minX + corner, y: r.maxY - corner), radius: corner, startAngle: .degrees(90), endAngle: .degrees(180), clockwise: false)
            p.addLine(to: CGPoint(x: r.minX, y: r.minY + corner))
            p.addArc(center: CGPoint(x: r.minX + corner, y: r.minY + corner), radius: corner, startAngle: .degrees(180), endAngle: .degrees(270), clockwise: false)
            p.closeSubpath()
        }
    }
}

/// The skin of the box, the only part drawn again while it is swiped.
struct EdgeSkin<Inside: View>: View {
    @ObservedObject var edge: EdgeOffset
    let gap: CGFloat
    let inside: (EdgeWater, Bool) -> Inside

    var body: some View {
        // The same room at rest: when it came only at the edge it was animated
        // in, and the bubble shrank to half its height there.
        let shape = EdgeWater(offset: edge.x, gap: gap, room: EdgeWater.room)
        return inside(shape, !shape.atRest).padding(-EdgeWater.room)
    }
}
