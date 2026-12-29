import AppKit
import ApplicationServices
import ImageIO
import ScreenCaptureKit
import TantisCore

/// What can be pointed at in one app (`point.query`): the controls of its windows, the items of its menu bar, and, for an
/// app that draws its own window (Blender and DaVinci Resolve tell Accessibility almost nothing), the words that the
/// windows show. Places are global points, so that they hold on any display and at any scale. Nothing is pressed.
public enum PointLook {
    /// The app by the first of these names that runs; without names the app in front, never Tantis itself.
    public static func app(names: [String]?, own: pid_t = ProcessInfo.processInfo.processIdentifier) -> NSRunningApplication? {
        guard let names, !names.isEmpty else {
            if let f = Apps.frontmost, f.processIdentifier != own { return f }
            return nil
        }
        let running = NSWorkspace.shared.runningApplications.filter { $0.activationPolicy != .prohibited }
        for name in names {
            let q = name.lowercased()
            if let hit = running.first(where: { $0.bundleIdentifier?.lowercased() == q || $0.localizedName?.lowercased() == q }) { return hit }
        }
        return nil
    }

    struct Win {
        var id: UInt32
        var pid: pid_t
        var layer: Int
        var frame: CGRect
    }

    /// The windows on screen, front first, without the clear ones and ours.
    static func windows(excluding own: pid_t = ProcessInfo.processInfo.processIdentifier) -> [Win] {
        guard let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] else { return [] }
        return list.compactMap { w in
            guard let pid = w[kCGWindowOwnerPID as String] as? pid_t, pid != own,
                  let id = w[kCGWindowNumber as String] as? UInt32, let layer = w[kCGWindowLayer as String] as? Int,
                  ((w[kCGWindowAlpha as String] as? Double) ?? 1) > 0.05,
                  let b = w[kCGWindowBounds as String] as? NSDictionary, let r = CGRect(dictionaryRepresentation: b) else { return nil }
            return Win(id: id, pid: pid, layer: layer, frame: r)
        }
    }

    /// The app's ordinary windows and its open menus and panels (layers above), front first.
    static func own(_ pid: pid_t, in all: [Win]) -> [Win] {
        all.filter { $0.pid == pid && $0.layer >= 0 && $0.layer < 1000 && $0.frame.width >= 40 && $0.frame.height >= 20 }
    }

    /// Whether another app's ordinary window lies over this point.
    static func covered(_ p: CGPoint, pid: pid_t, in all: [Win]) -> Bool {
        for w in all where w.layer == 0 && w.frame.contains(p) { return w.pid != pid }
        return false
    }

    static let listed: Set<String> = [
        "AXButton", "AXRadioButton", "AXCheckBox", "AXMenuButton", "AXPopUpButton", "AXTab", "AXTextField", "AXTextArea",
        "AXSearchField", "AXComboBox", "AXSlider", "AXLink", "AXMenuItem", "AXDisclosureTriangle", "AXStaticText", "AXCell",
        "AXRow", "AXImage", "AXIncrementor", "AXColorWell", "AXToolbar", "AXGroup", "AXHeading", "AXOutline", "AXList",
    ]
    static let containers: Set<String> = ["AXToolbar", "AXGroup", "AXOutline", "AXList"]

    static func info(_ role: String, title: String, label: String, help: String, value: String, frame: CGRect, group: String? = nil,
                     disabled: Bool = false, layer: String? = nil, over: Bool = false, selected: Bool = false) -> AXElementInfo {
        AXElementInfo(role: role, title: String(title.prefix(120)).nilIfEmpty, label: String(label.prefix(120)).nilIfEmpty,
                      value: String(value.prefix(120)).nilIfEmpty, x: Int(frame.minX.rounded()), y: Int(frame.minY.rounded()),
                      w: max(1, Int(frame.width.rounded())), h: max(1, Int(frame.height.rounded())), enabled: disabled ? false : nil,
                      help: String(help.prefix(120)).nilIfEmpty, layer: layer, selected: selected ? true : nil, group: group,
                      over: over ? true : nil)
    }

    /// The controls of the app's windows, open menus and sheets first. Password fields and what is under them are left out.
    static func elements(of app: NSRunningApplication, all: [Win], seconds: Double = 0.9, maxNodes: Int = 12000) -> [AXElementInfo] {
        let root = AXNode.application(pid: app.processIdentifier)
        let wins = root.allWindows.filter { ($0.attr(kAXMinimizedAttribute) as? Bool) != true }
        let shown = own(app.processIdentifier, in: all).map(\.frame)
        // Each with the app's own windows in front of it: what lies under one of those cannot be seen or pressed.
        var queue: [(AXNode, String?, [CGRect], CGRect)] = AXSearch.transientRoots(root, windows: wins).map { ($0.node, $0.layer as String?, [], CGRect.infinite) }
        for w in wins {
            guard let f = w.frame else { continue }
            let i = shown.firstIndex { abs($0.minX - f.minX) <= 2 && abs($0.minY - f.minY) <= 2 && abs($0.width - f.width) <= 2 && abs($0.height - f.height) <= 2 }
            if let i {
                queue.append((w, nil, Array(shown[..<i]), .infinite))
            } else if shown.contains(where: { $0.intersects(f) }) {
                queue.append((w, nil, [], .infinite))
            }
        }
        var out: [AXElementInfo] = [], seen = Set<String>(), next = 0
        let until = Date().addingTimeInterval(seconds)
        while next < queue.count, next < maxNodes, out.count < 2500, Date() < until {
            let (node, inherited, above, clip) = queue[next]
            next += 1
            let f = node.facts
            if AXSearch.isSecure(role: f.role, subrole: f.subrole) { continue }
            let layer = ElementContext.layer(role: f.role, subrole: f.subrole) ?? inherited
            if let frame = f.frame, listed.contains(f.role), frame.width >= 4, frame.height >= 4, shown.contains(where: { $0.intersects(frame) }),
               !above.contains(where: { $0.contains(CGPoint(x: frame.midX, y: frame.midY)) }),
               clip.contains(CGPoint(x: frame.midX, y: frame.midY)) {
                let value = containers.contains(f.role) || f.role == "AXTextArea" ? "" : (node.value ?? "")
                let title = f.title, named = !(title.isEmpty && f.label.isEmpty && f.help.isEmpty && value.isEmpty)
                if named {
                    let key = "\(f.role)|\(title)|\(f.label)|\(value.prefix(20))|\(Int(frame.minX)),\(Int(frame.minY)),\(Int(frame.width))"
                    if seen.insert(key).inserted {
                        out.append(info(f.role, title: title, label: f.label, help: f.help, value: value, frame: frame,
                                        disabled: f.disabled, layer: layer,
                                        over: covered(CGPoint(x: frame.midX, y: frame.midY), pid: app.processIdentifier, in: all),
                                        selected: f.selected))
                    }
                }
            }
            if !AXNode.textRoles.contains(f.role) {
                var children = f.children
                if children.count > 60, let visible = node.visibleRows { children = visible }
                // what is scrolled out of a scroll area cannot be seen, though it has a place
                let within = f.role == "AXScrollArea" ? f.frame.map { clip.intersection($0) } ?? clip : clip
                queue += children.map { ($0, layer, above, within) }
            }
        }
        return out
    }

    /// What the shortcut of a menu item looks like, from the Accessibility attributes of it.
    static func shortcut(_ char: String?, _ modifiers: Int?) -> String {
        guard let char, !char.isEmpty, char.unicodeScalars.first.map({ $0.value >= 32 }) == true else { return "" }
        let m = modifiers ?? 0
        var s = ""
        if m & 4 != 0 { s += "Control+" }
        if m & 2 != 0 { s += "Option+" }
        if m & 1 != 0 { s += "Shift+" }
        if m & 8 == 0 { s += "Command+" }
        return s + char.uppercased()
    }

    /// The items of the menu bar with the path to each, except those of the Apple menu. Their place is that of the title in
    /// the bar, which is what one clicks first.
    static func menus(of app: NSRunningApplication, seconds: Double = 0.9) -> [AXElementInfo] {
        guard let bar = AXNode.application(pid: app.processIdentifier).node(kAXMenuBarAttribute) else { return [] }
        var out: [AXElementInfo] = []
        let until = Date().addingTimeInterval(seconds)
        let tops = bar.children
        // What was opened, visited and saved is the user's own, and no command of the app.
        let kept: Set<String> = ["history", "bookmarks", "profiles", "open recent", "recent items", "recent projects", "recent files", "open recent items"]
        func walk(_ menu: AXNode, path: [String], place: CGRect, depth: Int) {
            for item in menu.children {
                guard out.count < 1500, Date() < until else { return }
                let f = item.facts
                guard !f.title.isEmpty else { continue }
                let names = path + [f.title]
                out.append(info("AXMenuItem", title: f.title, label: "", help: shortcut(item.string("AXMenuItemCmdChar"), (item.attr("AXMenuItemCmdModifiers") as? NSNumber)?.intValue),
                                value: "", frame: place, group: names.joined(separator: " > "), disabled: f.disabled))
                if depth < 2, !kept.contains(f.title.lowercased()) { for sub in f.children where sub.role == "AXMenu" { walk(sub, path: names, place: place, depth: depth + 1) } }
            }
        }
        for (i, top) in tops.enumerated() where i > 0 {  // the first is the Apple menu
            let f = top.facts
            guard !f.title.isEmpty, let frame = f.frame else { continue }
            out.append(info("AXMenuBarItem", title: f.title, label: "", help: "", value: "", frame: frame, group: f.title))
            for menu in f.children where menu.role == "AXMenu" && !kept.contains(f.title.lowercased()) { walk(menu, path: [f.title], place: frame, depth: 0) }
        }
        return out
    }

    // MARK: pictures of the app's windows

    /// The picture of one window, `scale` pixels for a point at most.
    static func picture(_ window: SCWindow, scale: Double) async -> CGImage? {
        let filter = SCContentFilter(desktopIndependentWindow: window)
        let config = SCStreamConfiguration()
        config.width = max(1, Int(window.frame.width * scale))
        config.height = max(1, Int(window.frame.height * scale))
        config.showsCursor = false
        config.ignoreShadowsSingleWindow = true
        return try? await SCScreenshotManager.captureImage(contentFilter: filter, configuration: config)
    }

    /// The app's windows as ScreenCaptureKit knows them, front first, four at most: the large ones and any open menu.
    static func captured(_ pid: pid_t, all: [Win]) async -> [(window: SCWindow, frame: CGRect)] {
        guard let content = try? await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: true) else { return [] }
        let wanted = own(pid, in: all).filter { $0.frame.width >= 80 && $0.frame.height >= 40 }.prefix(4)
        return wanted.compactMap { w in content.windows.first { $0.windowID == w.id }.map { ($0, w.frame) } }
    }

    static func scale(at r: CGRect, displays: [DisplayGeometry] = Displays.all()) -> Double {
        displays.first { $0.contains(r.midX, r.midY) }?.scale ?? 2
    }

    /// The words of each window, in global points; a word under a window of another app, or under a window of this app
    /// that is in front of the one it was read in, says nothing.
    static func words(of pid: pid_t, windows: [(window: SCWindow, frame: CGRect)], all: [Win]) async -> [AXElementInfo] {
        var out: [AXElementInfo] = []
        var above: [CGRect] = []
        var line = 0
        for (window, frame) in windows {
            // Small letters need the whole of a Retina picture; a very large window is read at less.
            let s = min(scale(at: frame), 3200 / max(frame.width, 1))
            guard let image = await picture(window, scale: max(1, s)) else { continue }
            var most = line
            for var w in SightReader.words(image: image, part: frame) {
                let mid = CGPoint(x: Double(w.x) + Double(w.w) / 2, y: Double(w.y) + Double(w.h) / 2)
                if above.contains(where: { $0.contains(mid) }) { continue }
                if covered(mid, pid: pid, in: all) { w.over = true }
                w.n = (w.n ?? 0) + line
                most = max(most, w.n ?? 0)
                out.append(w)
            }
            line = most
            above.append(frame)
        }
        return out
    }

    static func jpeg(_ image: CGImage, quality: Double = 0.85) -> Data? {
        let data = NSMutableData()
        guard let dest = CGImageDestinationCreateWithData(data, "public.jpeg" as CFString, 1, nil) else { return nil }
        CGImageDestinationAddImage(dest, image, [kCGImageDestinationLossyCompressionQuality: quality] as CFDictionary)
        return CGImageDestinationFinalize(dest) ? data as Data : nil
    }

    /// A small grey copy of the picture, as a number that changes with it.
    static func stamp(_ image: CGImage) -> String {
        let w = 48, h = 32
        var pixels = [UInt8](repeating: 0, count: w * h)
        guard let c = CGContext(data: &pixels, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w,
                                space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue) else { return "" }
        c.interpolationQuality = .low
        c.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
        var hash: UInt64 = 1469598103934665603
        for p in pixels { hash = (hash ^ UInt64(p >> 3)) &* 1099511628211 }
        return String(hash, radix: 16)
    }

    static let firstReadingWait = 5.0

    private final class Once: @unchecked Sendable {
        private let lock = NSLock()
        private var done = false
        func claim() -> Bool {
            lock.lock(); defer { lock.unlock() }
            if done { return false }
            done = true
            return true
        }
    }

    /// What `work` gives, or nil when it takes longer. The work is not stopped.
    static func within<T>(_ seconds: Double, _ work: @escaping () async -> T) async -> T? {
        let once = Once()
        return await withCheckedContinuation { (c: CheckedContinuation<T?, Never>) in
            Task.detached { let value = await work(); if once.claim() { c.resume(returning: value) } }
            DispatchQueue.global().asyncAfter(deadline: .now() + seconds) { if once.claim() { c.resume(returning: nil) } }
        }
    }

    /// The answer to one query. `target`: the only app a Private session may look at.
    public static func look(_ q: PointQuery, target: NSRunningApplication? = nil) async -> PointResult {
        let found = target ?? app(names: q.names)
        guard let found, found.processIdentifier != ProcessInfo.processInfo.processIdentifier else {
            return PointResult(queryID: q.query_id, app: nil, front: false, elements: [])
        }
        let pid = found.processIdentifier
        let front = Apps.frontmost?.processIdentifier == pid
        let all = windows()
        let shown = own(pid, in: all)
        var result = PointResult(queryID: q.query_id, app: found.localizedName, front: front, elements: [],
                                 windows: shown.map { [Int($0.frame.minX), Int($0.frame.minY), Int($0.frame.width), Int($0.frame.height)] })
        if q.light != true {
            // An app that hangs is not asked for more than this.
            if AXSearch.awake(found, within: 1) != nil {
                (result.elements, result.menus) = AXNode.waiting(0.5) { (elements(of: found, all: all), menus(of: found)) }
            }
        }
        if q.words == true || q.picture == true || q.light == true {
            let pictured = await captured(pid, all: all)
            if q.words == true {
                if SightReader.isWarm {
                    result.words = await words(of: pid, windows: pictured, all: all)
                } else {
                    // The first reading of a new program can take half a minute. The question is answered without it
                    // then, from controls and menus; the reading goes on, and the next question has it.
                    result.words = await within(firstReadingWait) { await words(of: pid, windows: pictured, all: all) }
                    if result.words == nil { result.warming = true }
                }
            }
            if q.picture == true || q.light == true, let main = pictured.max(by: { $0.frame.width * $0.frame.height < $1.frame.width * $1.frame.height }) {
                if let image = await picture(main.window, scale: q.light == true ? 0.25 : min(scale(at: main.frame), 1600 / max(main.frame.width, 1))) {
                    result.stamp = stamp(image)
                    if q.picture == true, let data = jpeg(image) {
                        result.picture = data.base64EncodedString()
                        result.picture_rect = [Int(main.frame.minX), Int(main.frame.minY), Int(main.frame.width), Int(main.frame.height)]
                    }
                }
            }
        }
        return result
    }
}

extension ClientSession {
    /// `point.query`: one look at an app. A Private session looks only at its own app.
    func answerPoint(_ q: PointQuery) {
        let t0 = Date()
        let target = config.isPrivate ? config.targetApp.flatMap(Apps.find) : nil
        if config.isPrivate && target == nil {
            send(EventType.pointResult, PointResult(queryID: q.query_id, app: nil, front: false, elements: []))
            return
        }
        Task.detached(priority: .userInitiated) { [weak self] in
            let result = await PointLook.look(q, target: target)
            DispatchQueue.main.async {
                guard let self, !self.stopped else { return }
                self.events.log("point: \(result.app ?? "no app") \(result.elements.count) elements, \(result.menus?.count ?? 0) menu items, "
                    + "\(result.words?.count ?? 0) words, \(Int(Date().timeIntervalSince(t0) * 1000)) ms")
                self.send(EventType.pointResult, result)
            }
        }
    }

    /// `point.show`: the marks, and the user's next click goes back to the brain.
    func showPoints(_ s: PointShow) {
        points.onClick = { [weak self] id, p in
            self?.send(EventType.pointEvent, PointEvent(id: id, kind: "click", x: Int(p.x), y: Int(p.y)))
        }
        if !s.marks.isEmpty { events.log("point: " + s.marks.map { "\($0.label ?? "") at \($0.x),\($0.y) \($0.w)x\($0.h)" }.joined(separator: "; ")) }
        points.show(s)
    }
}
