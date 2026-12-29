import AppKit
import SwiftUI
import TantisCore

/// Answers to look at (28 December 2026): `tantis-client overlay-demo --state answer --sample NAME`
/// shows one with the real glass, `--shots DIR` draws them all off screen, on a stand-in for the glass.
@MainActor
public enum AnswerSamples {
    public struct Sample {
        public var name: String
        public var text: String
        public var sources: [SayEvent.Source] = []
        public var pictures = false
        public var shown: Int?
        /// How far down a long one is read, in points.
        public var scrolled: CGFloat = 0
    }

    static func source(_ names: String...) -> [SayEvent.Source] { names.map { SayEvent.Source(name: $0) } }

    public static let fire = "To make a fire, clear a safe spot, gather tinder, kindling, and firewood, stack them for airflow, light the tinder, feed the fire, and extinguish it safely.\n- Prep the Spot & Safety: Check local rules, clear a pit, keep water, a shovel, and gloves handy, and never leave a fire unattended.\n- Gather Three Fuel Sizes: Tinder (dry grass, shredded bark, cotton), Kindling (thin sticks up to thumb-size), Firewood (split, seasoned logs).\n- Stack for Airflow: Teepee, Log cabin, or Upside-down pyramid, placing tinder in the center and kindling around it.\n- Light, Feed, and Put It Out: Ignite the tinder, blow gently, add kindling then larger logs, and extinguish by dousing with water, stirring, and checking for coolness."
    public static let camera = "The cheapest Netflix-approved camera is typically the Panasonic Lumix BGH1, listed at about $1,999 new/body-only.\n- Panasonic Lumix BGH1 is the lowest entry point on Netflix's approved list.\n- It is a box-style cinema camera that often requires additional cage, rigging, and external monitoring ($500–$1,000+ extra).\n- Used Sony FS7 / FS7 II and Blackmagic URSA Mini 4.6K also appear in the $2,000–$4,000 range.\n- The Panasonic Lumix S1H is a full-frame hybrid alternative, usually $2,500–$4,000.\n- Canon EOS R5 C / Sony FX3 are higher-tier compact options, $3,000–$4,300+.\n- Confirm current approval status on Netflix Studio Partner Cameras & Image Capture before purchasing."

    static func bullets(_ n: Int) -> String {
        let all = ["Water the soil, not the leaves", "Morning is the best time, before the sun is high", "Pots dry out faster than beds", "Stick a finger in: dry to the knuckle means water", "Mulch keeps the ground damp for days", "Seedlings need little and often", "Tomatoes like a steady supply", "Herbs from dry places want less", "Rain under 5 mm hardly counts", "A saucer of standing water rots roots", "Collect rain in a barrel", "Group thirsty plants together", "Shade cloth helps in a heat wave", "Feed only when the soil is damp", "Check again in the evening"]
        return "Here is how to keep a small garden watered through a hot summer.\n" + all.prefix(n).map { "- " + $0 }.joined(separator: "\n")
    }

    /// A made picture of the given size, in a file; `clear`: a disc on nothing.
    static func picture(_ name: String, _ w: Int, _ h: Int, hue: CGFloat, clear: Bool = false) -> String {
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("tantis-sample-\(name).png")
        guard let c = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                                bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { return url.path }
        func colour(_ h: CGFloat, _ b: CGFloat) -> CGColor { NSColor(hue: h, saturation: 0.55, brightness: b, alpha: 1).usingColorSpace(.sRGB)!.cgColor }
        let size = CGFloat(min(w, h))
        if clear {
            c.setFillColor(colour(hue, 0.85))
            c.fillEllipse(in: CGRect(x: CGFloat(w) / 2 - size * 0.45, y: CGFloat(h) / 2 - size * 0.45, width: size * 0.9, height: size * 0.9))
        } else {
            let g = CGGradient(colorsSpace: nil, colors: [colour(hue, 0.95), colour(hue + 0.12, 0.45)] as CFArray, locations: [0, 1])!
            c.drawLinearGradient(g, start: CGPoint(x: 0, y: h), end: CGPoint(x: w, y: 0), options: [])
            c.setFillColor(CGColor(gray: 1, alpha: 0.75))
            c.fillEllipse(in: CGRect(x: CGFloat(w) * 0.68, y: CGFloat(h) * 0.62, width: size * 0.18, height: size * 0.18))
            c.setFillColor(colour(hue + 0.2, 0.3))
            c.move(to: .zero)
            c.addLine(to: CGPoint(x: CGFloat(w) * 0.35, y: CGFloat(h) * 0.5))
            c.addLine(to: CGPoint(x: CGFloat(w) * 0.75, y: 0))
            c.fillPath()
        }
        if let image = c.makeImage() { try? DrawShots.writePNG(image, to: url) }
        return url.path
    }

    public static func all() -> [Sample] {
        let wide = picture("wide", 1600, 500, hue: 0.55), tall = picture("tall", 500, 900, hue: 0.02), square = picture("square", 800, 800, hue: 0.3)
        let tiny = picture("tiny", 48, 48, hue: 0.12), clear = picture("clear", 600, 400, hue: 0.75, clear: true)
        func shot(_ alt: String, _ path: String) -> String { "![\(alt)](\(path))" }
        return [
            Sample(name: "fire", text: fire, sources: source("scoutlife.org")),
            Sample(name: "camera", text: camera, sources: source("google.com")),
            Sample(name: "word", text: "Yes.", sources: source("wikipedia.org")),
            Sample(name: "line", text: "The next total solar eclipse is on 2 August 2027.", sources: source("nasa.gov")),
            Sample(name: "lead", text: "Honey does not spoil because it holds very little water and is slightly acidic. Bacteria cannot grow in it. Sealed, it keeps for years; if it turns grainy, warm the jar gently in a bowl of water."),
            Sample(name: "bullets3", text: bullets(3), sources: source("rhs.org.uk", "gardenersworld.com", "almanac.com")),
            Sample(name: "bullets7", text: bullets(7)),
            Sample(name: "bullets15", text: bullets(15), sources: source("The Royal Horticultural Society's advice on watering wisely", "University of Minnesota Extension, Yard and Garden", "almanac.com")),
            Sample(name: "scrolled", text: bullets(15), sources: source("rhs.org.uk"), scrolled: 45),
            Sample(name: "nested", text: "Pack for three kinds of weather.\n- Warm days:\n  - A light shirt that dries fast\n  - A hat with a brim\n- Cold nights:\n  - A fleece\n  - Dry socks kept only for sleeping in\n- Rain: a shell with a hood, not an umbrella"),
            Sample(name: "howto", text: "To export a PDF, open the file and follow these steps.\n1. Choose **File**, then **Export as PDF**.\n2. Pick a quality: Best for print, Reduced for mail.\n3. Name the file and choose a folder.\n4. Press `⌘ Return` to save.\n5. Open it once to check the page breaks.\n6. Send it.\n7. Keep the original.\n8. Done.\n9. Really done.\n10. Close the window when the progress bar has finished."),
            Sample(name: "headings", text: "## Making bread\nFour things and some patience.\n### What you need\n- Flour: 500 g\n- Water: 350 g\n- Salt: 10 g\n- Yeast: 3 g\n### What you do\n1. Mix and rest for an hour.\n2. Fold, then leave overnight.\n---\nBake at 240 °C in a lidded pot."),
            Sample(name: "runon", text: "Before you leave, check the basics: - Passport: valid six months past your return. - Tickets: saved offline. - Plugs: one adapter for each device. From there, budget $500–$1,000 and 2 - 3 spare days."),
            Sample(name: "code", text: "Use this to find the large files.\n```\nfind . -type f -size +100M -exec ls -lh {} \\; | awk '{ print $5, $9 }'\n# sorted:\ndu -ah . | sort -rh | head -20\n```\nThe `-h` flag writes sizes in words people read."),
            Sample(name: "url", text: "The form is on the library's site.\n- Address: https://www.example.org/services/membership/apply/online-form?branch=central&language=en&source=answer\n- A long name: Donaudampfschifffahrtsgesellschaftskapitänskajütenschlüsselanhänger"),
            Sample(name: "table", text: "Three common sizes compare like this.\n| Paper | Width | Height |\n|---|---|---|\n| A4 | 210 mm | 297 mm |\n| Letter | 216 mm | 279 mm |\n| Legal | 216 mm | 356 mm |", sources: source("iso.org")),
            Sample(name: "widetable", text: "The two plans differ mostly in storage.\n| Plan | Price each month | What is included in it |\n|---|---|---|\n| Basic | $3 | 100 GB of storage and one device at a time |\n| Family | $11 | 2 TB shared by up to six people, with shared albums |"),
            Sample(name: "hebrew", text: "כדי להכין תה טוב צריך מים טריים וסבלנות.\n- להרתיח: מים טריים בלבד\n- לחלוט: שלוש עד חמש דקות\n1. לחמם את הקנקן\n2. להוסיף את העלים", sources: source("example.co.il")),
            Sample(name: "german", text: "Die Geschwindigkeitsbegrenzung hängt von der Straße ab.\n- Ortschaften: fünfzig Kilometer pro Stunde, in Wohngebieten häufig nur dreißig\n- Bundesautobahnen: Richtgeschwindigkeit einhundertdreißig, Straßenverkehrsordnung beachten"),
            Sample(name: "img-wide", text: shot("A lake at dusk", wide), pictures: true),
            Sample(name: "img-tall", text: "The lighthouse, seen from the pier.\n" + shot("A lighthouse", tall), sources: source("example.org"), pictures: true),
            Sample(name: "img-tiny", text: "The icon to look for is this one.\n" + shot("The icon", tiny) + "\nIt sits at the right of the toolbar.", pictures: true),
            Sample(name: "img-clear", text: "The logo has no background.\n" + shot("A round mark", clear), pictures: true),
            Sample(name: "img-row", text: "Three views of the same place.\n" + shot("Lake", wide) + "\n" + shot("Tower", tall) + "\n" + shot("Hill", square) + "\n- Lake: from the south shore\n- Tower: built in 1820", sources: source("example.org"), pictures: true),
            Sample(name: "img-between", text: "A wrap fold has two halves.\n- First: fold the lower edge up\n" + shot("Step one", square) + "\n- Then: tuck in the sides\n" + shot("Step two", wide) + "\n- Last: roll it tight", pictures: true),
            Sample(name: "img-failed", text: "This is what it looks like.\n" + shot("A red kite over a field", "/nowhere/missing.png") + "\nThe tail is forked.", pictures: true),
            Sample(name: "img-untrusted", text: "Here is the chart you asked about.\n![Sales by month](https://example.org/p.png?d=secret)\nIt rises in spring."),
            Sample(name: "halfway", text: fire, sources: source("scoutlife.org"), shown: 44),
        ]
    }

    /// The box as it is, its words on a stand-in for the glass, over a dark, a light and a busy page.
    /// The busy one is sharp here; the real glass blurs it.
    struct Stage: View {
        let content: ChatBoxContent
        let dark: Bool
        /// 0 plain dark, 1 plain light, 2 busy.
        let page: Int

        var body: some View {
            ZStack(alignment: .topTrailing) {
                backdrop
                ChatBox(content: content).lines
                    .foregroundStyle(Theme.Palette.ink)
                    .shadow(color: (dark ? Color.black : .white).opacity(0.5), radius: 1.5)
                    .background(ChatBox.shape.fill(dark ? Color.black.opacity(page == 2 ? 0.62 : 0.28) : Color.white.opacity(page == 2 ? 0.72 : 0.45)))
                    .overlay(ChatBox.shape.strokeBorder(Color.white.opacity(dark ? 0.18 : 0.6), lineWidth: 0.75))
                    .clipShape(ChatBox.shape)
                    .padding(16)
            }
            .frame(width: 420, height: 480, alignment: .topTrailing)
            .environment(\.colorScheme, dark ? .dark : .light)
        }

        @ViewBuilder var backdrop: some View {
            switch page {
            case 0: Color(white: 0.13)
            case 1: Color(white: 0.93)
            default:
                Canvas { c, size in
                    c.fill(Path(CGRect(origin: .zero, size: size)), with: .color(Color(white: dark ? 0.35 : 0.75)))
                    for i in 0..<14 {
                        let hue = Double(i * 37 % 100) / 100
                        c.fill(Path(roundedRect: CGRect(x: Double(i * 83 % 380) - 30, y: Double(i * 131 % 470), width: 130, height: 56), cornerRadius: 8),
                               with: .color(Color(hue: hue, saturation: 0.7, brightness: dark ? 0.6 : 0.95)))
                    }
                    for y in stride(from: 6.0, to: size.height, by: 17) {
                        c.draw(Text(String(repeating: "The quick brown fox jumps over the lazy dog. ", count: 2)).font(.system(size: 13)).foregroundColor(dark ? .white : .black),
                               at: CGPoint(x: 0, y: y), anchor: .topLeading)
                    }
                }
            }
        }
    }

    static func content(_ s: Sample) -> ChatBoxContent {
        ChatBoxContent(reply: s.text, written: true, sources: s.sources, pictures: s.pictures, shown: s.shown)
    }

    static func picture<V: View>(_ view: V, size: CGSize, scrolled: CGFloat, window: NSWindow) -> CGImage? {
        let host = NSHostingView(rootView: view)
        host.frame = CGRect(origin: .zero, size: size)
        window.contentView = host
        func spin(_ s: Double) { RunLoop.main.run(until: Date().addingTimeInterval(s)) }
        spin(0.12)
        if scrolled > 0 {
            func find(_ v: NSView) -> NSScrollView? { (v as? NSScrollView) ?? v.subviews.lazy.compactMap(find).first }
            if let scroll = find(host) {
                scroll.contentView.scroll(to: CGPoint(x: 0, y: scrolled))
                scroll.reflectScrolledClipView(scroll.contentView)
                spin(0.2)
            }
        }
        guard let rep = host.bitmapImageRepForCachingDisplay(in: host.bounds) else { return nil }
        host.cacheDisplay(in: host.bounds, to: rep)
        return rep.cgImage
    }

    /// One PNG for each sample (dark page, light page, busy dark, busy light side by side),
    /// and contact-dark.png and contact-light.png with all of them.
    public static func shots(to dir: URL, only: String? = nil) throws {
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        _ = NSApplication.shared
        let size = CGSize(width: 420, height: 480)
        let window = NSWindow(contentRect: CGRect(origin: CGPoint(x: -4000, y: -4000), size: size), styleMask: .borderless, backing: .buffered, defer: false)
        let samples = all().filter { only == nil || $0.name.hasPrefix(only!) }
        for s in samples {
            for case .image(_, let address) in AnswerBlock.parse(s.text) where s.pictures {
                if let data = FileManager.default.contents(atPath: address), let image = AnswerImages.decode(data) { AnswerImages.shared.put(address, .ready(image)) }
            }
        }
        var tiles: [Bool: [(String, CGImage)]] = [:]
        for s in samples {
            var four: [CGImage] = []
            for (dark, page) in [(true, 0), (false, 1), (true, 2), (false, 2)] {
                window.appearance = NSAppearance(named: dark ? .darkAqua : .aqua)
                guard let image = picture(Stage(content: content(s), dark: dark, page: page), size: size, scrolled: s.scrolled, window: window) else { continue }
                four.append(image)
                if page != 2 { tiles[dark, default: []].append((s.name, image)) }
            }
            try save(HStack(spacing: 6) { ForEach(0..<four.count, id: \.self) { Image(decorative: four[$0], scale: 2).resizable().frame(width: 420, height: 480) } },
                     size: CGSize(width: 1698, height: 480), to: dir.appendingPathComponent(s.name + ".png"))
        }
        for (dark, all) in tiles {
            let columns = 6, rows = (all.count + columns - 1) / columns
            let sheet = VStack(alignment: .leading, spacing: 4) {
                ForEach(0..<rows, id: \.self) { r in
                    HStack(spacing: 4) {
                        ForEach(r * columns..<min(all.count, (r + 1) * columns), id: \.self) { i in
                            VStack(spacing: 0) {
                                Text(all[i].0).font(.system(size: 14, weight: .semibold)).foregroundStyle(.black)
                                Image(decorative: all[i].1, scale: 2).resizable().frame(width: 420, height: 480)
                            }
                        }
                    }
                }
            }
            .background(Color.white)
            try save(sheet, size: CGSize(width: columns * 424, height: rows * 501), scale: 1, to: dir.appendingPathComponent("contact-\(dark ? "dark" : "light").png"))
        }
    }

    private static func save<V: View>(_ view: V, size: CGSize, scale: CGFloat = 2, to url: URL) throws {
        if let image = DrawShots.render(view, size: size, scale: scale) { try DrawShots.writePNG(image, to: url) }
    }
}
