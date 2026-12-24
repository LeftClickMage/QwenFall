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

    /// A video's bar in a web page, for where it is: "119 of 634", in seconds. No other slider is listed.
    static func isSeekBar(role: String, name: String) -> Bool { role == "AXSlider" && name.lowercased().hasPrefix("seek") }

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
        let (name, found) = collect(of: a, mapping: mapping, limit: limit, maxNodes: maxNodes, minimized: false)
        return (name, found.map(\.1))
    }

    /// The app, unless it hangs: then nothing of it is read. Each call to such an app took 6 s, one after the other,
    /// and what was asked next waited behind them.
    static func awake(_ a: NSRunningApplication?, within seconds: Double) -> NSRunningApplication? {
        guard let a, AXNode.answers(pid: a.processIdentifier, within: seconds) else { return nil }
        return a
    }

    /// Of an app's windows, those that are not minimized (`minimized`: what each says of itself). A window in the Dock
    /// still names the places it had, and a click there lands in whatever is on the screen now.
    static func onDesk(_ minimized: [Bool]) -> [Int] { minimized.indices.filter { !minimized[$0] } }

    /// The part of an element that its window can show; nil when none of it is. A page goes on below its window, and
    /// Accessibility gives places there too. 23 December: a click on one, under a window that ended above the bottom of
    /// the screen, went to the app behind it. `pane` nil: an open menu or popover may reach out of its window.
    static func within(_ frame: CGRect, pane: CGRect?) -> CGRect? {
        guard let pane, pane.width > 1, pane.height > 1 else { return frame }
        guard frame.minX < pane.maxX - 1, frame.minY < pane.maxY - 1, frame.maxX > pane.minX + 1, frame.maxY > pane.minY + 1 else { return nil }
        return CGRect(x: frame.minX, y: frame.minY, width: min(frame.maxX, pane.maxX) - frame.minX, height: min(frame.maxY, pane.maxY) - frame.minY)
    }

    /// How many of `limit` elements may be plain texts, for each window: three
    /// quarters, shared, and never fewer than 40.
    static func textLimit(limit: Int, windows: Int) -> Int {
        max(40, limit * 3 / 4 / max(1, windows))
    }

    /// The order in which windows are read, and how many of them the user sees:
    /// those on the screen from front to back, then those not on it (minimized,
    /// on another Space), then those that others cover. `frames`: the windows as
    /// Accessibility lists them; `onScreen`: the window server's list, front first.
    /// 22 December: with six Safari windows the backmost was read first, and
    /// the list was full before it came to the exam in front.
    static func readingOrder(_ frames: [CGRect?], onScreen: [CGRect]) -> (order: [Int], seen: Int) {
        func same(_ a: CGRect, _ b: CGRect) -> Bool {
            abs(a.minX - b.minX) <= 2 && abs(a.minY - b.minY) <= 2 && abs(a.width - b.width) <= 2 && abs(a.height - b.height) <= 2
        }
        // Some of it shows: 3 of 12 x 12 points or more under no window in front.
        func shows(_ k: Int) -> Bool {
            let r = onScreen[k]
            var free = 0
            for i in 0..<12 {
                for j in 0..<12 {
                    let p = CGPoint(x: r.minX + r.width * (Double(i) + 0.5) / 12, y: r.minY + r.height * (Double(j) + 0.5) / 12)
                    if !onScreen[..<k].contains(where: { $0.contains(p) }) { free += 1 }
                }
            }
            return free >= 3
        }
        var seen: [(place: Int, window: Int)] = [], elsewhere: [Int] = [], covered: [Int] = [], taken = Set<Int>()
        for (i, frame) in frames.enumerated() {
            guard let frame, let k = onScreen.indices.first(where: { !taken.contains($0) && same(onScreen[$0], frame) }) else {
                elsewhere.append(i)
                continue
            }
            taken.insert(k)
            if shows(k) { seen.append((k, i)) } else { covered.append(i) }
        }
        return (seen.sorted { $0.place < $1.place }.map(\.window) + elsewhere + covered, seen.count)
    }

    /// The title of the app's front window; nil when it has none. In Messages
    /// it is the name of the conversation that is open.
    static func frontTitle(of a: NSRunningApplication?) -> String? {
        guard let a else { return nil }
        let root = AXNode.application(pid: a.processIdentifier)
        for name in [kAXFocusedWindowAttribute, kAXMainWindowAttribute] {
            // A list of results that has the focus is a window without a title.
            if let title = root.node(name)?.title, !title.isEmpty { return String(title.prefix(ElementContext.nameLimit)) }
        }
        return nil
    }

    /// The walk behind `elements` and the element table (`ElementReader`):
    /// each listed element with its AX handle.
    /// `minimized`: also the windows in the Dock; the element table keeps them, as its elements can be pressed without a
    /// place on the screen. Stops after `seconds`, for an app that hangs on the way.
    static func collect(of a: NSRunningApplication?, mapping: Mapping?, limit: Int, maxNodes: Int, minimized: Bool = true,
                        seconds: Double = 5) -> (String?, [(AXNode, AXElementInfo)]) {
        guard let a, let m = mapping else { return (nil, []) }
        let root = AXNode.application(pid: a.processIdentifier)
        var out: [(AXNode, AXElementInfo)] = []
        let until = Date().addingTimeInterval(seconds)
        var all = root.allWindows
        if !minimized { all = onDesk(all.map { ($0.attr(kAXMinimizedAttribute) as? Bool) == true }).map { all[$0] } }
        let (listed, inSight) = readingOrder(all.map(\.frame), onScreen: all.count < 2 ? [] : ScreenCapturer.windowBounds(pid: a.processIdentifier).map {
            CGRect(x: $0.x, y: $0.y, width: $0.w, height: $0.h)
        })
        // A window that nobody can see (behind another, minimized, on another Space) is not read: what is in it has
        // places on the screen too. 23 December: of five browser windows at one spot, videos of the backmost were
        // taken for those of the front one. Only real windows: a small panel may be missing in the server's list.
        let order = inSight == 0 ? listed : listed.enumerated().filter { $0.offset < inSight || all[$0.element].subrole != kAXStandardWindowSubrole }.map(\.element)
        let windows = order.map { all[$0] }
        // Open menus, popovers, sheets and dialogs are walked first, so the
        // node and element caps never cut them for controls behind them.
        // Only this app's tree: the same root, the same secure-field rule.
        let transient = transientRoots(root, windows: windows)
        // Each node with the nearest named ancestor and the dialog text it
        // inherits (ElementContext), for the brain's safety gate, and the
        // open container it sits in (`layer`).
        // Then: true only for an open container's own entry; and whether the
        // row, cell or tab it sits in is the selected one.
        // Last: the frame of the window it is in; none for an open container.
        var stack: [(AXNode, String, String, String?, Bool, Bool, CGRect?)] = windows.reversed().map { ($0, "", "", nil, false, false, $0.frame) }
        // An open container starts with the dialog text of the dialog it sits
        // in (a popover in a "Delete account?" dialog window), as it would
        // have had walked from its window: the gate reads it.
        stack += transient.reversed().map { ($0.node, "", ElementContext.inheritedDialogText($0.node), $0.layer, true, false, nil) }
        var seen = 0
        var raised = RaisedText()
        // Zen lists one page of a split view; the others are added here, each as if it were a window.
        let splits = order.prefix(max(1, inSight)).compactMap { SplitPages.of(all[$0], in: root) }
        // Plain texts are listed up to a share of `limit` for each window, so
        // that controls always have room. 21 December, an exam full of
        // formulas (each sign a text of its own) beside a long chat: the
        // page's Submit was not in the list, and was looked for in a picture.
        let textShare = textLimit(limit: limit, windows: (inSight > 0 ? inSight : windows.count) + splits.map { $0.pages.count - 1 }.reduce(0, +))
        var texts = 0
        while let (n, ancestor, dialog, inherited, isRoot, inSelected, window) = stack.popLast(), seen < maxNodes, out.count < limit, Date() < until {
            seen += 1
            if ancestor.isEmpty, windows.contains(where: { CFEqual($0.element, n.element) }) { texts = 0 }  // the next window
            if splits.contains(where: { $0.pages.contains { CFEqual($0.element, n.element) } }) { texts = 0 }  // or half of one
            // An open container is walked once, from its own entry: not again
            // from its window, nor from a dialog window it sits in (a popover
            // or sheet inside a dialog).
            if !isRoot, transient.contains(where: { CFEqual($0.node.element, n.element) }) { continue }
            let facts = n.facts
            let role = facts.role, subrole = facts.subrole
            if isSecure(role: role, subrole: subrole) { continue }  // and nothing under it
            let layer = ElementContext.layer(role: role, subrole: subrole) ?? inherited
            let pane = layer == nil ? window : nil
            var title = facts.title
            let label = facts.label
            let selected = facts.selected && selectable.contains(role) || inSelected
            // A selected row has no name of its own: the first text in it, so a
            // click beside that text is known to have arrived too.
            if role == "AXRow", facts.selected, title.isEmpty, label.isEmpty {
                title = String((n.first(maxNodes: 12) { $0.role == "AXStaticText" && $0.value?.isEmpty == false }?.value ?? "").prefix(120))
            }
            let seekBar = isSeekBar(role: role, name: title.isEmpty ? label : title)
            if roles.contains(role) || seekBar, role != "AXStaticText" || texts < textShare, let whole = facts.frame,
               let f = within(whole, pane: pane), f.width > 1, f.height > 1,
               let p0 = m.toShot(f.minX, f.minY), let p1 = m.toShot(min(f.maxX, m.display.x + m.display.widthPt - 0.5),
                                                                     min(f.maxY, m.display.y + m.display.heightPt - 0.5))
            {
                let id = facts.identifier, placeholder = facts.placeholder
                let help = String(facts.help.prefix(ElementContext.nameLimit))
                var value = n.value ?? ""
                if role == "AXStaticText" { value = raised.written(value, of: n) }
                if role == "AXRadioButton" || role == "AXCheckBox" { title = raised.written(title, of: n) }
                if seekBar { value = "\(value) of \(n.string(kAXMaxValueAttribute) ?? "")" }
                value = String(value.prefix(120))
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
                let children = splits.first { CFEqual($0.container.element, n.element) }?.pages ?? facts.children
                stack.append(contentsOf: children.reversed().map { ($0, childAncestor, childDialog, layer, false, selected, pane) })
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
    static func page(of a: NSRunningApplication?, tries: Int = 3, seconds: Double = 2) -> String? {
        let until = Date().addingTimeInterval(seconds)
        for i in 0..<tries where Date() < until {
            if i > 0 { usleep(80_000) }
            if let found = pageNow(of: a, until: until) { return found.url }
        }
        return nil
    }

    /// The first web area of the front window; nil when there is none (yet).
    private static func pageNow(of a: NSRunningApplication?, until: Date, maxNodes: Int = 600) -> AXNode.Facts? {
        guard let a else { return nil }
        let root = AXNode.application(pid: a.processIdentifier)
        guard let window = root.node(kAXFocusedWindowAttribute) ?? root.node(kAXMainWindowAttribute) ?? root.allWindows.first else { return nil }
        var queue = [SplitPages.of(window, in: root)?.pages.first ?? window], next = 0
        while next < queue.count, next < maxNodes, Date() < until {
            let facts = queue[next].facts
            next += 1
            if facts.role == "AXWebArea" { return facts }
            if !isSecure(role: facts.role, subrole: facts.subrole) { queue += facts.children }
        }
        return nil
    }

    /// All text of the app's front window in reading order, also what is
    /// scrolled away, and the names of its buttons: the transcript of a video
    /// is a long list in a small panel. Of a split view only the page that has
    /// the keys. Nothing from a password field. Stops
    /// after `seconds`, so a huge page gives what was read until then.
    static func text(of a: NSRunningApplication?, seconds: Double = 6, maxNodes: Int = 40_000, maxChars: Int = 400_000) -> (texts: [String], buttons: [String]) {
        guard let a else { return ([], []) }
        let root = AXNode.application(pid: a.processIdentifier)
        guard let window = root.node(kAXFocusedWindowAttribute) ?? root.node(kAXMainWindowAttribute) ?? root.allWindows.first else { return ([], []) }
        let buttonRoles: Set<String> = ["AXButton", "AXMenuItem", "AXPopUpButton", "AXCheckBox", "AXRadioButton"]
        let until = Date().addingTimeInterval(seconds)
        var texts: [String] = [], buttons: [String] = [], chars = 0, seen = 0
        var raised = RaisedText()
        // The last text under a button without a name of its own belongs to that button.
        var stack: [(node: AXNode, button: Int?)] = [(SplitPages.of(window, in: root)?.pages.first ?? window, nil)]
        while let (n, button) = stack.popLast(), seen < maxNodes, chars < maxChars, Date() < until {
            seen += 1
            let facts = n.facts
            if isSecure(role: facts.role, subrole: facts.subrole) { continue }
            if facts.role == "AXStaticText" {
                let own = String(raised.written(n.value ?? facts.title, of: n).prefix(2000))
                guard !own.isEmpty else { continue }
                chars += own.count
                if let button { buttons[button] += buttons[button].isEmpty ? own : " " + own } else { texts.append(own) }
                continue
            }
            if AXNode.textRoles.contains(facts.role) { continue }  // what the user typed
            var inside = button
            if button == nil, buttonRoles.contains(facts.role) {
                var name = String((facts.title.isEmpty ? facts.label : facts.title).prefix(2000))
                if facts.role == "AXRadioButton" || facts.role == "AXCheckBox" { name = raised.written(name, of: n) }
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
    /// frame shows nothing outside them. With `split`, the pages of a split view
    /// count as windows, the one with the keys first; not for that check, as a
    /// frame also shows what is around them.
    public static func windowRects(of a: NSRunningApplication?, mapping: Mapping?, split: Bool = false) -> [[Int]] {
        guard let a, let m = mapping else { return [] }
        var windows = ScreenCapturer.windowBounds(pid: a.processIdentifier)
        if split {
            let root = AXNode.application(pid: a.processIdentifier)
            if let front = root.node(kAXFocusedWindowAttribute), let f = front.frame, let pages = SplitPages.of(front, in: root)?.pages.compactMap(\.frame),
               let i = windows.firstIndex(where: { abs($0.x - f.minX) <= 2 && abs($0.y - f.minY) <= 2 && abs($0.w - f.width) <= 2 && abs($0.h - f.height) <= 2 }) {
                windows.replaceSubrange(i...i, with: pages.map { (x: Double($0.minX), y: Double($0.minY), w: Double($0.width), h: Double($0.height)) })
            }
        }
        return CaptureSource.maskRects(windows: windows, mapping: m)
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
