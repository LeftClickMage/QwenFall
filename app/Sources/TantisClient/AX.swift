import AppKit
import ApplicationServices

/// Thin, fail-soft wrapper over the Accessibility API. Every call returns nil
/// or false instead of throwing, so the executor can fall back to events.
public struct AXNode: CustomStringConvertible {
    public let element: AXUIElement

    public init(_ element: AXUIElement) {
        self.element = element
        if let s = Self.patience { AXUIElementSetMessagingTimeout(element, s) }
    }

    public static func application(pid: pid_t) -> AXNode { AXNode(AXUIElementCreateApplication(pid)) }

    private static let patienceKey = "tantis.ax.patience"

    /// How long an element made on this thread waits for its app; nil: as long as macOS lets it, 6 s for each call.
    static var patience: Float? { Thread.current.threadDictionary[patienceKey] as? Float }

    /// Every element that `body` comes to waits `seconds` at most for an answer. The limit counts for one element
    /// only, not for those found through it, so it is set as each is made.
    static func waiting<T>(_ seconds: Float, _ body: () -> T) -> T {
        let before = patience
        Thread.current.threadDictionary[patienceKey] = seconds
        defer { Thread.current.threadDictionary[patienceKey] = before }
        return body()
    }

    /// The usual wait again, for an element that is kept: a press may take the app a while.
    func waitAsUsual() { AXUIElementSetMessagingTimeout(element, 0) }

    /// False for an app that hangs: it let the whole time pass. One that cannot answer at all says so at once, and
    /// is read as before.
    static func answers(within seconds: Double, ask: () -> AXError) -> Bool {
        let start = Date()
        return ask() != .cannotComplete || Date().timeIntervalSince(start) < seconds * 0.9
    }

    static func answers(pid: pid_t, within seconds: Double) -> Bool {
        answers(within: seconds) {
            let app = AXUIElementCreateApplication(pid)
            AXUIElementSetMessagingTimeout(app, Float(seconds))
            var role: CFTypeRef?
            return AXUIElementCopyAttributeValue(app, kAXRoleAttribute as CFString, &role)
        }
    }
    public static var systemWide: AXNode { AXNode(AXUIElementCreateSystemWide()) }

    public func attr(_ name: String) -> CFTypeRef? {
        var value: CFTypeRef?
        let err = AXUIElementCopyAttributeValue(element, name as CFString, &value)
        return err == .success ? value : nil
    }

    public func string(_ name: String) -> String? {
        guard let v = attr(name) else { return nil }
        if let s = v as? String { return s }
        if let n = v as? NSNumber { return n.stringValue }
        return nil
    }

    public var role: String { string(kAXRoleAttribute) ?? "" }
    public var subrole: String { string(kAXSubroleAttribute) ?? "" }
    public var title: String { string(kAXTitleAttribute) ?? "" }
    public var identifier: String { string(kAXIdentifierAttribute) ?? "" }
    public var label: String { string(kAXDescriptionAttribute) ?? "" }
    public var value: String? { string(kAXValueAttribute) }
    public var enabled: Bool { (attr(kAXEnabledAttribute) as? Bool) ?? true }
    public var pid: pid_t {
        var p: pid_t = 0
        AXUIElementGetPid(element, &p)
        return p
    }

    public var children: [AXNode] {
        guard let arr = attr(kAXChildrenAttribute) as? [AXUIElement] else { return [] }
        return arr.map(AXNode.init)
    }

    public var parent: AXNode? {
        guard let v = attr(kAXParentAttribute), CFGetTypeID(v) == AXUIElementGetTypeID() else { return nil }
        return AXNode(v as! AXUIElement)
    }

    public var focused: AXNode? {
        guard let v = attr(kAXFocusedUIElementAttribute), CFGetTypeID(v) == AXUIElementGetTypeID() else { return nil }
        return AXNode(v as! AXUIElement)
    }

    public var windows: [AXNode] {
        guard let arr = attr(kAXWindowsAttribute) as? [AXUIElement] else { return [] }
        return arr.map(AXNode.init)
    }

    func node(_ name: String) -> AXNode? {
        guard let v = attr(name), CFGetTypeID(v) == AXUIElementGetTypeID() else { return nil }
        return AXNode(v as! AXUIElement)
    }

    /// Every window we can reach. `AXWindows` can come back empty (for example
    /// while the app's windows sit on another Space), so also try the main and
    /// focused window, the focused element's window, and window children.
    public var allWindows: [AXNode] {
        var out = windows
        let extra = [node(kAXMainWindowAttribute), node(kAXFocusedWindowAttribute), focused?.node(kAXWindowAttribute),
                     focused.flatMap { $0.role == "AXWindow" ? $0 : nil }]
        for case let w? in extra where !out.contains(where: { CFEqual($0.element, w.element) }) { out.append(w) }
        for c in children where c.role == "AXWindow" && !out.contains(where: { CFEqual($0.element, c.element) }) { out.append(c) }
        return out
    }

    /// Frame in Quartz global points (top-left origin).
    public var frame: CGRect? {
        guard let p = attr(kAXPositionAttribute), let s = attr(kAXSizeAttribute) else { return nil }
        var point = CGPoint.zero
        var size = CGSize.zero
        guard CFGetTypeID(p) == AXValueGetTypeID(), CFGetTypeID(s) == AXValueGetTypeID() else { return nil }
        AXValueGetValue(p as! AXValue, .cgPoint, &point)
        AXValueGetValue(s as! AXValue, .cgSize, &size)
        return CGRect(origin: point, size: size)
    }

    public var actions: [String] {
        var names: CFArray?
        guard AXUIElementCopyActionNames(element, &names) == .success, let arr = names as? [String] else { return [] }
        return arr
    }

    public func isSettable(_ name: String) -> Bool {
        var settable = DarwinBoolean(false)
        return AXUIElementIsAttributeSettable(element, name as CFString, &settable) == .success && settable.boolValue
    }

    @discardableResult
    public func perform(_ action: String) -> Bool {
        AXUIElementPerformAction(element, action as CFString) == .success
    }

    @discardableResult
    public func set(_ name: String, _ value: CFTypeRef) -> Bool {
        AXUIElementSetAttributeValue(element, name as CFString, value) == .success
    }

    /// What the list of controls needs of one element, read in one call: an
    /// app answers each call in turn, and ten calls per element took 2.8 s in
    /// Notes, 0.5 s together. Never the value: a password field is ruled out
    /// by its role first.
    public struct Facts {
        public var role = "", subrole = "", title = "", label = "", identifier = "", placeholder = "", help = ""
        public var frame: CGRect?
        public var selected = false
        public var disabled = false
        public var url: String?  // where a link leads, or the address of a page
        public var children: [AXNode] = []
    }

    /// An http or https address without the user name and password it may
    /// hold; nil for any other (a file, a script) and for a very long one.
    static func webAddress(_ url: URL) -> String? {
        guard ["http", "https"].contains(url.scheme?.lowercased() ?? ""), var c = URLComponents(url: url, resolvingAgainstBaseURL: true),
              c.host?.isEmpty == false else { return nil }
        c.user = nil
        c.password = nil
        guard let s = c.string, s.count <= 2000 else { return nil }
        return s
    }

    static let factNames = [kAXRoleAttribute, kAXSubroleAttribute, kAXTitleAttribute, kAXDescriptionAttribute,
                            kAXIdentifierAttribute, "AXPlaceholderValue", kAXHelpAttribute, kAXPositionAttribute,
                            kAXSizeAttribute, kAXChildrenAttribute, kAXSelectedAttribute, kAXURLAttribute, kAXEnabledAttribute]

    static let stateNames = [kAXValueAttribute, "AXRequired", "AXInvalid"]

    /// What a form's field holds, whether it has to be filled in and whether that is wrong: three calls made one.
    /// Only for a listed field, after a password field has been ruled out by its role.
    var fieldState: (value: String?, required: Bool, invalid: Bool) {
        var raw: CFArray?
        guard AXUIElementCopyMultipleAttributeValues(element, Self.stateNames as CFArray, AXCopyMultipleAttributeOptions(rawValue: 0), &raw) == .success,
              let v = raw as? [AnyObject], v.count == Self.stateNames.count
        else {
            // Types spelled out: Swift 6.3 (Xcode 26) takes `$0 ?? NSNull()` for an NSNull and stops.
            return Self.fieldState(Self.stateNames.map { (name: String) -> AnyObject in
                if let value = attr(name) { return value }
                return NSNull()
            })
        }
        return Self.fieldState(v)
    }

    /// An attribute the element lacks comes back as something else than asked for, and counts as not there.
    static func fieldState(_ v: [AnyObject]) -> (value: String?, required: Bool, invalid: Bool) {
        func text(_ i: Int) -> String? { (v[i] as? String) ?? (v[i] as? NSNumber)?.stringValue }
        return (text(0), (v[1] as? Bool) == true, !["false", ""].contains(text(2) ?? ""))
    }

    /// The rows of a long list that its window shows; nil for what has none.
    var visibleRows: [AXNode]? {
        guard ["AXTable", "AXOutline", "AXList"].contains(role) else { return nil }
        let rows = (attr(kAXVisibleRowsAttribute) as? [AXUIElement]) ?? (attr(kAXVisibleChildrenAttribute) as? [AXUIElement])
        return rows.map { $0.map(AXNode.init) }
    }

    public var facts: Facts {
        var raw: CFArray?
        guard AXUIElementCopyMultipleAttributeValues(element, Self.factNames as CFArray, AXCopyMultipleAttributeOptions(rawValue: 0), &raw) == .success,
              let v = raw as? [AnyObject], v.count == Self.factNames.count else { return Facts() }
        // An attribute the element lacks comes back as an AXValue holding the error.
        func text(_ i: Int) -> String { (v[i] as? String) ?? (v[i] as? NSNumber)?.stringValue ?? "" }
        var f = Facts(role: text(0), subrole: text(1), title: text(2), label: text(3), identifier: text(4),
                      placeholder: text(5), help: text(6))
        var origin = CGPoint.zero, size = CGSize.zero
        if CFGetTypeID(v[7]) == AXValueGetTypeID(), CFGetTypeID(v[8]) == AXValueGetTypeID(),
           AXValueGetValue(v[7] as! AXValue, .cgPoint, &origin), AXValueGetValue(v[8] as! AXValue, .cgSize, &size) {
            f.frame = CGRect(origin: origin, size: size)
        }
        f.selected = (v[10] as? Bool) == true
        f.disabled = (v[12] as? Bool) == false
        f.url = (v[11] as? URL).flatMap(Self.webAddress)
        f.children = ((v[9] as? [AXUIElement]) ?? []).map(AXNode.init)
        return f
    }

    /// Hit test. On an application element the app itself answers, so this
    /// works even when other windows cover the point.
    public func element(at point: CGPoint) -> AXNode? {
        var out: AXUIElement?
        guard AXUIElementCopyElementAtPosition(element, Float(point.x), Float(point.y), &out) == .success, let e = out else {
            return nil
        }
        return AXNode(e)
    }

    /// Hit test with a fallback: when the app does not answer the hit test
    /// (seen right after launch), walk its windows for the smallest element
    /// whose frame holds the point.
    public func elementOrDeepest(at p: CGPoint) -> AXNode? {
        // Inactive apps can answer with an element that does not hold the point
        // (often their menu bar); ignore such hits.
        let hit = element(at: p).flatMap { h -> AXNode? in
            guard h.role != "AXApplication" else { return h }
            return (h.frame?.contains(p) ?? false) ? h : nil
        }
        // A hit on a leaf is final; a hit on a container (window, group) is
        // refined by walking down, because some apps answer coarse hit tests
        // when their window is not on the current Space.
        let containers: Set<String> = ["AXApplication", "AXWindow", "AXGroup", "AXScrollArea", "AXSplitGroup", "AXLayoutArea"]
        if let h = hit, !containers.contains(h.role) { return h }
        var best: (AXNode, CGFloat)?
        let roots = hit.map { $0.role == "AXApplication" ? allWindows : [$0] } ?? allWindows
        var stack = roots.filter { $0.frame?.contains(p) ?? false }
        var seen = 0
        while let n = stack.popLast(), seen < 3000 {
            seen += 1
            guard let f = n.frame, f.contains(p) else { continue }
            let area = f.width * f.height
            if best == nil || area <= best!.1 { best = (n, area) }
            stack.append(contentsOf: n.children)
        }
        return best?.0
    }

    /// Depth-first search, bounded so a huge tree cannot stall the executor.
    public func first(maxNodes: Int = 4000, where match: (AXNode) -> Bool) -> AXNode? {
        var stack = [self]
        var seen = 0
        while let n = stack.popLast(), seen < maxNodes {
            seen += 1
            if match(n) { return n }
            stack.append(contentsOf: n.children.reversed())
        }
        return nil
    }

    public static let textRoles: Set<String> = ["AXTextField", "AXTextArea", "AXSearchField", "AXComboBox"]
    public static let pressRoles: Set<String> = [
        "AXButton", "AXCheckBox", "AXRadioButton", "AXMenuItem", "AXMenuButton", "AXPopUpButton",
        "AXLink", "AXDisclosureTriangle", "AXMenuBarItem", "AXTab",
    ]

    public var isText: Bool { Self.textRoles.contains(role) }
    public var isPressable: Bool { Self.pressRoles.contains(role) || actions.contains(kAXPressAction) && role != "AXWindow" }

    /// A password field (NSSecureTextField reports role AXTextField with
    /// subrole AXSecureTextField). Its value is never read back or reported.
    public var isSecure: Bool { AXSearch.isSecure(role: role, subrole: subrole) }

    public var summary: [String: String] {
        var d = ["role": role]
        if !title.isEmpty { d["title"] = title }
        if !identifier.isEmpty { d["id"] = identifier }
        if !label.isEmpty { d["label"] = label }
        if !isSecure, let v = value, !v.isEmpty { d["value"] = String(v.prefix(200)) }
        return d
    }

    public var description: String {
        let name = [title, label, identifier].first(where: { !$0.isEmpty }) ?? ""
        return "\(role)\(name.isEmpty ? "" : " '\(name)'")\(value.map { " value='\($0.prefix(60))'" } ?? "")"
    }
}

public enum AXPermission {
    public static var trusted: Bool { AXIsProcessTrusted() }

    /// Shows the system prompt only when `prompt` is true.
    public static func check(prompt: Bool) -> Bool {
        let key = kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String
        return AXIsProcessTrustedWithOptions([key: prompt] as CFDictionary)
    }
}

/// Finding running apps by name or bundle id.
public enum Apps {
    public static func find(_ nameOrBundle: String) -> NSRunningApplication? {
        let q = nameOrBundle.lowercased()
        let apps = NSWorkspace.shared.runningApplications
        return apps.first { $0.bundleIdentifier?.lowercased() == q }
            ?? apps.first { $0.localizedName?.lowercased() == q }
            ?? apps.first { $0.executableURL?.lastPathComponent.lowercased() == q }
    }

    public static var frontmost: NSRunningApplication? { NSWorkspace.shared.frontmostApplication }

    /// The app that owns the on-screen window under a global point.
    public static func pidAt(_ p: CGPoint, excluding: Set<pid_t> = []) -> pid_t? {
        guard let info = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] else {
            return nil
        }
        for w in info {
            guard let layer = w[kCGWindowLayer as String] as? Int, layer == 0,
                let pid = w[kCGWindowOwnerPID as String] as? pid_t, !excluding.contains(pid),
                let b = w[kCGWindowBounds as String] as? [String: CGFloat]
            else { continue }
            let r = CGRect(x: b["X"] ?? 0, y: b["Y"] ?? 0, width: b["Width"] ?? 0, height: b["Height"] ?? 0)
            if r.contains(p) { return pid }
        }
        return nil
    }
}
