import AppKit
import TantisClient
import TantisCore
import SwiftUI

/// `tantis-client overlay-demo [--state listening|sent|thinking|working|waiting|autopilot|lookup|activity|asked|placeholders|answer|ask|paused|error|done|all] [--seconds N] [--sheet] [--no-buddy] [--hover]
///                   [--theme light|dark] [--page] [--frame-file PATH] [--hold] [--then-autopilot] [--sample NAME] [--shots DIR]`
///
/// Shows the real overlay over its own stage window (so screenshots contain
/// only Tantis). Writes the stage frame (Quartz x,y,w,h) to --frame-file so
/// a script can crop `screencapture -R` to it. Injects no input.
enum OverlayDemo {
    static var keep: [AnyObject] = []

    static func run(_ args: Args) {
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        if let theme = args.options["theme"] {
            app.appearance = NSAppearance(named: theme == "dark" ? .darkAqua : .aqua)
        }
        let seconds = Double(args.options["seconds"] ?? "8") ?? 8
        if let dir = args.options["shots"] {  // every sample answer, drawn off screen
            do { try MainActor.assumeIsolated { try AnswerSamples.shots(to: URL(fileURLWithPath: dir), only: args.options["sample"]) } } catch { FileHandle.standardError.write(Data("shots: \(error)\n".utf8)); exit(1) }
            exit(0)
        }
        let main = NSScreen.main!
        let vf = main.visibleFrame

        if args.flags.contains("sheet") || args.options["state"] == "sheet" {
            let host = NSHostingView(rootView: BuddySheetView())
            let size = host.fittingSize
            let w = window(NSRect(x: vf.midX - size.width / 2, y: vf.midY - size.height / 2, width: size.width, height: size.height))
            w.contentView = host
            w.orderFrontRegardless()
            keep.append(w)
            // The sheet is one window: hand out its id for `screencapture -l`.
            if let path = args.options["frame-file"] { try? String(w.windowNumber).write(toFile: path, atomically: true, encoding: .utf8) }
            finish(after: seconds)
            app.run()
            return
        }

        // Stage: 600 x 360 in the middle of the main screen, or under the chat box.
        let corner = args.flags.contains("no-buddy")
        let tall: CGFloat = args.options["sample"] == nil ? 360 : 500  // a whole answer stands on the stage
        let stageRect = NSRect(x: corner ? vf.maxX - 600 : vf.midX - 300, y: corner ? vf.maxY - tall : vf.midY - tall / 2, width: 600, height: tall)
        let card = DemoCard()
        let stage = window(stageRect)
        stage.level = .floating
        stage.contentView = args.flags.contains("page")  // words under the glass show how it bends them
            ? NSHostingView(rootView: Text(String(repeating: "The quick brown fox jumps over the lazy dog. ", count: Int(tall) / 6))
                .font(.system(size: 13)).padding(12).frame(width: 600, height: tall).background(.background))
            : NSHostingView(rootView: DemoStageView(card: card))
        stage.orderFrontRegardless()
        keep.append(stage)
        writeFrame(stage, args)

        let overlay = OverlayController()
        overlay.show()
        overlay.setVisibleToCapture(true)  // demo only: let screencapture see it
        keep.append(overlay)
        let m = overlay.model
        m.followPointer = false
        m.visible = !corner
        m.microphoneOpen = true

        // Stage geometry in Quartz points.
        let mainH = CGDisplayBounds(CGMainDisplayID()).height
        let top = mainH - stageRect.maxY
        func q(_ x: CGFloat, _ y: CGFloat) -> CGPoint { CGPoint(x: stageRect.minX + x, y: top + y) }
        let field = q(130, 152), button = q(316, 152), rest = q(380, 250)
        m.fly(to: rest)

        let state = args.options["state"] ?? "all"
        func at(_ t: Double, _ f: @escaping () -> Void) { DispatchQueue.main.asyncAfter(deadline: .now() + t, execute: f) }
        var level = Timer()
        level = Timer.scheduledTimer(withTimeInterval: 1.0 / 30, repeats: true) { _ in
            m.setMicLevel(0.35 + 0.3 * sin(CACurrentMediaTime() * 7) * sin(CACurrentMediaTime() * 2.3))
        }
        keep.append(level)

        switch state {
        case "listening":
            at(0.6) { m.setLabel("Listening"); m.transcript("search for Je") }
        case "thinking":
            at(0.6) { m.setLabel("Thinking"); m.transcript("search for Jev") }
        case "sent":  // the talk keys let go: the words stay to be read, then pop into the dots
            at(0.3) { m.setLabel("Listening"); m.transcript("play the newest minecraft video by", final: false) }
            at(2.0) { m.microphoneOpen = false; m.set(state: .thinking) }
            at(2.4) { m.transcript("Play the newest Minecraft video by Skeppy.") }
        case "norequest":  // one word that asks for nothing: the message takes the place of the words, once
            at(0.3) { m.setLabel("Listening"); m.transcript("yeah", final: false) }
            at(1.2) { m.microphoneOpen = false; m.set(state: .thinking) }
            at(1.4) { m.transcript("Yeah."); m.showError("I only heard “Yeah.” Tell me what to do.") }
        case "working":
            at(0.4) { m.setLabel("Working", detail: "Typing in Search"); m.fly(to: field) }
            at(1.6) { card.query = "Jev"; m.fly(to: button) }
            at(2.3) { m.fly(to: field) }
            at(3.0) { m.fly(to: button) }
        case "waiting":
            at(0.2) { m.fly(to: button); card.query = "Jev" }
            at(1.4) { m.requestConfirm(id: "demo", summary: "Press Search", countdown: 30) }
        case "autopilot":  // the question, then the mouse handed over
            at(0.4) { m.requestConfirm(id: "demo", summary: "Enter Autopilot", countdown: 3, autopilot: true) }
            at(3.0) { m.answerConfirm(true) }
            at(1.0) { m.preview(to: field) }
            at(4.0) { m.fly(to: button) }
            at(5.0) { m.fly(to: field) }
            at(7.0) { m.set(state: .done); m.finish("Bluetooth turned off"); m.autopilot = false }
        case "lookup" where args.flags.contains("hold"):  // stays in the violet (--navy: in Autopilot), to compare and measure
            at(0.3) { m.setLabel("Working", detail: "Looking it up"); if args.flags.contains("navy") { m.autopilot = true } else { m.beginLookup() } }
        case "lookup":  // the question, the violet while it looks it up, and the answer, as they really come; --then-autopilot: then the mouse
            at(0.3) { m.setLabel("Listening"); m.transcript("can you look up the cheapest approved", final: false) }
            at(1.6) { m.microphoneOpen = false; m.set(state: .thinking); m.transcript("Can you look up the cheapest approved camera?") }
            at(2.0) { m.setLabel("Working", detail: "Looking it up"); if args.flags.contains("navy") { m.autopilot = true } else { m.beginLookup() } }
            for (t, words) in [(4.4, "Searching"), (6.0, "Reading the pages"), (7.6, "Writing the answer")] {
                at(t) { m.setLabel("Working", detail: words) }
            }
            if args.flags.contains("then-autopilot") {
                at(10.4) { m.autopilot = true; m.endLookup(); m.setLabel("Working", detail: "Opening Calendar") }
                at(13.4) { m.set(state: .done); m.finish("Added it to your calendar"); m.autopilot = false }
            } else {
                at(10.4) {
                    m.setLabel("Working"); m.endLookup(); m.autopilot = false
                    m.answer("The cheapest one is a small box camera:\n- About 2,000 dollars without a lens\n- It records in 10 bits\n\nThe lens is extra.", sources: [.init(name: "example.com", url: "https://example.com")])
                    m.set(state: .done)
                }
                at(10.5) { m.setLabel("Listening") }
            }
        case "asked":  // the words go into the dots, and those say at once what it does
            at(0.3) { m.setLabel("Listening"); m.transcript("open youtube", final: false) }
            at(1.0) { m.microphoneOpen = false; m.set(state: .thinking) }
            at(1.2) { m.transcript("Open YouTube."); m.setLabel("Working", detail: "Opening YouTube") }
        case "activity" where args.flags.contains("hover"):
            for i in 0..<4 { at(1.4 + 2 * Double(i)) { m.showsActivity = i % 2 == 0 || i == 3 } }
            fallthrough
        case "activity":  // what it is working on: a bounce into the words with each, and back into the dots
            let hover = args.flags.contains("hover")
            at(0.2) { m.autopilot = true; m.setLabel("Thinking") }
            for (i, words) in ["Working out what to do", "Opening YouTube", "Reading 3 of 8", "Writing the abstract"].enumerated() {
                at(hover ? 0.4 + 2 * Double(i) : [0.9, 4.2, 5.2, 8.4][i]) { m.autopilot = true; m.setLabel("Working", detail: words) }
            }
        case "placeholders":  // the words stay over what is only being worked out, then pop into the first thing done
            at(0.3) { m.setLabel("Listening"); m.transcript("can you play me a video that I have not watched yet", final: false) }
            at(1.5) { m.microphoneOpen = false; m.set(state: .thinking); m.transcript("Can you play me a video that I have not watched yet?") }
            at(1.55) { m.setLabel("Working", detail: "Working out what to do") }
            at(2.6) { m.setLabel("Working", detail: "Working out which video it is") }
            at(4.3) { m.setLabel("Working", detail: "Searching YouTube") }
            at(6.6) { m.setLabel("Working", detail: "Clicking “Unwatched”") }
        case "answer":  // a written answer in the corner box
            at(0.4) { m.setLabel("Thinking") }
            if let name = args.options["sample"] {
                let samples = MainActor.assumeIsolated { AnswerSamples.all() }
                guard let s = samples.first(where: { $0.name == name }) else { print(samples.map(\.name).joined(separator: " ")); exit(2) }
                at(1.5) { m.setLabel("Listening"); m.answer(s.text, sources: s.sources, pictures: s.pictures) }
                break
            }
            at(1.5) {
                m.setLabel("Listening")
                m.answer("## Great Depression\nIt began with the **stock market crash** of October 1929 and lasted until about 1939.\n- One in four Americans lost their job\n- Thousands of banks closed, and many families lost their savings\n1. The New Deal created jobs\n2. War production ended it")
            }
        case "ask":  // the questions of a form, with buttons
            at(0.4) {
                m.microphoneOpen = false
                m.set(state: .idle)
                m.ask([FormQuestion(question: "Have you applied to this company before?", choices: ["Yes", "No"]),
                       FormQuestion(question: "Which of these describes your work authorization?", choices: ["I am authorized to work permanently in the country", "I am authorized to work for a limited time", "I need sponsorship"]),
                       FormQuestion(question: "What are you most proud of?")])
            }
            if let step = args.options["step"].flatMap(Int.init) { for i in 0..<step { at(1 + Double(i) * 0.3) { m.pick("Yes") } } }
        case "paused":
            at(0.6) { m.setLabel("Paused") }
        case "error":
            at(0.6) { m.showError("Can't find Search") }
        case "done":
            at(0.2) { m.fly(to: button); card.query = "Jev" }
            at(1.3) { card.result = "Results for Jev"; m.set(state: .done); m.say("Found Jev. One result.") }
        default:  // the whole sequence
            at(0.3) { m.setLabel("Listening"); m.transcript("search for Jev") }
            at(2.0) { m.setLabel("Thinking") }
            at(3.0) { m.setLabel("Working", detail: "Typing in Search"); m.fly(to: field) }
            at(4.4) { card.query = "Jev"; m.fly(to: button) }
            at(5.6) { m.requestConfirm(id: "demo", summary: "Press Search", countdown: 3) }
            m.onConfirm = { _, ok in
                if ok {
                    card.result = "Results for Jev"
                    m.set(state: .done)
                    m.say("Found Jev. One result.")
                }
            }
            at(9.5) { m.answerConfirm(true) }
        }
        finish(after: seconds)
        app.run()
    }

    static func window(_ rect: NSRect) -> NSPanel {
        let w = NSPanel(contentRect: rect, styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        w.isOpaque = true
        w.hasShadow = false
        w.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        w.level = .floating
        return w
    }

    static func writeFrame(_ w: NSWindow, _ args: Args) {
        let mainH = CGDisplayBounds(CGMainDisplayID()).height
        let f = w.frame
        let s = String(format: "%.0f,%.0f,%.0f,%.0f", f.minX, mainH - f.maxY, f.width, f.height)
        print("stage \(s)")
        if let path = args.options["frame-file"] { try? s.write(toFile: path, atomically: true, encoding: .utf8) }
    }

    static func finish(after s: Double) {
        DispatchQueue.main.asyncAfter(deadline: .now() + s) { exit(0) }
    }
}
