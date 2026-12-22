import AppKit
import QwenFallCore
import SwiftUI

/// Sizes shared by the renderer and the click test, so a click lands on what
/// is drawn.
enum DrawMetrics {
    static let labelFont = NSFont.systemFont(ofSize: 12.5, weight: .semibold)
    static let textFont = NSFont.systemFont(ofSize: 15, weight: .semibold)
    static let cardFont = NSFont.systemFont(ofSize: 12.5, weight: .regular)
    static let badge: CGFloat = 26
    static let close: CGFloat = 18
    static let cardWidth: CGFloat = 260
    static let answerWidth: CGFloat = 380
    static let answerMaxHeight: CGFloat = 420
    /// The "QwenFall" header line on note and answer cards.
    static let cardHeader: CGFloat = 20

    static func textSize(_ s: String, font: NSFont, width: CGFloat = 1000) -> CGSize {
        let r = (s as NSString).boundingRect(with: CGSize(width: width, height: 2000),
                                             options: [.usesLineFragmentOrigin, .usesFontLeading],
                                             attributes: [.font: font])
        return CGSize(width: ceil(r.width), height: ceil(r.height))
    }

    /// A label pill's frame, its top centred under `anchor` (global points).
    static func labelRect(_ text: String, icon: String?, at anchor: CGPoint) -> CGRect {
        let t = textSize(text, font: labelFont, width: 280)
        let w = t.width + 24 + (icon == nil ? 0 : 18), h = max(24, t.height + 10)
        return CGRect(x: anchor.x - w / 2, y: anchor.y, width: w, height: h)
    }

    /// Where a shape's label goes (the pill's top centre): beside the shape
    /// when there is room on the display, else under it, else over it. Beside
    /// covers the least of the app: lists and forms run down, not across.
    static func labelAnchor(for item: DrawItem, bounds: CGRect?) -> CGPoint {
        let p = item.place
        let size = labelRect(item.spec.text ?? "", icon: nil, at: .zero).size
        switch item.spec.shape {
        case .arrow, .line:
            let a = p.points.first ?? p.anchor, b = p.points.last ?? p.anchor
            // At the tail, away from the head.
            let up = a.y <= b.y
            return CGPoint(x: a.x, y: up ? a.y - size.height - 8 : a.y + 8)
        case .step:
            // Left of the badge (the margin, or outside the window), else right of it.
            let left = CGPoint(x: p.anchor.x - DrawMetrics.badge / 2 - 6 - size.width / 2, y: p.anchor.y - size.height / 2)
            if bounds.map({ left.x - size.width / 2 >= $0.minX + 8 }) ?? true { return left }
            return CGPoint(x: p.anchor.x + DrawMetrics.badge / 2 + 6 + size.width / 2, y: p.anchor.y - size.height / 2)
        default:
            let side = CGPoint(x: p.rect.maxX + 10 + size.width / 2, y: p.rect.midY - size.height / 2)
            if bounds.map({ side.x + size.width / 2 <= $0.maxX - 8 }) ?? true { return side }
            let below = CGPoint(x: p.rect.midX, y: p.rect.maxY + 8)
            if let b = bounds, below.y + size.height + 8 > b.maxY { return CGPoint(x: p.rect.midX, y: p.rect.minY - size.height - 8) }
            return below
        }
    }

    /// A `text` on its own: glass around the words, which start at `p`.
    static func wordsRect(_ text: String, at p: CGPoint) -> CGRect {
        let t = textSize(text, font: textFont)
        return CGRect(x: p.x - 14, y: p.y - t.height / 2 - 7, width: t.width + 30, height: t.height + 14)
    }

    static func cardSize(_ text: String, icon: String?) -> CGSize {
        // Padding 14 + 14 and a little slack (SwiftUI wraps a few points
        // earlier than NSString measures); the icon sits in the header.
        let extra: CGFloat = 28 + 8
        let t = textSize(text, font: cardFont, width: cardWidth - extra)
        return CGSize(width: min(cardWidth + 20, max(120, t.width + extra)), height: t.height + 22 + cardHeader)
    }

    static func answerEstimate(_ text: String) -> CGSize {
        let t = textSize(text, font: NSFont.systemFont(ofSize: 13), width: answerWidth - 28)
        return CGSize(width: answerWidth, height: min(answerMaxHeight, t.height + 60 + 8 * CGFloat(text.filter { $0 == "\n" }.count)))
    }

    /// Where a card or the answer sits, in global points.
    static func cardRect(for item: DrawItem, bounds: CGRect, pointer: CGPoint) -> CGRect {
        let text = item.spec.text ?? ""
        if item.spec.shape == .answer {
            let size = answerEstimate(text)
            let target: CGRect? = item.spec.nums.isEmpty && item.spec.element == nil ? nil
                : (item.onElement ? item.place.rect : CGRect(origin: item.place.anchor, size: .zero))
            return OverlayGeometry.placeCard(size: size, near: target, pointer: pointer, in: bounds)
        }
        let size = cardSize(text, icon: item.spec.icon)
        let a = item.place.anchor
        return OverlayGeometry.placeCard(size: size, near: CGRect(origin: a, size: .zero).insetBy(dx: -1, dy: -1),
                                         pointer: pointer, in: bounds, margin: 8, topInset: 8)
    }

    /// The close button of a drawing: its top-right corner.
    static func closeRect(for item: DrawItem) -> CGRect {
        let p = item.place
        let corner: CGPoint
        switch item.spec.shape {
        case .arrow, .line: corner = p.points.first ?? p.anchor
        case .step, .label, .text: corner = CGPoint(x: p.anchor.x + 14, y: p.anchor.y - 14)
        default: corner = CGPoint(x: p.rect.maxX, y: p.rect.minY)
        }
        return CGRect(x: corner.x - close / 2, y: corner.y - close / 2, width: close, height: close)
    }
}

extension DrawItem {
    var color: Color {
        // The overlay has no orange: a model's "orange" is the clear default too.
        if spec.color != "orange", let c = DrawColor.rgba(spec.color) { return Color(.sRGB, red: c.r, green: c.g, blue: c.b, opacity: c.a) }
        return Theme.Palette.mark
    }

    /// Bullets and icons on a card: the words' colour unless the model chose one.
    var cardAccent: Color { spec.color == nil || spec.color == "orange" ? Theme.Palette.ink : color }

    var lineWidth: CGFloat {
        if let w = spec.width { return CGFloat(w) }
        switch spec.shape {
        case .marker: return 16
        case .arrow: return 3.5
        case .stroke, .pen: return 3.5
        default: return 3
        }
    }

    /// The stroked path of a shape (global points), nil for badges, text and cards.
    var path: Path? {
        let p = place
        switch spec.shape {
        case .box, .highlight:
            return Path(roundedRect: p.rect, cornerRadius: min(8, min(p.rect.width, p.rect.height) / 3))
        case .circle, .ellipse:
            // Start at the top so the pen draws it the way a hand would.
            var path = Path()
            let c = CGPoint(x: p.rect.midX, y: p.rect.midY), rx = p.rect.width / 2, ry = p.rect.height / 2
            let n = 72
            for i in 0...n {
                let a = CGFloat(-Double.pi / 2 + 2 * Double.pi * Double(i) / Double(n))
                let q = CGPoint(x: c.x + rx * cos(a), y: c.y + ry * sin(a))
                if i == 0 { path.move(to: q) } else { path.addLine(to: q) }
            }
            path.closeSubpath()
            return path
        case .line:
            guard let a = p.points.first, let b = p.points.last else { return nil }
            var path = Path()
            path.move(to: a)
            path.addLine(to: b)
            return path
        case .arrow:
            guard let a = p.points.first, let b = p.points.last else { return nil }
            var path = Path()
            path.move(to: a)
            if let c = DrawGeometry.arrowControl(from: a, to: b, straight: spec.straight) {
                path.addQuadCurve(to: b, control: c)
            } else {
                path.addLine(to: b)
            }
            return path
        case .stroke, .pen, .marker:
            guard let first = p.points.first else { return nil }
            var path = Path()
            path.move(to: first)
            for s in Smooth.segments(p.points) { path.addCurve(to: s.end, control1: s.c1, control2: s.c2) }
            return path
        case .erase, .step, .label, .card, .text, .answer:
            return nil
        }
    }

    var isCard: Bool { spec.shape == .card || spec.shape == .answer }
}

/// Every drawing on one display, at one moment. Pure: the live overlay and
/// the screenshot tool render the same view.
struct DrawLayerContent: View {
    let items: [DrawItem]
    let time: Double
    /// The display, in global points.
    let bounds: CGRect
    var hover: String?
    var pointer: CGPoint = .zero
    var reduceMotion = Theme.Motion.reduce
    var onDismiss: (String) -> Void = { _ in }
    var onCardFrame: (String, CGRect) -> Void = { _, _ in }

    var body: some View {
        ZStack(alignment: .topLeading) {
            Color.clear
            Canvas { ctx, _ in
                ctx.translateBy(x: -bounds.minX, y: -bounds.minY)
                for item in items where !item.isCard {
                    DrawRenderer.draw(item, in: &ctx, time: time, bounds: bounds, hover: hover == item.id, reduce: reduceMotion)
                }
                for item in items where item.isCard && (item.spec.element != nil || !item.spec.nums.isEmpty) {
                    DrawRenderer.connector(item, card: DrawMetrics.cardRect(for: item, bounds: bounds, pointer: pointer),
                                           in: &ctx, time: time)
                }
            }
            .allowsHitTesting(false)
            ForEach(items.filter { !$0.isCard }) { item in
                ForEach(Array(DrawRenderer.glass(item, time: time, bounds: bounds, reduce: reduceMotion).enumerated()), id: \.offset) { _, g in
                    GlassLabel(text: g.text, icon: g.icon, font: g.font)
                        .frame(width: g.rect.width, height: g.rect.height)
                        .opacity(g.alpha)
                        .offset(x: g.rect.minX - bounds.minX, y: g.rect.minY - bounds.minY)
                }
            }
            .allowsHitTesting(false)
            ForEach(items.filter(\.isCard)) { item in
                let r = DrawMetrics.cardRect(for: item, bounds: bounds, pointer: pointer)
                let k = item.progress(at: time, reduceMotion: reduceMotion)
                Group {
                    if item.spec.shape == .answer {
                        AnswerCard(text: item.spec.text ?? "", icon: item.spec.icon, accent: item.cardAccent,
                                   onClose: { onDismiss(item.id) })
                    } else {
                        NoteCard(text: item.spec.text ?? "", icon: item.spec.icon, accent: item.cardAccent)
                            .frame(width: r.width, alignment: .leading)
                    }
                }
                .fixedSize(horizontal: false, vertical: true)
                .background(GeometryReader { g in
                    Color.clear.onAppear { onCardFrame(item.id, g.frame(in: .named("draw")).offsetBy(dx: bounds.minX, dy: bounds.minY)) }
                        .onChange(of: g.size) { _ in onCardFrame(item.id, g.frame(in: .named("draw")).offsetBy(dx: bounds.minX, dy: bounds.minY)) }
                })
                .opacity(item.opacity(at: time))
                .scaleEffect(reduceMotion ? 1 : 0.96 + 0.04 * k, anchor: .topLeading)
                .offset(x: r.minX - bounds.minX, y: r.minY - bounds.minY)
            }
        }
        .coordinateSpace(name: "draw")
        .frame(width: bounds.width, height: bounds.height, alignment: .topLeading)
    }
}

enum DrawRenderer {
    static func draw(_ item: DrawItem, in ctx: inout GraphicsContext, time: Double, bounds: CGRect, hover: Bool, reduce: Bool) {
        let alpha = item.opacity(at: time)
        guard alpha > 0.001 else { return }
        var c = ctx
        c.opacity = alpha
        let k = item.progress(at: time, reduceMotion: reduce)
        let color = item.color
        let w = item.lineWidth
        switch item.spec.shape {
        case .step, .label, .text:
            break  // glass, over this canvas
        default:
            guard let full = item.path else { break }
            let path = k < 1 ? full.trimmedPath(from: 0, to: k) : full
            if item.spec.shape == .marker {
                c.stroke(path, with: .color(color.opacity(0.38)), style: StrokeStyle(lineWidth: w, lineCap: .round, lineJoin: .round))
                break
            }
            // Soft glow, a dark halo for light backgrounds, then the ink.
            c.drawLayer { l in
                l.addFilter(.blur(radius: 5))
                l.stroke(path, with: .color(color.opacity(0.55)), style: StrokeStyle(lineWidth: w + 5, lineCap: .round, lineJoin: .round))
            }
            c.stroke(path, with: .color(.black.opacity(0.42)), style: StrokeStyle(lineWidth: w + 2.5, lineCap: .round, lineJoin: .round))
            c.stroke(path, with: .color(color), style: StrokeStyle(lineWidth: w, lineCap: .round, lineJoin: .round))
            if (item.spec.shape == .box || item.spec.shape == .highlight), k >= 1 {
                c.fill(full, with: .color(color.opacity(0.08)))
            }
            if item.spec.shape == .arrow, k > 0.8, let a = item.place.points.first, let b = item.place.points.last {
                var h = c
                h.opacity = alpha * min(1, (k - 0.8) / 0.2)
                head(from: a, to: b, straight: item.spec.straight, width: w, color: color, in: &h)
            }
        }
        if hover { closeButton(DrawMetrics.closeRect(for: item), in: &ctx) }
    }

    static func head(from a: CGPoint, to b: CGPoint, straight: Bool, width: CGFloat, color: Color, in c: inout GraphicsContext) {
        let control = DrawGeometry.arrowControl(from: a, to: b, straight: straight)
        let angle = DrawGeometry.headAngle(from: a, to: b, control: control)
        let size = 11 + Double(width) * 1.6
        let (l, r) = DrawGeometry.headCorners(tip: b, angle: angle, size: size)
        var tip = Path()
        tip.move(to: b)
        tip.addLine(to: l)
        tip.addLine(to: r)
        tip.closeSubpath()
        c.stroke(tip, with: .color(.black.opacity(0.42)), style: StrokeStyle(lineWidth: 2.5, lineJoin: .round))
        c.fill(tip, with: .color(color))
    }

    /// The words and step numbers of a drawing: views, since glass cannot be
    /// drawn in a canvas.
    struct GlassPart { var text: String, icon: String?, font: NSFont, rect: CGRect, alpha: Double }

    static func glass(_ item: DrawItem, time: Double, bounds: CGRect, reduce: Bool) -> [GlassPart] {
        let alpha = item.opacity(at: time)
        guard alpha > 0.001 else { return [] }
        let k = item.progress(at: time, reduceMotion: reduce), p = item.place.anchor
        let words = item.spec.text ?? ""
        var parts: [GlassPart] = []
        func label(icon: String?, at a: CGPoint, alpha: Double) {
            guard !words.isEmpty else { return }
            parts.append(GlassPart(text: words, icon: icon, font: DrawMetrics.labelFont,
                                   rect: DrawMetrics.labelRect(words, icon: icon, at: a), alpha: alpha))
        }
        switch item.spec.shape {
        case .label:
            label(icon: item.spec.icon, at: p, alpha: alpha)
        case .text:
            if !words.isEmpty {
                parts.append(GlassPart(text: words, icon: nil, font: DrawMetrics.textFont, rect: DrawMetrics.wordsRect(words, at: p), alpha: alpha))
            }
        case .step:
            // A small pop: 0.6 -> 1.08 -> 1.
            let s = reduce ? 1 : (k < 0.7 ? 0.6 + 0.48 * k / 0.7 : 1.08 - 0.08 * (k - 0.7) / 0.3)
            let d = DrawMetrics.badge * s
            parts.append(GlassPart(text: "\(item.spec.step ?? 1)", icon: nil, font: NSFont.systemFont(ofSize: 13 * s, weight: .bold),
                                   rect: CGRect(x: p.x - d / 2, y: p.y - d / 2, width: d, height: d), alpha: alpha))
            var a = DrawMetrics.labelAnchor(for: item, bounds: bounds)
            if item.spec.icon != nil { a.x += 9 }
            if k > 0.5 { label(icon: item.spec.icon, at: a, alpha: alpha) }
        default:
            if k > 0.6 { label(icon: nil, at: DrawMetrics.labelAnchor(for: item, bounds: bounds), alpha: alpha * min(1, (k - 0.6) / 0.4)) }
        }
        return parts
    }

    static func closeButton(_ r: CGRect, in c: inout GraphicsContext) {
        c.drawLayer { l in
            l.addFilter(.shadow(color: .black.opacity(0.3), radius: 3, y: 1))
            l.fill(Path(ellipseIn: r), with: .color(Color(nsColor: .windowBackgroundColor).opacity(0.95)))
        }
        c.stroke(Path(ellipseIn: r), with: .color(.primary.opacity(0.15)), lineWidth: 0.5)
        var x = Path()
        let i = r.insetBy(dx: 5.5, dy: 5.5)
        x.move(to: CGPoint(x: i.minX, y: i.minY))
        x.addLine(to: CGPoint(x: i.maxX, y: i.maxY))
        x.move(to: CGPoint(x: i.maxX, y: i.minY))
        x.addLine(to: CGPoint(x: i.minX, y: i.maxY))
        c.stroke(x, with: .color(.primary.opacity(0.8)), style: StrokeStyle(lineWidth: 1.6, lineCap: .round))
    }

    /// A thin dashed line from a card to what it is about.
    static func connector(_ item: DrawItem, card: CGRect, in c: inout GraphicsContext, time: Double) {
        let target = item.onElement ? item.place.rect : CGRect(origin: item.place.anchor, size: .zero)
        let from = DrawGeometry.edgePoint(of: card, from: CGPoint(x: target.midX, y: target.midY),
                                          center: CGPoint(x: card.midX, y: card.midY))
        let to = DrawGeometry.edgePoint(of: target.insetBy(dx: -4, dy: -4), from: from,
                                        center: CGPoint(x: target.midX, y: target.midY))
        guard hypot(to.x - from.x, to.y - from.y) > 12 else { return }
        var path = Path()
        path.move(to: from)
        path.addLine(to: to)
        var l = c
        l.opacity = item.opacity(at: time) * 0.8
        l.stroke(path, with: .color(item.color), style: StrokeStyle(lineWidth: 1.5, lineCap: .round, dash: [4, 4]))
        l.fill(Path(ellipseIn: CGRect(x: to.x - 3, y: to.y - 3, width: 6, height: 6)), with: .color(item.color))
    }
}

/// Words on the same clear glass as the corner chat box.
struct GlassLabel: View {
    let text: String
    let icon: String?
    var font = DrawMetrics.labelFont

    var body: some View {
        HStack(spacing: 5) {
            if let icon { Image(systemName: icon).font(.system(size: 11, weight: .semibold)) }
            Text(text).font(Font(font)).multilineTextAlignment(.center)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .modifier(Glass(shape: RoundedRectangle(cornerRadius: 14, style: .continuous)))
    }
}

/// A small capsule button on the answer card.
struct CardButton: View {
    let title: String?
    let symbol: String
    let help: String
    let action: () -> Void
    @ViewState private var hover = false

    var body: some View {
        HStack(spacing: 4) {
            Image(systemName: symbol).font(.system(size: 10, weight: .bold))
            if let title { Text(title).font(Theme.Typography.caption) }
        }
        .foregroundStyle(Theme.Palette.ink2)
        .padding(.horizontal, title == nil ? 6 : 8)
        .frame(height: 22)
        .background(Capsule().fill(Theme.Palette.ink.opacity(hover ? 0.12 : 0.06)))
        .contentShape(Capsule())
        .onHover { hover = $0 }
        .onTapGesture(perform: action)
        .help(help)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(help)
        .accessibilityAddTraits(.isButton)
        .accessibilityAction(.default, action)
    }
}

/// A short glass note (`card`), headed "QwenFall" like the answer card so it
/// never passes for a system alert or another app's.
struct NoteCard: View {
    let text: String
    let icon: String?
    let accent: Color
    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack(spacing: 5) {
                Image(systemName: icon ?? "text.bubble.fill").foregroundStyle(accent).font(.system(size: 11, weight: .semibold))
                Text("QwenFall").font(Theme.Typography.caption).foregroundStyle(Theme.Palette.ink2)
            }
            .frame(height: DrawMetrics.cardHeader - 4)
            Text(text).font(Font(DrawMetrics.cardFont)).foregroundStyle(Theme.Palette.ink)
                .fixedSize(horizontal: false, vertical: true)
        }
        .accessibilityElement(children: .combine)
        .accessibilityLabel("QwenFall note: \(text)")
        .padding(.horizontal, 14)
        .padding(.vertical, 11)
        .modifier(Glass(shape: RoundedRectangle(cornerRadius: 16, style: .continuous)))
    }
}

/// The written answer: headings, steps, lists and code; scrolls when long;
/// Copy and close at the top. A click on the card dismisses it.
struct AnswerCard: View {
    let text: String
    let icon: String?
    let accent: Color
    var onClose: () -> Void = {}
    /// Each word its own view, so it can come in by itself (chat box).
    var wordByWord = false
    @ViewState private var copied = false

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(spacing: 6) {
                Image(systemName: icon ?? "text.bubble.fill").foregroundStyle(accent).font(.system(size: 12, weight: .semibold))
                Text("QwenFall").font(Theme.Typography.caption).foregroundStyle(Theme.Palette.ink2)
                Spacer()
                // Plain SwiftUI taps (no AppKit buttons): the same in the panel and in offscreen renders.
                CardButton(title: copied ? "Copied" : "Copy", symbol: copied ? "checkmark" : "doc.on.doc", help: "Copy the answer") {
                    NSPasteboard.general.clearContents()
                    NSPasteboard.general.setString(AnswerBlock.plain(text), forType: .string)
                    copied = true
                }
                CardButton(title: nil, symbol: "xmark", help: "Dismiss the answer (Esc)", action: onClose)
            }
            .padding(.horizontal, 14)
            .padding(.top, 10)
            .padding(.bottom, 4)
            ViewThatFits(in: .vertical) {
                blocks
                ScrollView(.vertical) { blocks }.scrollIndicators(.never)
            }
            .frame(maxHeight: DrawMetrics.answerMaxHeight - 40)
        }
        .frame(width: DrawMetrics.answerWidth, alignment: .leading)
        .modifier(Glass(shape: RoundedRectangle(cornerRadius: 20, style: .continuous)))
        .contentShape(Rectangle())
        .onTapGesture(perform: onClose)
        // Belt and braces with attributed(): no URL ever opens from the card.
        .environment(\.openURL, OpenURLAction { _ in .discarded })
        .accessibilityElement(children: .contain)
        .accessibilityLabel("QwenFall's answer")
    }

    var blocks: some View {
        VStack(alignment: .leading, spacing: 8) {
            ForEach(Array(AnswerBlock.parse(text).enumerated()), id: \.offset) { _, b in block(b) }
        }
        .padding(.horizontal, 14)
        .padding(.top, 4)
        .padding(.bottom, 14)
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    /// The first `count` words, for the chat box, as wide as they need.
    func spoken(_ count: Int) -> some View {
        var card = self
        card.wordByWord = true
        return VStack(alignment: .leading, spacing: 8) {
            ForEach(Array(Self.first(count, of: AnswerBlock.parse(text)).enumerated()), id: \.offset) { _, b in card.block(b.0, b.1) }
        }
    }

    /// Code and lines come whole. Cutting between words can split **bold
    /// words**, so a cut is made after the markdown is read (`words`).
    static func first(_ count: Int, of blocks: [AnswerBlock]) -> [(AnswerBlock, Int)] {
        var left = count, out: [(AnswerBlock, Int)] = []
        for b in blocks where left > 0 {
            out.append((b, left))
            switch b {
            case .heading(_, let t), .paragraph(let t), .bullet(let t), .numbered(_, let t): left -= words(attributed(t)).count
            case .code, .rule: left -= 1
            }
        }
        return out
    }

    static func words(_ s: AttributedString) -> [AttributedString] {
        s.characters.split(whereSeparator: \.isWhitespace).map { AttributedString(s[$0.startIndex..<$0.endIndex]) }
    }

    @ViewBuilder func inline(_ s: String, _ count: Int = .max) -> some View {
        if wordByWord {
            WordFlow(width: 380, maxHeight: .infinity) {
                ForEach(Array(Self.words(Self.attributed(s)).prefix(count).enumerated()), id: \.offset) { _, word in
                    Text(word).transition(.asymmetric(insertion: .word, removal: .identity))
                }
            }
        } else {
            Text(Self.attributed(s))
        }
    }

    /// Bold, italic and code from inline markdown, never a live link: a
    /// `[text](url)` or `<url>` becomes plain text, so nothing on the card
    /// opens a page in one click past the gate (the model wrote it).
    static func attributed(_ s: String) -> AttributedString {
        var md = (try? AttributedString(markdown: s, options: .init(interpretedSyntax: .inlineOnlyPreservingWhitespace)))
            ?? AttributedString(s)
        let linked = md.runs.filter { $0.link != nil }.map(\.range)
        for r in linked { md[r].link = nil }
        return md
    }

    @ViewBuilder func block(_ b: AnswerBlock, _ count: Int = .max) -> some View {
        switch b {
        case .heading(let level, let t):
            inline(t, count).font(.system(size: level == 1 ? 15 : 13.5, weight: .semibold)).foregroundStyle(Theme.Palette.ink)
                .padding(.top, 2)
        case .paragraph(let t):
            inline(t, count).font(.system(size: 13)).foregroundStyle(Theme.Palette.ink).fixedSize(horizontal: false, vertical: true)
        case .bullet(let t):
            HStack(alignment: .firstTextBaseline, spacing: 7) {
                Circle().fill(accent).frame(width: 5, height: 5).alignmentGuide(.firstTextBaseline) { $0[.bottom] - 1 }
                inline(t, count).font(.system(size: 13)).foregroundStyle(Theme.Palette.ink).fixedSize(horizontal: false, vertical: true)
            }
        case .numbered(let n, let t):
            HStack(alignment: .firstTextBaseline, spacing: 7) {
                Text("\(n)").font(.system(size: 11, weight: .bold, design: wordByWord ? .default : .rounded)).foregroundStyle(Theme.Palette.surface)
                    .frame(width: 18, height: 18).background(Circle().fill(accent))
                inline(t, count).font(.system(size: 13)).foregroundStyle(Theme.Palette.ink).fixedSize(horizontal: false, vertical: true)
            }
        case .code(let t):
            Text(t).font(Theme.Typography.mono).foregroundStyle(Theme.Palette.ink)
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(8)
                .background(RoundedRectangle(cornerRadius: 6).fill(Theme.Palette.surfaceSunken))
        case .rule:
            Divider()
        }
    }
}
