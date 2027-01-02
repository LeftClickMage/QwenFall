import AppKit
import TantisClient
import TantisCore
import SwiftUI

/// `TantisApp --shot NAME`: render one window with sample data so the
/// design can be checked against the mock. No brain, no microphone, no prompts.
enum Shots {
    static var keep: [AnyObject] = []
    static let suite = "ai.tantis.app.shots"

    /// Sample settings go to a throwaway suite. They used to go to the user's
    /// own settings: a shot of the dry-run page left the real install on the
    /// Demo model, which plans and never acts.
    static func isolateSettings(store given: UserDefaults? = nil) {
        guard let store = given ?? UserDefaults(suiteName: suite) else { exit(2) }
        if given == nil { store.removePersistentDomain(forName: suite) }
        AppState.store = store
        HistoryStore.enabled = false
    }

    static func run(name: String, argv: [String]) {
        isolateSettings()
        // Never the user's own answers and tasks: a made-up person in a folder of its own.
        AppState.memoryDirectory = FileManager.default.temporaryDirectory.appendingPathComponent(suite)
        try? FileManager.default.removeItem(at: AppState.memoryDirectory)
        _ = try? ApplyDetails.change(AppState.memoryDirectory) { d in
            for (q, a) in [("First name", "Sam"), ("Last name", "Rivers"), ("Email", "sam@example.com"), ("Phone", "555 0100"), ("City", "Lakewood"), ("State", "New Jersey"),
                           ("Resume", "~/Documents/Resume.pdf"), ("Need sponsorship", "No"), ("Phone type", "Mobile"), ("Degree", "Bachelor's Degree | BS"), ("Disability status", "No, I do not have a disability"), ("Gender", "Agender"), ("Shift available", "Day"), ("Can you work on weekends?", "Yes"), ("Resume for film, video", "~/Documents/Film.pdf")] { d.set(q, to: a) }
        }
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        if let i = argv.firstIndex(of: "--theme"), i + 1 < argv.count {
            app.appearance = NSAppearance(named: argv[i + 1] == "dark" ? .darkAqua : .aqua)
        }
        let state = sample()
        // The popover as a picture file, drawn without ever showing a window.
        let png = argv.firstIndex(of: "--png").flatMap { $0 + 1 < argv.count ? argv[$0 + 1] : nil }
        if let i = argv.firstIndex(of: "--steps"), i + 1 < argv.count, let n = Int(argv[i + 1]) { setSteps(n, in: state) }
        if argv.contains("--answer") { state.answer = "Done. The page is open and the form is filled in; check it before you send it." }
        // --shot settings --pane Privacy: any page of Settings.
        if let i = argv.firstIndex(of: "--pane"), i + 1 < argv.count { state.settingsPane = SettingsView.Pane(rawValue: argv[i + 1]) }
        let w: NSWindow
        switch name {
        case "popover", "popover-demo", "popover-missing":
            if name == "popover-missing" { state.grants = { Self.nothingGranted } }
            if name == "popover-demo" {
                state.status = .off
                state.tasks = []  // first: the model is locked while a task runs
                state.provider = BrainLaunch.demoName
                state.model = "demo"
            }
            let host = NSHostingView(rootView: PopoverView(state: state)
                .background(P.surface)
                .clipShape(RoundedRectangle(cornerRadius: Theme.Radius.popover))
                .overlay(RoundedRectangle(cornerRadius: Theme.Radius.popover).stroke(P.hairline, lineWidth: 0.5)))
            let size = host.fittingSize
            w = NSWindow(contentRect: NSRect(origin: .zero, size: size), styleMask: [.borderless], backing: .buffered, defer: false)
            w.isOpaque = false
            w.backgroundColor = .clear
            w.contentView = host
        case "permissions":
            state.settingsPane = .permissions
            if argv.contains("--missing") { state.grants = { Self.nothingGranted } }
            w = AppWindows.make("settings", state: state)
        case "apply":
            state.settingsPane = .apply
            if argv.contains("--tall") { state.settingsHeight = 3300 }  // all of it, more than a screen shows
            if let i = argv.firstIndex(of: "--search"), i + 1 < argv.count { state.applySearch = argv[i + 1] }
            w = AppWindows.make("settings", state: state)
        case "models", "voice":
            state.settingsPane = name == "models" ? .models : .voice
            if argv.contains("--tall") { state.settingsHeight = 1180 }
            w = AppWindows.make("settings", state: state)
        default:
            w = AppWindows.make(name, state: state)
        }
        if argv.contains("--scrolled-up"), let view = w.contentView {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) {
                // The widest one: in Settings the page, not the sidebar.
                guard let list = scrollViews(in: view).max(by: { $0.frame.width < $1.frame.width }), let rows = list.documentView else { return }
                // Halfway back, as if the earlier steps were being read.
                list.contentView.scroll(to: NSPoint(x: 0, y: (rows.frame.height - list.contentView.bounds.height) / 2))
                list.reflectScrolledClipView(list.contentView)
            }
        }
        if let png, let view = w.contentView {
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.6) {
                guard let image = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { exit(1) }
                view.cacheDisplay(in: view.bounds, to: image)
                try? image.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: png))
                print("\(png) \(Int(view.bounds.width))x\(Int(view.bounds.height))")
                exit(0)
            }
            keep.append(w)
            app.run()
        }
        w.level = .floating
        w.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        w.center()
        w.orderFrontRegardless()
        if argv.contains("--focus") {  // as the app opens it: some things look different with the focus
            w.makeKeyAndOrderFront(nil)
            app.activate(ignoringOtherApps: true)
        }
        keep.append(w)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.8) {
            let mainH = CGDisplayBounds(CGMainDisplayID()).height
            let f = w.frame
            let s = String(format: "%.0f,%.0f,%.0f,%.0f", f.minX, mainH - f.maxY, f.width, f.height)
            // Window id for `screencapture -l` (captures only this window).
            if let i = argv.firstIndex(of: "--frame-file"), i + 1 < argv.count {
                try? String(w.windowNumber).write(toFile: argv[i + 1], atomically: true, encoding: .utf8)
            }
            print("window \(w.windowNumber) \(s)")
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 4) { exit(0) }
        app.run()
    }

    static func scrollViews(in view: NSView) -> [NSScrollView] {
        ((view as? NSScrollView).map { [$0] } ?? []) + view.subviews.flatMap { scrollViews(in: $0) }
    }

    /// The current sample task with `n` steps: all done but the last, which runs.
    static func setSteps(_ n: Int, in s: AppState) {
        guard let i = s.tasks.firstIndex(where: { $0.state == "active" }) else { return }
        let lines = ["Opened the browser", "Clicked the search field", "Pressed cmd+t", "Typed the address", "Pressed return", "Clicked a link", "Scrolled down"]
        s.tasks[i].steps = (0..<n).map { k in
            var x = Step(id: "s\(k)", line: "wait", text: "\(k + 1). \(lines[k % lines.count])", status: k == n - 1 ? .active : .done)
            if k < n - 1 { x.act = 400 }
            return x
        }
    }

    static let nothingGranted = Missing.Grants(screen: false, accessibility: false, input: false, microphone: false)

    /// Sample tasks shaped like the design mock. Never saved to disk.
    static func sample() -> AppState {
        let s = AppState.shared
        s.grants = { Missing.Grants() }  // nothing is missing unless the shot says so
        s.consent.accept(s.shownRecipients)
        s.status = .connected
        s.label = .waiting
        s.mode = .background
        let now = Date()
        func step(_ id: String, _ line: String, _ text: String, _ st: Step.Status, _ c: [Double], waited: Double? = nil) -> Step {
            var x = Step(id: id, line: line, text: text, status: st)
            if c.count == 6 { (x.see, x.send, x.think, x.act, x.app, x.check) = (c[0], c[1], c[2], c[3], c[4], c[5]) }
            x.waitedMs = waited
            return x
        }
        var current = TaskRecord(id: "9", title: "Search for Jev", state: "active", started: now.addingTimeInterval(-6), mode: "background")
        current.steps = [
            step("c1", "say \"search for Jev\"", "Heard \"search for Jev\"", .done, [120, 60, 520, 40, 80, 80]),
            step("c2", "click 712 116", "Clicked the search field", .done, [90, 40, 610, 60, 210, 130]),
            step("c3", "type \"Jev\"", "Typed \"Jev\"", .done, [80, 40, 430, 90, 120, 80]),
            step("c4", "click 852 116", "Press Search", .waiting, []),
            step("c5", "done \"Check the results\"", "Check the results", .todo, []),
        ]
        var t1 = TaskRecord(id: "8", title: "Search for Jev", state: "done", started: now.addingTimeInterval(-600), ended: now.addingTimeInterval(-591.6), mode: "background",
                            notes: ["Typed Jev in Directory and pressed Search after the 3 s confirm. One result, Jev Lindqvist."])
        t1.steps = [
            step("a1", "click 712 116", "Clicked the search field", .done, [90, 40, 610, 120, 180, 100]),
            step("a2", "type \"Jev\"", "Typed into the field", .done, [80, 40, 430, 90, 120, 80]),
            step("a3", "click 852 116", "Pressed Search", .done, [90, 40, 410, 3260, 120, 100], waited: 3000),
            step("a4", "check \"Results for Jev\"", "Confirmed one result", .done, [60, 30, 300, 0, 0, 70]),
        ]
        let t2 = TaskRecord(id: "7", title: "Rename the Q4 deck in Finder", state: "done", started: now.addingTimeInterval(-7200), ended: now.addingTimeInterval(-7186), mode: "background")
        let t3 = TaskRecord(id: "6", title: "Find the Kitehouse invoice in Mail", state: "done", started: now.addingTimeInterval(-14400), ended: now.addingTimeInterval(-14378), mode: "dry-run")
        let t4 = TaskRecord(id: "5", title: "Book Thursday 3 pm with Sam", state: "stopped", started: now.addingTimeInterval(-90000), ended: now.addingTimeInterval(-89991), mode: "background")
        s.tasks = [current, t1, t2, t3, t4]
        return s
    }
}

struct VisualEffect: NSViewRepresentable {
    let material: NSVisualEffectView.Material
    func makeNSView(context: Context) -> NSVisualEffectView {
        let v = NSVisualEffectView()
        v.material = material
        v.blendingMode = .behindWindow
        v.state = .active
        return v
    }
    func updateNSView(_ v: NSVisualEffectView, context: Context) {}
}
