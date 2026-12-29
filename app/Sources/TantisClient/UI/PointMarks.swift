import AppKit
import SwiftUI
import TantisCore

/// The ring around a thing that was asked for, with its name. A window of its own for each, click-through and never in a
/// picture of the screen: it shows also when "Show drawings" is off, as the user asked to be shown, and goes after a few
/// seconds or at the next click. Nothing is pressed.
public final class PointMarks {
    var panels: [NSPanel] = []
    var monitor: Any?
    var expiry: DispatchWorkItem?
    var id = ""
    var watching = false
    /// A click of the user while marks show, or while a step is being watched for.
    public var onClick: ((String, CGPoint) -> Void)?

    /// For the demo only: let a screenshot see the marks.
    public var visibleToCapture = ProcessInfo.processInfo.environment["TANTIS_POINT_CAPTURE"] == "1"

    public init() {}

    public var showing: Bool { !panels.isEmpty }

    public func show(_ s: PointShow) {
        clear()
        id = s.id
        watching = s.watch == true
        if s.marks.isEmpty && !watching { return }
        let displays = Displays.all()
        let mainH = CGDisplayBounds(CGMainDisplayID()).height
        for mark in s.marks.prefix(4) {
            let target = CGRect(x: mark.x, y: mark.y, width: mark.w, height: mark.h)
            guard let d = OverlayGeometry.display(for: CGPoint(x: target.midX, y: target.midY), in: displays) else { continue }
            let panel = PointPanel(mark: mark, screen: OverlayGeometry.frame(of: d), mainHeight: mainH)
            if visibleToCapture { panel.sharingType = .readOnly }
            panel.orderFrontRegardless()
            panels.append(panel)
        }
        if monitor == nil {
            monitor = NSEvent.addGlobalMonitorForEvents(matching: [.leftMouseDown, .rightMouseDown]) { [weak self] _ in
                self?.clicked(at: Displays.pointer)
            }
        }
        let work = DispatchWorkItem { [weak self] in self?.hide() }
        expiry = work
        DispatchQueue.main.asyncAfter(deadline: .now() + min(max(s.seconds ?? 8, 1), 60), execute: work)
    }

    func clicked(at p: CGPoint) {
        let was = id
        hide()
        onClick?(was, p)
        if !watching { stopHearing() }
    }

    /// The rings go; a watch for clicks goes on.
    func hide() {
        expiry?.cancel()
        expiry = nil
        // A short fade out; the window is gone from the list at once, so the next show does not stack on it.
        for panel in panels {
            NSAnimationContext.runAnimationGroup({ $0.duration = Theme.Duration.fast; panel.animator().alphaValue = 0 }) { panel.orderOut(nil) }
        }
        panels = []
        if !watching { stopHearing() }
    }

    func stopHearing() {
        if let monitor { NSEvent.removeMonitor(monitor) }
        monitor = nil
    }

    /// Everything goes: Esc, a new request, the end of the session.
    public func clear() {
        watching = false
        hide()
        stopHearing()
    }
}

final class PointPanel: NSPanel {
    init(mark: PointMark, screen: CGRect, mainHeight: Double) {
        let ring = PointGeometry.ring(CGRect(x: mark.x, y: mark.y, width: mark.w, height: mark.h))
        let label = mark.label ?? ""
        let font = NSFont.systemFont(ofSize: 13, weight: .semibold)  // as Theme.Typography.headline
        let text = label.isEmpty ? CGSize.zero : (label as NSString).size(withAttributes: [.font: font])
        let tag = label.isEmpty ? CGRect.null : PointGeometry.label(CGSize(width: ceil(text.width) + 37, height: 28), for: ring, on: screen)
        let area = (label.isEmpty ? ring : ring.union(tag)).insetBy(dx: -18, dy: -18).integral  // room for the shadow and the way in
        let origin = CGRect(x: area.minX, y: mainHeight - area.maxY, width: area.width, height: area.height)
        super.init(contentRect: origin, styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        level = NSWindow.Level(rawValue: NSWindow.Level.screenSaver.rawValue - 1)
        isOpaque = false
        backgroundColor = .clear
        hasShadow = false
        ignoresMouseEvents = true
        isReleasedWhenClosed = false
        hidesOnDeactivate = false
        sharingType = .none  // the next look reads the app's windows, not our label
        collectionBehavior = [.canJoinAllSpaces, .stationary, .fullScreenAuxiliary, .ignoresCycle]
        contentView = NSHostingView(rootView: PointMarkView(ring: ring.offsetBy(dx: -area.minX, dy: -area.minY),
                                                            tag: label.isEmpty ? nil : tag.offsetBy(dx: -area.minX, dy: -area.minY),
                                                            label: label))
    }

    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

/// The ring is the blue of the companion with a line of light around it and a dark edge outside that, so that it reads on
/// a white page and on a dark timeline alike; the name sits on the same clear glass as the other labels on screen. It
/// closes in on the thing once, calmly; with Reduce Motion it only fades in.
struct PointMarkView: View {
    let ring: CGRect
    let tag: CGRect?
    let label: String
    @ViewState private var there = false

    var body: some View {
        let shape = RoundedRectangle(cornerRadius: min(min(ring.width, ring.height) / 2.4, 14), style: .continuous)
        let still = Theme.Motion.reduce
        ZStack(alignment: .topLeading) {
            ZStack {
                shape.fill(Theme.Palette.canopyHi.opacity(0.10))
                shape.stroke(Color.black.opacity(0.28), lineWidth: 6.5)
                shape.stroke(Color.white, lineWidth: 5)
                shape.stroke(LinearGradient(colors: [Theme.Palette.canopyHi, Theme.Palette.canopyDeep], startPoint: .topLeading, endPoint: .bottomTrailing), lineWidth: 3)
            }
            .compositingGroup()
            .shadow(color: Theme.Palette.canopy.opacity(0.55), radius: 7)
            .frame(width: ring.width, height: ring.height)
            .scaleEffect(there || still ? 1 : min(1.45, 1 + 22 / max(ring.width, ring.height)))
            .offset(x: ring.minX, y: ring.minY)
            if let tag {
                HStack(spacing: 7) {
                    Circle().fill(Theme.Palette.canopy).frame(width: 8, height: 8)
                    Text(label).font(Theme.Typography.headline).lineLimit(1).fixedSize()
                }
                .frame(width: tag.width, height: tag.height)
                .background(Capsule().fill(Theme.Palette.surface.opacity(0.55)))  // a name must read over a white page in dark mode too
                .modifier(Glass(shape: Capsule()))
                .offset(x: tag.minX, y: tag.minY + (there || still ? 0 : 3))
            }
        }
        .opacity(there ? 1 : 0)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .onAppear { withAnimation(still ? .easeOut(duration: Theme.Duration.base) : Theme.Motion.soft) { there = true } }
    }
}
