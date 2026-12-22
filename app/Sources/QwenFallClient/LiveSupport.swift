import AVFoundation
import AppKit
import QwenFallCore

extension AXNode: ContextNode {}

/// Answers `ax.query`: the actionable elements of the target app (or, only
/// in a session without a target, the frontmost app) with their frames in
/// screenshot pixels. The brain matches spoken targets ("the search field",
/// "the second result") against these before it pays for a grounding model.
public enum AXSearch {
    static let roles: Set<String> = AXNode.textRoles.union(AXNode.pressRoles).union([
        "AXStaticText", "AXCell", "AXRow", "AXImage", "AXLink", "AXDisclosureTriangle", number,
    ])

    /// A box for a number in a web page: a year, the month of a start date.
    static let number = "AXIncrementor"

    /// A box to type in is listed without any name too: many forms print its
    /// label beside it and do not tie the two together.
    static func listsNameless(_ role: String) -> Bool { AXNode.textRoles.contains(role) || role == number }

    /// Roles whose "selected" means that a click on them arrived: a folder in a
    /// sidebar, a row, a tab. Not a menu item, which is selected by pointing.
    static let selectable: Set<String> = ["AXRow", "AXCell", "AXRadioButton", "AXTab"]

    /// The app AX may read. With a target set, only that target: the process
    /// instance the capture is bound to (pid plus start time) when there is
    /// one, else the target by name, bundle id or pid; nil when it is not
    /// running. Never another app then, not even the frontmost one. Only a
    /// session without a target falls back to the frontmost app.
    public static func app(target: String?, bound: ProcessIdentity? = nil) -> NSRunningApplication? {
        if let t = target {
            if let b = bound {
                guard ProcessIdentity.stillBound(b, current: ProcessIdentity.of(b.pid)) else { return nil }
                return NSRunningApplication(processIdentifier: b.pid)
            }
            return ScreenCapturer.targetProcess(t)
        }
        let own = ProcessInfo.processInfo.processIdentifier
        if let f = Apps.frontmost, f.processIdentifier != own { return f }
        return nil
    }

    /// Password fields (NSSecureTextField reports role AXTextField with
    /// subrole AXSecureTextField) are never listed, so their values never leave.
    public static func isSecure(role: String, subrole: String) -> Bool {
        ElementContext.isSecure(role: role, subrole: subrole)
    }

    public static func elements(of a: NSRunningApplication?, mapping: Mapping?, limit: Int = 400, maxNodes: Int = 4000) -> (String?, [AXElementInfo]) {
        let (name, found) = collect(of: a, mapping: mapping, limit: limit, maxNodes: maxNodes)
        return (name, found.map(\.1))
    }

    /// How many of `limit` elements may be plain texts, for each window: three
    /// quarters, shared, and never fewer than 40.
    static func textLimit(limit: Int, windows: Int) -> Int {
        max(40, limit * 3 / 4 / max(1, windows))
    }

    /// The walk behind `elements` and the element table (`ElementReader`):
    /// each listed element with its AX handle.
    static func collect(of a: NSRunningApplication?, mapping: Mapping?, limit: Int, maxNodes: Int) -> (String?, [(AXNode, AXElementInfo)]) {
        guard let a, let m = mapping else { return (nil, []) }
        let root = AXNode.application(pid: a.processIdentifier)
        var out: [(AXNode, AXElementInfo)] = []
        let windows = root.allWindows
        // Open menus, popovers, sheets and dialogs are walked first, so the
        // node and element caps never cut them for controls behind them.
        // Only this app's tree: the same root, the same secure-field rule.
        let transient = transientRoots(root, windows: windows)
        // Each node with the nearest named ancestor and the dialog text it
        // inherits (ElementContext), for the brain's safety gate, and the
        // open container it sits in (`layer`).
        // Then: true only for an open container's own entry; and whether the
        // row, cell or tab it sits in is the selected one.
        var stack: [(AXNode, String, String, String?, Bool, Bool)] = windows.map { ($0, "", "", nil, false, false) }
        // An open container starts with the dialog text of the dialog it sits
        // in (a popover in a "Delete account?" dialog window), as it would
        // have had walked from its window: the gate reads it.
        stack += transient.reversed().map { ($0.node, "", ElementContext.inheritedDialogText($0.node), $0.layer, true, false) }
        var seen = 0
        // Plain texts are listed up to a share of `limit` for each window, so
        // that controls always have room. 21 December, an exam full of
        // formulas (each sign a text of its own) beside a long chat: the
        // page's Submit was not in the list, and was looked for in a picture.
        let textShare = textLimit(limit: limit, windows: windows.count)
        var texts = 0
        while let (n, ancestor, dialog, inherited, isRoot, inSelected) = stack.popLast(), seen < maxNodes, out.count < limit {
            seen += 1
            if ancestor.isEmpty, windows.contains(where: { CFEqual($0.element, n.element) }) { texts = 0 }  // the next window
            // An open container is walked once, from its own entry: not again
            // from its window, nor from a dialog window it sits in (a popover
            // or sheet inside a dialog).
            if !isRoot, transient.contains(where: { CFEqual($0.node.element, n.element) }) { continue }
            let facts = n.facts
            let role = facts.role, subrole = facts.subrole
            if isSecure(role: role, subrole: subrole) { continue }  // and nothing under it
            let layer = ElementContext.layer(role: role, subrole: subrole) ?? inherited
            var title = facts.title
            let label = facts.label
            let selected = facts.selected && selectable.contains(role) || inSelected
            // A selected row has no name of its own: the first text in it, so a
            // click beside that text is known to have arrived too.
            if role == "AXRow", facts.selected, title.isEmpty, label.isEmpty {
                title = String((n.first(maxNodes: 12) { $0.role == "AXStaticText" && $0.value?.isEmpty == false }?.value ?? "").prefix(120))
            }
            if roles.contains(role), role != "AXStaticText" || texts < textShare, let f = facts.frame, f.width > 1, f.height > 1,
               let p0 = m.toShot(f.minX, f.minY), let p1 = m.toShot(min(f.maxX, m.display.x + m.display.widthPt - 0.5),
                                                                     min(f.maxY, m.display.y + m.display.heightPt - 0.5))
            {
                let id = facts.identifier, placeholder = facts.placeholder
                let help = String(facts.help.prefix(ElementContext.nameLimit))
                let value = String((n.value ?? "").prefix(120))
                let named = !(title.isEmpty && label.isEmpty && id.isEmpty && placeholder.isEmpty && value.isEmpty)
                if named || listsNameless(role) || ElementContext.listsUnnamed(pressable: AXNode.pressRoles.contains(role), help: help, ancestor: ancestor) {
                    let unnamed = title.isEmpty && label.isEmpty && placeholder.isEmpty && help.isEmpty && id.isEmpty
                    if role == "AXStaticText" { texts += 1 }
                    out.append((n, AXElementInfo(role: role, title: title.nilIfEmpty, label: label.nilIfEmpty, placeholder: placeholder.nilIfEmpty,
                                                 id: id.nilIfEmpty, value: value.nilIfEmpty,
                                                 x: p0.x, y: p0.y, w: max(1, p1.x - p0.x), h: max(1, p1.y - p0.y),
                                                 help: help.nilIfEmpty, ancestor: unnamed ? ancestor.nilIfEmpty : nil,
                                                 dialog: dialog.nilIfEmpty, layer: layer, selected: selected ? true : nil,
                                                 url: role == "AXLink" ? facts.url : nil)))
                }
            }
            // Text fields and buttons rarely hold more actionable children.
            if !AXNode.textRoles.contains(role) {
                let own = title.isEmpty ? label : title
                let childAncestor = ElementContext.ancestor(role: role, ownName: own, inherited: ancestor)
                let childDialog = ElementContext.isDialog(role: role, subrole: subrole, title: own) ? dialogText(n, title: own) : dialog
                stack.append(contentsOf: facts.children.reversed().map { ($0, childAncestor, childDialog, layer, false, selected) })
            }
        }
        return (a.localizedName, out)
    }

    /// The address of the page in the app's front window: that of its first
    /// web area. A page inside the page (an advert) comes later, and tabs
    /// behind the open one have none.
    ///
    /// A browser lists what is in a page only after it was asked for once: the
    /// first look at a page that just opened finds none (22 December, YouTube).
    static func page(of a: NSRunningApplication?, tries: Int = 3) -> String? {
        for i in 0..<tries {
            if i > 0 { usleep(80_000) }
            if let found = pageNow(of: a) { return found.url }
        }
        return nil
    }

    /// The first web area of the front window; nil when there is none (yet).
    private static func pageNow(of a: NSRunningApplication?, maxNodes: Int = 600) -> AXNode.Facts? {
        guard let a else { return nil }
        let root = AXNode.application(pid: a.processIdentifier)
        guard let window = root.node(kAXFocusedWindowAttribute) ?? root.node(kAXMainWindowAttribute) ?? root.allWindows.first else { return nil }
        var queue = [window], next = 0
        while next < queue.count, next < maxNodes {
            let facts = queue[next].facts
            next += 1
            if facts.role == "AXWebArea" { return facts }
            if !isSecure(role: facts.role, subrole: facts.subrole) { queue += facts.children }
        }
        return nil
    }

    /// All text of the app's front window in reading order, also what is
    /// scrolled away, and the names of its buttons: the transcript of a video
    /// is a long list in a small panel. Nothing from a password field. Stops
    /// after `seconds`, so a huge page gives what was read until then.
    static func text(of a: NSRunningApplication?, seconds: Double = 6, maxNodes: Int = 40_000, maxChars: Int = 400_000) -> (texts: [String], buttons: [String]) {
        guard let a else { return ([], []) }
        let root = AXNode.application(pid: a.processIdentifier)
        guard let window = root.node(kAXFocusedWindowAttribute) ?? root.node(kAXMainWindowAttribute) ?? root.allWindows.first else { return ([], []) }
        let buttonRoles: Set<String> = ["AXButton", "AXMenuItem", "AXPopUpButton", "AXCheckBox", "AXRadioButton"]
        let until = Date().addingTimeInterval(seconds)
        var texts: [String] = [], buttons: [String] = [], chars = 0, seen = 0
        // The last text under a button without a name of its own belongs to that button.
        var stack: [(node: AXNode, button: Int?)] = [(window, nil)]
        while let (n, button) = stack.popLast(), seen < maxNodes, chars < maxChars, Date() < until {
            seen += 1
            let facts = n.facts
            if isSecure(role: facts.role, subrole: facts.subrole) { continue }
            if facts.role == "AXStaticText" {
                let own = String((n.value ?? facts.title).prefix(2000))
                guard !own.isEmpty else { continue }
                chars += own.count
                if let button { buttons[button] += buttons[button].isEmpty ? own : " " + own } else { texts.append(own) }
                continue
            }
            if AXNode.textRoles.contains(facts.role) { continue }  // what the user typed
            var inside = button
            if button == nil, buttonRoles.contains(facts.role) {
                let name = String((facts.title.isEmpty ? facts.label : facts.title).prefix(2000))
                chars += name.count
                buttons.append(name)
                if !name.isEmpty { continue }
                inside = buttons.count - 1
            }
            stack.append(contentsOf: facts.children.reversed().map { ($0, inside) })
        }
        return (texts, buttons.filter { !$0.isEmpty })
    }

    /// The app's open menus, popovers, sheets and dialogs, found cheaply
    /// (a few attribute reads, no tree walk): dialog windows, sheets and
    /// popovers directly in a window, menus and popovers hanging off the
    /// app (context and pop-up menus), the open menu of the menu bar, and
    /// the container the focused element sits in. Closed menus have no
    /// frame and are left out. Never another app: everything comes from `root`.
    static func transientRoots(_ root: AXNode, windows: [AXNode]) -> [(node: AXNode, layer: String)] {
        var out: [(node: AXNode, layer: String)] = []
        func add(_ n: AXNode) {
            guard let layer = ElementContext.layer(role: n.role, subrole: n.subrole) else { return }
            guard let f = n.frame, f.width > 1, f.height > 1 else { return }
            if out.contains(where: { CFEqual($0.node.element, n.element) }) { return }
            out.append((n, layer))
        }
        root.children.forEach(add)  // context and pop-up menus
        for w in windows {
            add(w)  // a dialog or alert window
            w.children.forEach(add)  // its sheet or popover
        }
        // An open menu bar menu hangs off its selected item.
        if let bar = root.node(kAXMenuBarAttribute) {
            for item in bar.children where (item.attr(kAXSelectedAttribute) as? Bool) == true { item.children.forEach(add) }
        }
        // Focus sits in what just opened (a menu item, a popover's field).
        var p = root.focused
        for _ in 0..<16 {
            guard let n = p else { break }
            let role = n.role
            if ElementContext.layer(role: role, subrole: n.subrole) != nil {
                add(n)
                break
            }
            if role == "AXApplication" || role == "AXWindow" { break }
            p = n.parent
        }
        return out
    }

    /// A dialog's title and the text in it (static texts, a bounded walk,
    /// never under a password field), for the gate: "Delete “Report 12”?
    /// This cannot be undone."
    static func dialogText(_ d: AXNode, title: String, maxNodes: Int = 80) -> String {
        ElementContext.dialogText(of: d, title: title, maxNodes: maxNodes)
    }

    /// The focused element of the app AX may read (`app(target:bound:)`):
    /// its role, name (title, description, placeholder, help, else its
    /// nearest named ancestor) and the dialog around it. Never a value.
    /// Call it off the main thread: an app that hangs answers late.
    public static func focus(of a: NSRunningApplication?) -> (role: String, title: String, context: String)? {
        guard let a else { return nil }
        let root = AXNode.application(pid: a.processIdentifier)
        AXUIElementSetMessagingTimeout(root.element, 0.1)
        guard let f = root.focused else { return nil }
        let role = isSecure(role: f.role, subrole: f.subrole) ? "AXSecureTextField" : f.role
        var title = ElementContext.name(title: f.title, label: f.label, placeholder: f.string("AXPlaceholderValue") ?? "",
                                        help: f.string(kAXHelpAttribute) ?? "")
        var context = ""
        var p = f.parent
        var depth = 0
        while let n = p, depth < 12, n.role != "AXApplication" {
            depth += 1
            let own = n.title.isEmpty ? n.label : n.title
            if title.isEmpty, n.role != "AXWindow", !own.isEmpty { title = String(own.prefix(ElementContext.nameLimit)) }
            if context.isEmpty, ElementContext.isDialog(role: n.role, subrole: n.subrole, title: own) {
                context = dialogText(n, title: own)
            }
            if !title.isEmpty && !context.isEmpty { break }
            p = n.parent
        }
        return (role, title, context)
    }

    /// The app's on-screen window rectangles in frame pixels (the same
    /// rectangles the capture mask keeps), so the brain can check that a
    /// frame shows nothing outside them.
    public static func windowRects(of a: NSRunningApplication?, mapping: Mapping?) -> [[Int]] {
        guard let a, let m = mapping else { return [] }
        return CaptureSource.maskRects(windows: ScreenCapturer.windowBounds(pid: a.processIdentifier), mapping: m)
    }
}

extension String {
    var nilIfEmpty: String? { isEmpty ? nil : self }
}

/// Plays the live agent's voice (PCM16 24 kHz mono chunks) as it streams in.
public final class VoicePlayer {
    let engine = AVAudioEngine()
    let node = AVAudioPlayerNode()
    let format = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: 24_000, channels: 1, interleaved: false)!
    var started = false
    public var onLevel: ((Double) -> Void)?

    public init() {}

    public func play(_ pcm: Data) {
        let n = pcm.count / 2
        guard n > 0, let buf = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: AVAudioFrameCount(n)) else { return }
        buf.frameLength = AVAudioFrameCount(n)
        var samples = [Int16](repeating: 0, count: n)
        _ = samples.withUnsafeMutableBytes { pcm.copyBytes(to: $0) }
        let dst = buf.floatChannelData![0]
        for i in 0..<n { dst[i] = Float(Int16(littleEndian: samples[i])) / 32768 }
        onLevel?(AudioLevel.level(samples))
        if !started {
            engine.attach(node)
            engine.connect(node, to: engine.mainMixerNode, format: format)
            do { try engine.start() } catch { return }
            node.play()
            started = true
        }
        node.scheduleBuffer(buf)
    }

    /// Barge-in: drop whatever is still queued.
    public func flush() {
        guard started else { return }
        node.stop()
        node.play()
    }

    public func stop() {
        guard started else { return }
        node.stop()
        engine.stop()
        started = false
    }
}
