import AppKit
import TantisClient
import TantisCore
import SwiftUI

/// The pointing look and mark without a brain, to try them on real apps and to keep looks for replays.
enum Point {
    static func run(_ args: Args) {
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        if let theme = args.options["theme"] { app.appearance = NSAppearance(named: theme == "dark" ? .darkAqua : .aqua) }
        if args.flags.contains("demo") { PointDemo.run(args) }
        if let mark = args.options["mark"] {
            let n = mark.split(separator: ",").compactMap { Int($0) }
            guard n.count == 4 else { fail("--mark takes X,Y,W,H in global points") }
            let marks = PointMarks()
            marks.visibleToCapture = args.flags.contains("capture")
            let seconds = Double(args.options["seconds"] ?? "8") ?? 8
            marks.show(PointShow(id: "p", marks: [PointMark(x: n[0], y: n[1], w: n[2], h: n[3], label: args.options["label"])], seconds: seconds))
            RunLoop.main.run(until: Date().addingTimeInterval(seconds + 0.3))
            return
        }
        Task {
            let t0 = Date()
            let q = PointQuery(query_id: "probe", names: args.app.map { $0.split(separator: "|").map(String.init) },
                               words: args.flags.contains("words"), picture: args.flags.contains("picture"), light: args.flags.contains("light"))
            var result = await PointLook.look(q)
            let ms = Int(Date().timeIntervalSince(t0) * 1000)
            if let out = args.options["out"], let pic = result.picture, let data = Data(base64Encoded: pic) {
                try? data.write(to: URL(fileURLWithPath: out + ".jpg"))
                result.picture = nil
            }
            let data = (try? JSONEncoder().encode(result)) ?? Data()
            if let out = args.options["out"] { try? data.write(to: URL(fileURLWithPath: out)) }
            FileHandle.standardOutput.write(Data("app=\(result.app ?? "-") front=\(result.front) elements=\(result.elements.count) menus=\(result.menus?.count ?? 0) words=\(result.words?.count ?? 0) ms=\(ms)\n".utf8))
            exit(0)
        }
        app.run()
    }
}

/// `tantis-client point --demo [--stage light|dark|busy] [--theme light|dark] [--seconds N] [--frame-file PATH]`
///
/// The mark as it is really drawn, over a stage that covers the main display, so that a screenshot holds only Tantis: a
/// small control in the middle, one in each corner and a wide one. `screencapture -R` with the frame in --frame-file.
enum PointDemo {
    static var keep: [AnyObject] = []

    static func run(_ args: Args) -> Never {
        let screen = NSScreen.main!.frame
        let page = args.options["stage"] ?? "light"
        let stage = NSWindow(contentRect: screen, styleMask: [.borderless], backing: .buffered, defer: false)
        stage.level = .screenSaver - 2
        stage.ignoresMouseEvents = true
        let w = screen.width, h = screen.height
        // Where the pretend controls are, from the top left.
        let spots: [(CGRect, String)] = [
            (CGRect(x: w * 0.5 - 40, y: h * 0.42, width: 80, height: 28), "Render"),
            (CGRect(x: 2, y: 2, width: 44, height: 22), "File > Export"),
            (CGRect(x: w - 34, y: 4, width: 30, height: 30), "Share"),
            (CGRect(x: 6, y: h - 30, width: 26, height: 24), "Media"),
            (CGRect(x: w - 130, y: h - 44, width: 124, height: 40), "Add to Render Queue"),
        ]
        stage.contentView = NSHostingView(rootView: PointStage(page: page, controls: spots.map(\.0)))
        stage.orderFrontRegardless()
        let seconds = Double(args.options["seconds"] ?? "6") ?? 6
        let top = CGDisplayBounds(CGMainDisplayID()).height - screen.maxY
        let marks = PointMarks()
        marks.visibleToCapture = true
        keep = [stage, marks]
        if let path = args.options["frame-file"] { try? "\(Int(screen.minX)),\(Int(top)),\(Int(w)),\(Int(h))".write(toFile: path, atomically: true, encoding: .utf8) }
        // Five at once here; the app shows four at most.
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) {
            marks.show(PointShow(id: "a", marks: spots.prefix(4).map { PointMark(x: Int($0.0.minX), y: Int($0.0.minY + top), w: Int($0.0.width), h: Int($0.0.height), label: $0.1) }, seconds: seconds))
            let second = PointMarks()
            second.visibleToCapture = true
            let s = spots[4]
            second.show(PointShow(id: "b", marks: [PointMark(x: Int(s.0.minX), y: Int(s.0.minY + top), w: Int(s.0.width), h: Int(s.0.height), label: s.1)], seconds: seconds))
            keep.append(second)
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + seconds + 1) { exit(0) }
        NSApplication.shared.run()
        exit(0)
    }
}

struct PointStage: View {
    let page: String
    let controls: [CGRect]

    var body: some View {
        let dark = page == "dark"
        ZStack(alignment: .topLeading) {
            Rectangle().fill(dark ? Color(red: 0.11, green: 0.11, blue: 0.13) : .white)
            if page == "busy" {
                Text(String(repeating: "Timeline 01:00:08:12  Inspector  Effects  Media Pool  Mixer  Nodes  Curves  ", count: 260))
                    .font(.system(size: 11)).foregroundColor(Color(white: 0.75))
                    .background(LinearGradient(colors: [.orange, .blue, .black, .green, .white], startPoint: .topLeading, endPoint: .bottomTrailing))
            }
            ForEach(Array(controls.enumerated()), id: \.offset) { _, r in
                RoundedRectangle(cornerRadius: 5).fill(dark ? Color(white: 0.24) : Color(white: 0.9))
                    .frame(width: r.width, height: r.height).offset(x: r.minX, y: r.minY)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .ignoresSafeArea()
    }
}
