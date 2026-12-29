import AppKit
import Combine
import SwiftUI

/// Transparent panel covering one screen at screen-saver level. Click-through
/// everywhere except over a pill (stop, cancel, now): `OverlayController`
/// turns mouse events on only while the pointer is over one. Never activates
/// Tantis. `sharingType = .none` keeps it out of ScreenCaptureKit unless the
/// user lets the model see Tantis.
final class OverlayPanel: NSPanel {
    let displayID: CGDirectDisplayID

    init(screen: NSScreen, displayID: CGDirectDisplayID) {
        self.displayID = displayID
        super.init(contentRect: screen.frame, styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        level = .screenSaver
        isOpaque = false
        backgroundColor = .clear
        hasShadow = false
        ignoresMouseEvents = true
        isReleasedWhenClosed = false
        hidesOnDeactivate = false
        becomesKeyOnlyIfNeeded = true
        collectionBehavior = [.canJoinAllSpaces, .stationary, .fullScreenAuxiliary, .ignoresCycle]
        sharingType = .none
        setFrame(screen.frame, display: false)
    }
    /// Drive mode lets clicks through this window only while it ignores mouse events.
    override var ignoresMouseEvents: Bool {
        didSet { OwnWindows.set(windowNumber, ignoresMouseEvents: ignoresMouseEvents) }
    }
    override var canBecomeKey: Bool { true }  // Return / Esc on the confirmation pill
    override var canBecomeMain: Bool { false }
}

struct PillFrameKey: PreferenceKey {
    static var defaultValue: CGRect = .null
    static func reduce(value: inout CGRect, nextValue: () -> CGRect) {
        let n = nextValue()
        if !n.isNull { value = n }
    }
}

/// Where the corner box is, also when it takes no clicks.
struct BoxFrameKey: PreferenceKey {
    static var defaultValue: CGRect = .null
    static func reduce(value: inout CGRect, nextValue: () -> CGRect) {
        let n = nextValue()
        if !n.isNull { value = n }
    }
}

/// Everything drawn on one screen: ink, trail, ripple, buddy, bubble, pill.
struct OverlayRootView: View {
    @ObservedObject var model: BuddyModel
    /// Quartz origin of this screen (global points, top-left).
    let origin: CGPoint
    let size: CGSize
    /// Where the chat box sits, from this screen's top right corner (clear of
    /// the menu bar and the Dock); nil on every screen but the main one.
    var chatBoxInset: CGSize?
    /// Ink, the dots to a target and the ring at a click.
    var marks = true

    var isMain: Bool { chatBoxInset != nil }

    /// Tantis itself stays on the main screen: while the pointer is on another
    /// one, the companion waits at the nearest edge, with room for its words.
    static func companion(_ tip: CGPoint, on size: CGSize) -> CGPoint {
        let screen = CGRect(origin: .zero, size: size)
        if screen.insetBy(dx: -60, dy: -60).contains(tip) { return tip }
        let r = screen.insetBy(dx: min(160, size.width / 2), dy: min(90, size.height / 2))
        return CGPoint(x: min(max(tip.x, r.minX), r.maxX), y: min(max(tip.y, r.minY), r.maxY))
    }

    func local(_ p: CGPoint) -> CGPoint { CGPoint(x: p.x - origin.x, y: p.y - origin.y) }

    var body: some View {
        let pose = model.pose
        let tip = Self.companion(local(pose.tip), on: size)
        let center = CGPoint(x: tip.x + Theme.Buddy.tipToCenter.width, y: tip.y + Theme.Buddy.tipToCenter.height)
        ZStack(alignment: .topLeading) {
            Color.clear
            if marks && !model.ink.isEmpty { InkLayer(inks: model.ink, origin: origin, time: pose.time) }
            if marks && model.showsTrail && !pose.trail.isEmpty && !Theme.Motion.reduce {
                Canvas { ctx, _ in
                    for d in pose.trail {
                        let p = local(d.point)
                        let dot = Path(ellipseIn: CGRect(x: p.x - d.size / 2, y: p.y - d.size / 2, width: d.size, height: d.size))
                        if model.autopilot {  // a light edge, so navy shows on dark windows too
                            ctx.stroke(dot, with: .color(.white.opacity(0.7 * d.alpha)), lineWidth: 1.5)
                        }
                        ctx.fill(dot, with: .color((model.autopilot ? Theme.Palette.navy : Theme.Palette.mark).opacity(d.alpha)))
                    }
                }
                .allowsHitTesting(false)
            }
            if marks, let r = model.ripple {
                let k = max(0, (pose.time - r.time) / 0.6)
                Circle().stroke(model.autopilot ? Theme.Palette.navy : Theme.Palette.mark, lineWidth: model.autopilot ? 3 : 2)
                    .shadow(color: model.autopilot ? .white.opacity(0.9) : .black.opacity(0.5), radius: 1.5)
                    .frame(width: 26, height: 26)
                    .scaleEffect(0.4 + 1.2 * k)
                    .opacity(max(0, 0.7 * (1 - k)))
                    .position(local(r.point))
                    .allowsHitTesting(false)
            }
            if model.visible && isMain {
                BuddyView(state: model.state, micLevel: model.micLevel, time: pose.time, breath: pose.breath,
                          burst: model.burstStart.map { pose.time - $0 })
                    .scaleEffect(pose.scale, anchor: UnitPoint(x: 16 / 28, y: 16 / 28))
                    .rotationEffect(.degrees(pose.tilt), anchor: UnitPoint(x: 16 / 28, y: 16 / 28))
                    .position(x: tip.x - 3 + 14 + pose.shake, y: tip.y - 3 + 14)
                    .allowsHitTesting(false)
                if let b = model.bubble, !b.written {  // that one stands in the corner box
                    let flip = center.x + 24 + 240 > size.width
                    let w: CGFloat = 264, h: CGFloat = 140
                    // Tail tip sits 16 pt from the body centre (bubble edge 24 pt).
                    let x = flip ? center.x - 16 - w / 2 : center.x + 16 + w / 2
                    SpeechBubble(bubble: b, time: pose.time, tailOnLeft: !flip)
                        .frame(width: w, height: h, alignment: flip ? .trailing : .leading)
                        .position(x: x, y: center.y)
                        .allowsHitTesting(false)
                }
                // Pill: centred on the body centre, its centre 22 pt + half height below it.
                PillContent(model: model, time: pose.time)
                    .background(GeometryReader { g in
                        Color.clear.preference(key: PillFrameKey.self, value: g.frame(in: .named("overlay")))
                    })
                    .frame(width: 600, height: 60)
                    .position(x: center.x, y: center.y + Theme.Buddy.pillGap + 15)
            }
            if let inset = chatBoxInset {
                ChatBoxCorner(model: model, time: pose.time, inset: inset).equatable()
            }
        }
        .coordinateSpace(name: "overlay")
        .frame(width: size.width, height: size.height)
        .onPreferenceChange(PillFrameKey.self) { r in
            model.pillRect = r.isNull ? nil : r.offsetBy(dx: origin.x, dy: origin.y)
        }
        .onPreferenceChange(BoxFrameKey.self) { r in
            if isMain { model.boxRect = r.isNull ? nil : r.offsetBy(dx: origin.x, dy: origin.y) }
        }
        .accessibilityHidden(model.confirm == nil && model.asking == nil)
    }
}

/// All ink on one screen, drawn in one canvas. Shapes are clipped to their
/// `clip` rects (the target app's windows); labels are not, so a label next
/// to a window edge stays readable.
struct InkLayer: View {
    let inks: [BuddyModel.Ink]
    let origin: CGPoint
    let time: Double

    var body: some View {
        GeometryReader { g in
            ZStack(alignment: .topLeading) {
                shapes
                ForEach(inks.filter { $0.shape == "label" && $0.text?.isEmpty == false }) { ink in
                    let r = Self.label(ink.text ?? "", near: ink.rect.offsetBy(dx: -origin.x, dy: -origin.y), size: g.size)
                    GlassLabel(text: ink.text ?? "", icon: nil)
                        .frame(width: r.width, height: r.height)
                        .opacity(ink.opacity(at: time))
                        .offset(x: r.minX, y: r.minY)
                }
            }
        }
        .allowsHitTesting(false)
    }

    var shapes: some View {
        Canvas { ctx, size in
            for ink in inks where ink.shape != "label" {
                var c = ctx
                c.opacity = ink.opacity(at: time)
                c.addFilter(.shadow(color: .black.opacity(0.5), radius: 1.5))
                let r = ink.rect.offsetBy(dx: -origin.x, dy: -origin.y)
                if let clip = ink.clip {
                    var p = Path()
                    for w in clip { p.addRect(w.offsetBy(dx: -origin.x, dy: -origin.y)) }
                    c.clip(to: p)
                }
                switch ink.shape {
                case "circle":
                    c.stroke(Path(ellipseIn: r), with: .color(ink.color), lineWidth: 3)
                case "highlight":
                    let p = Path(roundedRect: r.insetBy(dx: -3, dy: -3), cornerRadius: 6)
                    c.fill(p, with: .color(ink.color.opacity(0.14)))
                    c.stroke(p, with: .color(ink.color), lineWidth: 2.5)
                case "arrow":
                    guard let e = ink.end else { continue }
                    Self.arrow(&c, from: r.origin, to: CGPoint(x: e.x - origin.x, y: e.y - origin.y), color: ink.color)
                case "text":
                    c.draw(c.resolve(Text(ink.text ?? "").font(Theme.Typography.headline).foregroundColor(ink.color)),
                           at: CGPoint(x: r.midX, y: r.midY))
                default:  // rect (inspect)
                    c.stroke(Path(roundedRect: r, cornerRadius: 6), with: .color(ink.color),
                             style: StrokeStyle(lineWidth: 2, dash: [6, 4]))
                }
            }
        }
    }

    static func arrow(_ c: inout GraphicsContext, from a: CGPoint, to b: CGPoint, color: Color) {
        let angle = atan2(b.y - a.y, b.x - a.x), head: CGFloat = 14
        var line = Path()
        line.move(to: a)
        line.addLine(to: CGPoint(x: b.x - cos(angle) * head * 0.6, y: b.y - sin(angle) * head * 0.6))
        c.stroke(line, with: .color(color), style: StrokeStyle(lineWidth: 3, lineCap: .round))
        var tip = Path()
        tip.move(to: b)
        tip.addLine(to: CGPoint(x: b.x - cos(angle - .pi / 7) * head, y: b.y - sin(angle - .pi / 7) * head))
        tip.addLine(to: CGPoint(x: b.x - cos(angle + .pi / 7) * head, y: b.y - sin(angle + .pi / 7) * head))
        tip.closeSubpath()
        c.fill(tip, with: .color(color))
    }

    /// Below the target (above it near the bottom edge), kept on screen.
    static func label(_ text: String, near r: CGRect, size: CGSize) -> CGRect {
        let b = DrawMetrics.labelRect(text, icon: nil, at: .zero).size
        let below = r.maxY + 10 + b.height < size.height
        return CGRect(x: min(max(8, r.midX - b.width / 2), size.width - b.width - 8),
                      y: below ? r.maxY + 10 : r.minY - 10 - b.height, width: b.width, height: b.height)
    }
}

/// Confirmation pill when a confirm is pending, else the label pill.
struct PillContent: View {
    @ObservedObject var model: BuddyModel
    let time: Double
    var body: some View {
        Group {
            if let c = model.confirm {
                ConfirmPill(summary: c.autopilot ? "Autopilot" : c.summary, cancel: c.autopilot ? "Stop (Delete)" : "Cancel", remaining: c.remaining(at: time), total: c.total, hovering: c.hoverStart != nil,
                            onApprove: { model.answerConfirm(true) }, onCancel: { model.answerConfirm(false) })
                    .onHover { model.hoverConfirm($0) }
            } else if model.state != .idle && !model.labelText.isEmpty {
                LabelPill(state: model.state, text: model.labelText, time: time, onStop: { model.onStop?() })
            }
        }
        .animation(Theme.Motion.snappy, value: model.state)
    }
}

/// Owns the overlay windows and steps the model at 60 Hz.
public final class OverlayController {
    public let model: BuddyModel
    /// The drawing layer: shapes, ink and the answer card (DrawOverlay.swift).
    public let drawing = DrawOverlayController()
    var panels: [OverlayPanel] = []
    var timer: Timer?
    var observer: NSObjectProtocol?
    /// Two fingers on the chat box (`BuddyModel.scrolled`).
    var swipes: Any?
    /// Steps the box while it leaves or goes back by itself.
    let frames = FrameLink()
    /// Where a box was just swiped away, and until when the rest of that
    /// scroll is kept from the window under it.
    var swept: (rect: CGRect, until: Double)?
    /// Drawings, labels and click marks (Settings > General). Off: no window
    /// stays over the screen for them. What Tantis says and asks still shows,
    /// in a window on the main screen that is there only meanwhile.
    public private(set) var marks = true
    var shown = false
    var lastNeeded: Double = 0
    private var atRest = false
    private var stepping = false
    private var changes: AnyCancellable?
    var resting = 0

    public init(model: BuddyModel = BuddyModel()) {
        self.model = model
    }

    public func setMarks(_ on: Bool) {
        guard on != marks else { return }
        marks = on
        drawing.setEnabled(on)
        if shown { rebuild() }
    }

    /// Something of Tantis's own is on screen, or is about to be.
    static func needsWindow(_ m: BuddyModel, at t: Double) -> Bool {
        m.visible || m.microphoneOpen || m.confirm != nil || m.chatBox(at: t) != nil
    }

    /// How long the window stays for the box to leave.
    static let leaving = 1.5

    public func show() {
        shown = true
        drawing.show()
        rebuild()
        startClock()
        if swipes == nil {
            swipes = NSEvent.addLocalMonitorForEvents(matching: .scrollWheel) { [weak self] e in
                guard let self, let w = e.window, self.panels.contains(where: { $0 === w }), let s = BoxScroll(e, time: e.timestamp) else { return e }
                let taken = self.model.scrolled(s)
                if self.model.swipe?.held == false, let v = w.contentView {
                    self.frames.start(in: v) { [weak self] t in self?.model.stepSwipe(frame: t) ?? false }
                }
                return taken ? nil : e
            }
        }
        if observer == nil {
            observer = NotificationCenter.default.addObserver(
                forName: NSApplication.didChangeScreenParametersNotification, object: nil, queue: .main
            ) { [weak self] _ in
                self?.drawing.rebuild()
                self?.rebuild()
            }
        }
    }

    public func hide() {
        shown = false
        timer?.invalidate()
        timer = nil
        if let swipes { NSEvent.removeMonitor(swipes) }
        swipes = nil
        frames.stop()
        panels.forEach { $0.orderOut(nil) }
        OwnWindows.setTakingClicks([])
        drawing.hide()
    }

    /// Let the model see Tantis: include the overlay in screen capture.
    public func setVisibleToCapture(_ on: Bool) {
        visibleToCapture = on
        panels.forEach { $0.sharingType = on ? .readOnly : .none }
    }

    /// True when the user lets the model see Tantis: then anything on the
    /// pill can reach the model through a frame.
    public private(set) var visibleToCapture = false

    /// Window numbers to exclude from capture by id (belt and braces).
    public var windowNumbers: [Int] { panels.map(\.windowNumber) }

    func rebuild() {
        frames.stop()  // it belongs to a window that goes; the timer takes over
        for p in panels {
            p.orderOut(nil)
            OwnWindows.set(p.windowNumber, ignoresMouseEvents: false)  // the number may go to another window of ours
        }
        lastNeeded = BuddyModel.now
        panels = NSScreen.screens.compactMap { screen in
            let id = (screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber)?.uint32Value ?? CGMainDisplayID()
            guard marks || id == CGMainDisplayID() else { return nil }  // only marks go on the other screens
            let p = OverlayPanel(screen: screen, displayID: id)
            let b = CGDisplayBounds(id)
            // The main screen's corner, whatever screen the pointer is on.
            let inset = id == CGMainDisplayID() ? Self.chatBoxInset(frame: screen.frame, visible: screen.visibleFrame) : nil
            let host = NSHostingView(rootView: OverlayRootView(model: model, origin: b.origin, size: b.size, chatBoxInset: inset, marks: marks))
            p.contentView = host
            p.sharingType = visibleToCapture ? .readOnly : .none
            p.orderFrontRegardless()
            OwnWindows.set(p.windowNumber, ignoresMouseEvents: p.ignoresMouseEvents)
            return p
        }
    }

    /// True when this step can be left out: with nothing to show ten a second are enough for the model's clocks, and the
    /// rest (pointer, clicks, drawings) has nothing to act on. Every tick asks, so what comes up is stepped at once.
    /// Without marks the window also comes and goes with what Tantis has to show.
    func rest(now t: Double = BuddyModel.now) -> Bool {
        if Self.needsWindow(model, at: t) || marks && hasMarks { lastNeeded = t }
        let needed = t - lastNeeded < Self.leaving
        for p in panels where !marks && p.isVisible != needed {
            if needed { p.orderFrontRegardless() } else { p.orderOut(nil) }
        }
        atRest = !needed && model.flight == nil && model.landing.isEmpty
        guard atRest else { resting = 0; return false }
        resting = (resting + 1) % 6
        return resting != 0
    }

    /// Something on the screen, or a click to route: the whole step is needed.
    private var hasMarks: Bool {
        !model.ink.isEmpty || model.ripple != nil || model.pillRect != nil || swept != nil || !drawing.store.items.isEmpty
    }

    /// Just inside the part of the screen the menu bar and the Dock leave free.
    static func chatBoxInset(frame: CGRect, visible: CGRect) -> CGSize {
        CGSize(width: frame.maxX - visible.maxX + Theme.Space.s16, height: frame.maxY - visible.maxY + Theme.Space.s16)
    }

    /// The label and the box catch the user's clicks, never Tantis's own. 24 December: the companion's label lay over
    /// the first line of a list that had opened under the pointer, and took the press that was meant for that line.
    static func catches(_ pill: CGRect?, pointer: CGPoint) -> Bool {
        guard let pill, pill.contains(pointer) else { return false }
        return !OwnWindows.pointerIsOurs(pointer)
    }

    /// Sixty steps a second while there is something to show.
    func startClock() {
        timer?.invalidate()
        let t = Timer(timeInterval: 1.0 / 60, repeats: true) { [weak self] _ in self?.tick() }
        RunLoop.main.add(t, forMode: .common)
        timer = t
        changes = model.objectWillChange.sink { [weak self] in self?.wake() }
    }

    /// One step, and the next one a tenth of a second later when there is nothing to show: 29 December, the timer woke the
    /// idle app sixty times a second, all day. Whatever changes in the model brings the next step forward.
    func tick() {
        stepping = true
        step()
        stepping = false
        guard atRest else { return }
        resting = 5  // the next one is a whole step
        timer?.fireDate = Date(timeIntervalSinceNow: 0.1)
    }

    private func wake() {
        guard atRest, !stepping else { return }
        atRest = false
        timer?.fireDate = Date()
    }

    /// When the next step comes, for the tests.
    var nextStep: Date? { timer?.fireDate }

    func step() {
        if rest() { return }
        let pointer = Displays.pointer
        model.advance(pointer: pointer)
        drawing.step(pointer: pointer, now: model.pose.time)
        // Clicks pass through except over a pill.
        let now = model.pose.time
        if model.swipe?.leaving == true, let r = model.pillRect { swept = (r, now + 1) }
        if let s = swept, now > s.until { swept = nil }
        let pill = (model.pillRect ?? swept?.rect)?.insetBy(dx: -2, dy: -2)
        // The pill takes clicks once the pointer reaches it, so drive mode
        // treats it as a window on top even while the panel lets clicks through.
        OwnWindows.setTakingClicks(pill.map { [$0] } ?? [])
        let overPill = Self.catches(pill, pointer: pointer)
        // An answer was typed here: the keys go back to the app in front.
        if model.asking == nil, model.confirm == nil {
            for p in panels where p.isKeyWindow {
                p.orderOut(nil)
                p.orderFrontRegardless()
            }
        }
        for p in panels where p.ignoresMouseEvents == overPill {
            p.ignoresMouseEvents = !overPill
        }
    }
}
