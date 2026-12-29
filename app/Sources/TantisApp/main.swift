import AppKit
import Carbon
import Combine
import TantisClient
import TantisCore
import SwiftUI

// Tantis: menu-bar app. The Drop lives on screen; this shell is the quiet
// utility around it (popover, settings, history). There is no setup: it goes
// straight to the menu bar, and what is missing has a warning sign (Missing.swift).
//
//   Tantis.app                       normal launch
//   TantisApp --shot popover|popover-missing|settings|permissions|apply|history [--theme light|dark] [--frame-file PATH]
//                                     render one window with sample data for screenshots
//                                     (popover also: --steps N --answer --png PATH --scrolled-up)
//                                     (no brain connection, no microphone, no prompts)
//   Tantis --self-test DIR          a dry run of the Demo model with the app's own
//                                     brain, settings isolated (see SelfTest.swift)

final class AppDelegate: NSObject, NSApplicationDelegate, NSPopoverDelegate {
    let state = AppState.shared
    var statusItem: NSStatusItem?
    let popover = NSPopover()
    var windows: [String: NSWindow] = [:]
    var hotkey: Hotkey?
    var stopHotkey: Hotkey?
    var openHotkey: Hotkey?
    /// The command box as a floating window, when the menu-bar icon cannot hold the popover.
    var commandPanel: NSPanel?
    private var indicatorObserver: AnyCancellable?
    var indicatorDue = false
    private var missingObserver: AnyCancellable?
    private var missingTimer: Timer?
    private var missingTicks = 0
    /// Built-in updates (design: src/tantis/update.py): nothing is asked until the user clicks
    /// "Check for Updates…" or turns on the daily check.
    var updates: UpdateController?
    let updateItem = NSMenuItem(title: "Check for Updates…", action: nil, keyEquivalent: "")

    /// An accessory app shows no menu bar, but AppKit still finds the editing shortcuts
    /// (Cmd+V, Cmd+C, Cmd+A, Cmd+Z) through the main menu's key equivalents. Without one,
    /// nothing sends them to the focused field, so a key could not be pasted.
    func installMenu() {
        let main = NSMenu()
        let appItem = NSMenuItem()
        let appMenu = NSMenu()
        updateItem.target = updates
        updateItem.action = #selector(UpdateController.menuAction)
        appMenu.addItem(updateItem)
        appMenu.addItem(.separator())
        appMenu.addItem(withTitle: "Quit Tantis", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appItem.submenu = appMenu
        main.addItem(appItem)
        let editItem = NSMenuItem()
        let edit = NSMenu(title: "Edit")
        edit.addItem(withTitle: "Undo", action: Selector(("undo:")), keyEquivalent: "z")
        edit.addItem(withTitle: "Redo", action: Selector(("redo:")), keyEquivalent: "Z")
        edit.addItem(.separator())
        edit.addItem(withTitle: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        edit.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        edit.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editItem.submenu = edit
        main.addItem(editItem)
        NSApp.mainMenu = main
    }

    func applicationDidFinishLaunching(_ n: Notification) {
        let u = UpdateController(state: state)
        u.changed = { [weak self] in self?.refreshUpdateItem() }
        state.openUpdate = { [weak self, weak u] in
            self?.popover.performClose(nil)
            u?.menuAction()
        }
        updates = u
        installMenu()
        u.start()
        let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        item.button?.image = StatusIcon.image(running: false)
        item.button?.target = self
        item.button?.action = #selector(togglePopover)
        item.button?.sendAction(on: [.leftMouseUp, .rightMouseUp])
        item.button?.setAccessibilityLabel("Tantis")
        statusItem = item

        popover.behavior = .transient
        popover.delegate = self
        popover.contentViewController = NSHostingController(rootView: PopoverView(
            state: state, openSettings: { [weak self] in self?.show("settings") }, openHistory: { [weak self] in self?.show("history") }))

        state.overlay.model.visible = state.showBuddy
        state.overlay.model.followPointer = state.followCursor
        state.overlay.show()
        indicatorObserver = state.$status.combineLatest(state.$live, state.$captureMode, state.$privateApp)
            .combineLatest(state.$label, state.$listening)
            .sink { [weak self] _ in
                self?.indicatorChanged()
            }
        state.showDisclosure = { [weak self] in
            self?.state.settingsPane = .permissions
            self?.show("settings")
        }
        state.shortcutsChanged = { [weak self] in self?.registerShortcuts() }
        registerShortcuts()
        // Look for a signed-in Codex CLI up front, so a user on the Demo model
        // or without a key is offered the ChatGPT plan without opening Settings.
        if state.modelOffer != nil { state.checkChatGPTPlan() }
        state.connect()
        MicStreamer.warmUp()
        state.refreshMissing()
        SightReader.prepare(store: state.defaults)
        missingObserver = state.$missing.sink { [weak self] _ in self?.indicatorChanged() }
        // Often while something is missing (a permission given in System
        // Settings takes its sign away at once) or a window shows it.
        missingTimer = Timer.scheduledTimer(withTimeInterval: 2, repeats: true) { [weak self] _ in
            guard let self else { return }
            self.missingTicks += 1
            if !self.state.missing.isEmpty || self.popover.isShown || self.windows["settings"]?.isVisible == true || self.missingTicks % 15 == 0 {
                self.state.refreshMissing()
            }
        }
        missingTimer?.tolerance = 0.5
    }

    /// Opening Tantis again (Dock, Finder, Spotlight) opens the command box,
    /// so it is reachable even when the menu-bar icon hides behind the notch.
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        openCommandBox()
        return false
    }

    /// The command box: the popover under the menu-bar icon when the icon is
    /// on screen and clear of the notch, else a floating window (CommandBox).
    func openCommandBox() {
        state.session?.look()
        NSApp.activate(ignoringOtherApps: true)
        if commandBoxPresentation == .popover, let b = statusItem?.button {
            commandPanel?.close()
            if !popover.isShown { popover.show(relativeTo: b.bounds, of: b, preferredEdge: .minY) }
            return
        }
        showCommandPanel()
    }

    /// macOS acts on this shortcut itself: an input-source shortcut
    /// (symbolic hotkeys 60 and 61) with more than one keyboard input source.
    func systemHolds(_ s: Shortcut) -> Bool {
        SystemShortcuts.holds(s, symbolicHotKeys: AppState.symbolicHotKeys, keyboardSources: AppState.keyboardSources)
    }

    var commandBoxPresentation: CommandBox.Presentation {
        guard let b = statusItem?.button, let w = b.window, w.screen == NSScreen.screens.first else { return .floating }
        let frame = w.convertToScreen(b.convert(b.bounds, to: nil))
        let screen = w.screen
        let notch = screen.flatMap { CommandBox.notch(leftArea: $0.auxiliaryTopLeftArea, rightArea: $0.auxiliaryTopRightArea) }
        return CommandBox.presentation(button: frame, visible: w.occlusionState.contains(.visible),
                                       screen: screen?.frame, notch: notch)
    }

    func showCommandPanel() {
        popover.performClose(nil)
        if let p = commandPanel {
            p.makeKeyAndOrderFront(nil)
            return
        }
        let host = NSHostingController(rootView: PopoverView(
            state: state, openSettings: { [weak self] in self?.show("settings") },
            openHistory: { [weak self] in self?.show("history") }).background(P.surface))
        let p = NSPanel(contentViewController: host)
        p.styleMask = [.titled, .closable, .fullSizeContentView]
        p.title = "Tantis"
        p.titleVisibility = .hidden
        p.titlebarAppearsTransparent = true
        p.level = .floating
        p.hidesOnDeactivate = false
        p.isReleasedWhenClosed = false
        p.collectionBehavior = [.moveToActiveSpace, .fullScreenAuxiliary]
        p.setAccessibilityLabel("Tantis command box")
        if let screen = NSScreen.screens.first {  // the main one; `NSScreen.main` is the one in use
            p.setFrameOrigin(CommandBox.floatingOrigin(size: p.frame.size, visibleFrame: screen.visibleFrame))
        }
        commandPanel = p
        p.makeKeyAndOrderFront(nil)
    }

    /// Talk (hold), open the command box, and the optional extra stop
    /// shortcut, from Settings. Esc twice is separate (the input tap) and always on.
    func registerShortcuts() {
        hotkey = nil
        stopHotkey = nil
        openHotkey = nil
        var taken: [String] = []
        let talk = state.companion.talk
        refreshIndicator()  // the tooltip names the chosen talk shortcut
        let h = Hotkey(id: 1, keyCode: UInt32(talk.keyCode), modifiers: talk.carbonModifiers,
                       down: { [weak self] in self?.state.startListening() },
                       up: { [weak self] in self?.state.stopListening() })
        if h.registered { hotkey = h } else { taken.append(talk.display) }
        if let stop = state.companion.stop {
            let s = Hotkey(id: 2, keyCode: UInt32(stop.keyCode), modifiers: stop.carbonModifiers,
                           down: { [weak self] in self?.state.stop() }, up: {})
            if s.registered { stopHotkey = s } else { taken.append(stop.display) }
        }
        // The open shortcut: refused when it is the talk or stop shortcut, or
        // one macOS holds itself; said so in Settings.
        let c = state.companion
        var openProblem = CommandBox.openShortcutProblem(open: c.open, talk: c.talk, stop: c.stop,
                                                         systemHeld: c.open.map(systemHolds) ?? false)
        if let open = c.open, openProblem == nil {
            let o = Hotkey(id: 3, keyCode: UInt32(open.keyCode), modifiers: open.carbonModifiers,
                           down: { [weak self] in self?.openCommandBox() }, up: {})
            if o.registered {
                openHotkey = o
            } else {
                openProblem = CommandBox.openShortcutProblem(open: open, talk: c.talk, stop: c.stop,
                                                             systemHeld: false, registered: false)
            }
        }
        state.openShortcutNote = openProblem
        let held = systemHolds(talk)
        state.shortcutNote = !taken.isEmpty
            ? "\(taken.joined(separator: " and ")) is already used by another app. Pick another shortcut."
            : (held ? SystemShortcuts.note(talk) : nil)
    }

    func applicationWillTerminate(_ n: Notification) {
        state.session?.close()
        HistoryStore.flush(now: true)
        state.brain.stop()  // only stops a brain this app started
    }

    /// Published emits before the properties are set, and one step of a task sets several: the title is made once for them
    /// (it looks at the keychain and the brain's settings).
    func indicatorChanged() {
        guard !indicatorDue else { return }
        indicatorDue = true
        DispatchQueue.main.async { [weak self] in self?.refreshIndicator() }
    }

    /// "Screen → OpenAI" next to the icon while frames stream, with the full
    /// sentence as tooltip and accessibility label; the bare icon otherwise,
    /// also when nothing leaves this Mac.
    func refreshIndicator() {
        indicatorDue = false
        guard let item = statusItem, let b = item.button else { return }
        let activity = state.menuBarActivity, warning = state.missing.contains(where: \.stops)
        b.image = StatusIcon.image(running: activity.isActive)
        let label = activity.displayLabel
        let word = label == .idle ? "" : ", \(label.word)"
        if state.status == .connected, !state.menuBarTitle.isEmpty {
            item.length = NSStatusItem.variableLength
            b.imagePosition = .imageLeading
            b.attributedTitle = StatusIcon.title(" " + state.menuBarTitle, warning: warning)
            b.toolTip = "\(state.sendingText). Hold \(state.companion.talk.display) to talk."
            b.setAccessibilityLabel("Tantis\(word). \(state.sendingText)")
        } else {
            item.length = warning ? NSStatusItem.variableLength : NSStatusItem.squareLength
            b.imagePosition = warning ? .imageLeading : .imageOnly
            b.attributedTitle = StatusIcon.title("", warning: warning)
            b.toolTip = state.status == .connected ? "\(state.sendingText). Hold \(state.companion.talk.display) to talk."
                : "Tantis: hold \(state.companion.talk.display) to talk. Not sending anything."
            b.setAccessibilityLabel(state.status == .connected ? "Tantis\(word). \(state.sendingText)" : "Tantis\(word)")
        }
        if warning {
            let what = state.missing.filter(\.stops).map(\.title).joined(separator: ", ")
            b.toolTip = "Tantis needs: \(what). Click to fix it."
            b.setAccessibilityLabel("Tantis\(word). Needs \(what)")
        }
    }

    @objc func togglePopover() {
        guard let b = statusItem?.button else { return }
        if let e = NSApp.currentEvent, e.type == .rightMouseUp || e.modifierFlags.contains(.control) {
            popover.performClose(nil)
            statusMenu().popUp(positioning: nil, at: NSPoint(x: 0, y: b.bounds.height + 4), in: b)
            return
        }
        if !popover.isShown { state.session?.look() }
        if popover.isShown { popover.performClose(nil) } else { popover.show(relativeTo: b.bounds, of: b, preferredEdge: .minY) }
    }

    /// Right-click (or Control-click) on the menu-bar icon.
    func statusMenu() -> NSMenu {
        let m = NSMenu()
        m.autoenablesItems = false
        if let u = updates {
            let check = NSMenuItem(title: u.menuTitle, action: #selector(UpdateController.menuAction), keyEquivalent: "")
            check.target = u
            check.isEnabled = u.menuEnabled
            m.addItem(check)
            if let old = u.installer.rollbackVersion {
                let back = NSMenuItem(title: "Go back to Tantis \(old)…", action: #selector(UpdateController.rollbackAction),
                                      keyEquivalent: "")
                back.target = u
                m.addItem(back)
            }
            m.addItem(.separator())
        }
        let settings = NSMenuItem(title: "Settings…", action: #selector(openSettingsWindow), keyEquivalent: ",")
        settings.target = self
        m.addItem(settings)
        m.addItem(withTitle: "Quit Tantis", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        return m
    }

    @objc func openSettingsWindow() { show("settings") }

    /// The app menu's update item follows the update phase (title, progress, enabled).
    func refreshUpdateItem() {
        guard let u = updates else { return }
        updateItem.title = u.menuTitle
        updateItem.isEnabled = u.menuEnabled
    }

    func show(_ name: String) {
        popover.performClose(nil)
        if let w = windows[name] {
            w.makeKeyAndOrderFront(nil)
            NSApp.activate(ignoringOtherApps: true)
            return
        }
        let w = AppWindows.make(name, state: state)
        w.isReleasedWhenClosed = false
        if let main = NSScreen.screens.first { w.setFrameOrigin(main.visibleFrame.origin) }  // `center` keeps the screen
        w.center()
        windows[name] = w
        w.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }
}

enum AppWindows {
    static func make(_ name: String, state: AppState) -> NSWindow {
        let view: AnyView
        var style: NSWindow.StyleMask = [.titled, .closable, .miniaturizable]
        var title = "Tantis"
        switch name {
        case "settings":
            view = AnyView(SettingsView(state: state))
            title = "Settings"
            style.insert(.fullSizeContentView)
        case "history":
            view = AnyView(HistoryView(state: state))
            title = "History"
            style.insert(.fullSizeContentView)
        default:
            view = AnyView(PopoverView(state: state).background(.regularMaterial))
        }
        let host = NSHostingController(rootView: view)
        let w = NSWindow(contentViewController: host)
        w.styleMask = style
        w.title = title
        if name == "settings" || name == "history" {
            // Quiet chrome like the mock: no visible title, content runs under the bar.
            w.titleVisibility = .hidden
            w.titlebarAppearsTransparent = true
        }
        return w
    }
}

/// Menu-bar icon: template outline, with a dot during tasks or microphone capture.
enum StatusIcon {
    static func image(running: Bool) -> NSImage {
        let img = NSImage(size: NSSize(width: 18, height: 18), flipped: true) { _ in
            draw(running: running)
            return true
        }
        img.isTemplate = true  // the menu bar picks black or white
        return img
    }

    /// The words next to the icon, with the yellow warning sign first when something is missing.
    static func title(_ text: String, warning: Bool) -> NSAttributedString {
        let font = NSFont.menuBarFont(ofSize: 0), out = NSMutableAttributedString()
        if warning, let sign = NSImage(systemSymbolName: "exclamationmark.triangle.fill", accessibilityDescription: "Needs attention")?
            .withSymbolConfiguration(.init(pointSize: 11, weight: .semibold).applying(.init(paletteColors: [.black, .systemYellow]))) {
            let a = NSTextAttachment()
            a.image = sign
            a.bounds = NSRect(x: 0, y: -1.5, width: sign.size.width, height: sign.size.height)
            out.append(NSAttributedString(string: " "))
            out.append(NSAttributedString(attachment: a))
        }
        out.append(NSAttributedString(string: text, attributes: [.font: font]))
        return out
    }

    /// The bubble, falling from the top left.
    private static func draw(running: Bool) {
        NSColor.black.setStroke()
        NSColor.black.setFill()
        // Round in front, drawn out behind, as in Logo.swift.
        let bubble = NSBezierPath()
        for i in 0..<60 {
            let a = CGFloat(i) / 30 * .pi, back = max(0, -cos(a))
            let x = 6 * cos(a) * (1 + 0.1 * back * back), y = 5.6 * sin(a) * (1 - 0.06 * back * back), d = CGFloat(0.5).squareRoot()
            let p = NSPoint(x: 9.05 + (x - y) * d, y: 9.05 + (x + y) * d)
            if i == 0 { bubble.move(to: p) } else { bubble.line(to: p) }
        }
        bubble.close()
        bubble.lineWidth = 1.4
        bubble.stroke()
        if running { bubble.fill() }  // full while something goes on
    }
}

/// Global hotkey with press and release (push to talk), via Carbon.
final class Hotkey {
    var ref: EventHotKeyRef?
    var handler: EventHandlerRef?
    let id: UInt32
    let down: () -> Void
    let up: () -> Void
    /// False when another app already registered the same shortcut.
    private(set) var registered = false

    init(id: UInt32, keyCode: UInt32, modifiers: UInt32, down: @escaping () -> Void, up: @escaping () -> Void) {
        self.id = id
        self.down = down
        self.up = up
        var types = [EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed)),
                     EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyReleased))]
        let me = Unmanaged.passUnretained(self).toOpaque()
        InstallEventHandler(GetApplicationEventTarget(), { _, event, data in
            guard let data, let event else { return OSStatus(eventNotHandledErr) }
            let hk = Unmanaged<Hotkey>.fromOpaque(data).takeUnretainedValue()
            var hid = EventHotKeyID()
            GetEventParameter(event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID), nil,
                              MemoryLayout<EventHotKeyID>.size, nil, &hid)
            // Each shortcut has its own handler: pass the others' events on.
            guard hid.id == hk.id else { return OSStatus(eventNotHandledErr) }
            if GetEventKind(event) == UInt32(kEventHotKeyPressed) { hk.down() } else { hk.up() }
            return noErr
        }, 2, &types, me, &handler)
        let status = RegisterEventHotKey(keyCode, modifiers, EventHotKeyID(signature: OSType(0x4646_4C4C), id: id),
                                         GetApplicationEventTarget(), 0, &ref)
        registered = status == noErr
    }

    deinit {
        if let ref { UnregisterEventHotKey(ref) }
        if let handler { RemoveEventHandler(handler) }
    }
}

// MARK: - Entry

let argv = CommandLine.arguments
let app = NSApplication.shared
if let i = argv.firstIndex(of: "--shot"), i + 1 < argv.count {
    Shots.run(name: argv[i + 1], argv: argv)
} else if let i = argv.firstIndex(of: "--self-test"), i + 1 < argv.count {
    SelfTest.run(outDir: argv[i + 1])
} else {
    let delegate = AppDelegate()
    app.delegate = delegate
    app.setActivationPolicy(.accessory)
    withExtendedLifetime(delegate) { app.run() }
}
