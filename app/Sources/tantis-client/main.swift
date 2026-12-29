import AppKit
import TantisClient
import TantisCore

// tantis-client: headless Tantis client. Same stack as the app, no menu-bar UI.
//
//   tantis-client connect [--brain URL] [--mode background|dry-run|drive|guide] [--target-app NAME] [--capture screen|app]
//               [--confirmations on|off] [--fps 4] [--text "task"] [--overlay [--no-buddy] [--filmed yes]] [--drive-consent] [--once SECONDS]
//               [--tts system|openai|off]
//               [--live [--live-provider gemini-live:gemini-4-live] [--speak]]
//   tantis-client act [--mode ...] [--target-app NAME] LINE...      run lines locally (no brain)
//   tantis-client ax --app NAME [--depth N]                         print the AX tree
//   tantis-client locate --app NAME --id IDENT [--in-app-frame] [--rect]   element center (or x y w h) in frame pixels
//   tantis-client read --app NAME --id IDENT                        element value or title
//   tantis-client elements --app NAME [--mode ...] [LINE...]        the element table; run `press #N` lines on it
//   tantis-client page URL                                          a public web page's DOM, as page.read sends it
//   tantis-client overlay-demo [--seconds N] [--state all|...]      show the overlay states
//   tantis-client draw-shots --fixture PNG [--fixture-dark PNG] --out DIR   render every drawing offscreen
//   tantis-client doctor                                            permissions and displays
//   tantis-client update check|install|brain|rollback --app APP [--profile DIR] [--python PY]   built-in updates, no UI

struct Args {
    var positional: [String] = []
    var options: [String: String] = [:]
    var flags: Set<String> = []

    init(_ argv: [String]) {
        var i = 0
        let flagNames: Set<String> = ["overlay", "drive-consent", "json", "no-capture", "help", "no-ax", "sheet", "in-app-frame", "full-display", "live", "speak", "rect", "no-buddy", "page", "hover", "words", "picture", "light", "demo", "capture", "hold", "navy", "then-autopilot"]
        while i < argv.count {
            let a = argv[i]
            if a.hasPrefix("--") {
                let key = String(a.dropFirst(2))
                if let eq = key.firstIndex(of: "=") {
                    options[String(key[..<eq])] = String(key[key.index(after: eq)...])
                } else if flagNames.contains(key) {
                    flags.insert(key)
                } else if i + 1 < argv.count {
                    options[key] = argv[i + 1]
                    i += 1
                } else {
                    flags.insert(key)
                }
            } else {
                positional.append(a)
            }
            i += 1
        }
    }

    func mode(default d: InputMode = .dryRun) -> InputMode {
        guard let m = options["mode"] else { return d }
        guard let mode = InputMode(rawValue: m) else { fail("unknown mode '\(m)' (dry-run|background|drive|guide)") }
        return mode
    }

    var app: String? { options["app"] ?? options["target-app"] }
}

let usage = """
usage: tantis-client <command> [options]
  connect       stream to a brain and execute its commands
  act           run command lines locally, no brain
  ax            print an app's accessibility tree
  locate        print an element's center in frame pixels
  read          print an element's value
  elements      print the element table the client sends; act on it by id
  page          print a public web page's DOM, scripts run
  point         look at an app for pointing, or show a mark
  overlay-demo  show the overlay states (companion, bubble, pill, ink)
  draw-shots    render every drawing over FixtureApp offscreen (PNG files)
  doctor       check permissions and displays
  update       check, download, install or roll back an update
"""

var argv = Array(CommandLine.arguments.dropFirst())
guard let sub = argv.first else {
    print(usage)
    exit(2)
}
argv.removeFirst()
let args = Args(argv)

switch sub {
case "ax":
    guard let app = args.app else { fail("ax needs --app") }
    Probe.dump(app: app, depth: Int(args.options["depth"] ?? "12") ?? 12)
case "locate":
    guard let app = args.app, let id = args.options["id"] else { fail("locate needs --app and --id") }
    let appFrame = args.flags.contains("in-app-frame")
    if args.flags.contains("rect") {
        let r = Probe.locateRect(app: app, id: id, appFrame: appFrame)
        print("\(r.x) \(r.y) \(r.w) \(r.h)")
    } else {
        let r = Probe.locate(app: app, id: id, appFrame: appFrame)
        print("\(r.x) \(r.y)")
    }
case "read":
    guard let app = args.app, let id = args.options["id"] else { fail("read needs --app and --id") }
    print(Probe.read(app: app, id: id))
case "act":
    if args.positional.isEmpty { fail("act needs at least one command line") }
    let mode = args.mode()
    if mode == .drive { fail("act refuses drive mode; use the app with explicit consent") }
    Probe.act(lines: args.positional, mode: mode, app: args.app, preferAX: !args.flags.contains("no-ax"))
case "hit":
    // tantis-client hit --app NAME X Y (frame pixels): what AX sees at a point.
    guard let app = args.app, args.positional.count == 2, let x = Double(args.positional[0]), let y = Double(args.positional[1]) else {
        fail("hit needs --app NAME X Y")
    }
    let root = AXNode.application(pid: Probe.app(app).processIdentifier)
    let g = Displays.mapping(for: Displays.main).toGlobal(x, y)
    let p = CGPoint(x: g.x, y: g.y)
    print("global \(Probe.fmt(p))")
    print("hit test: \(root.element(at: p)?.description ?? "nil")")
    if let n = root.elementOrDeepest(at: p) {
        print("refined:  \(n.description) actions=\(n.actions) focusSettable=\(n.isSettable(kAXFocusedAttribute))")
    }
case "elements":
    // tantis-client elements --app NAME [--mode dry-run|background] ['press #2' ...]
    guard let app = args.app else { fail("elements needs --app") }
    let mode = args.mode()
    if mode == .drive { fail("elements refuses drive mode") }
    if args.flags.contains("json") || args.flags.contains("form") {  // what the brain gets for ax.query
        Probe.query(app: app, form: args.flags.contains("form"))
        break
    }
    if args.flags.contains("text") {
        Probe.text(app: app)
        break
    }
    if args.flags.contains("page") {
        Probe.page(app: app)
        break
    }
    Probe.elements(app: app, lines: args.positional, mode: mode)
case "page":
    guard let url = args.positional.first else { fail("page needs a URL") }
    MainActor.assumeIsolated { Probe.read(page: url) }
case "point":
    // tantis-client point [--app NAME] [--words] [--picture] [--light] [--out FILE]: one look, as point.query sends it
    // tantis-client point --mark X,Y,W,H [--label TEXT] [--seconds N]: the ring of an answer
    Point.run(args)
case "words":
    // tantis-client words picture.jpg: what text recognition finds in it
    guard let picture = args.positional.first else { fail("words needs a picture") }
    Probe.words(picture: picture)
case "doctor":
    Doctor.run()
case "connect":
    // "connect --help" went to the brain of the running app and stayed there.
    if CommandLine.arguments.contains(where: { ["-h", "--help"].contains($0) }) {
        print(usage)
        exit(0)
    }
    Connect.run(args)
case "overlay-demo":
    OverlayDemo.run(args)
case "draw-shots":
    DrawShotsCommand.run(args)
case "update":
    UpdateCommand.run(args)
case "-h", "--help", "help":
    print(usage)
default:
    print(usage)
    exit(2)
}
