import AppKit
import SwiftUI

/// The three dots, which turn into what QwenFall is working on while the
/// pointer is on them: the letters grow out of them. And back. When it has
/// just changed the words are there at once, and the box bounces (`Boing`).
struct DotsToWords: View {
    let activity: String?
    var tells = false
    /// In step with the bounce: out a little too far when that is.
    static var bounce: Animation { Theme.Motion.spring(0.26, 0.68) }
    /// The words on their way back into the dots.
    @ViewState private var last = ""

    var body: some View {
        let words = activity ?? last
        // Its size goes along with `p`, frame by frame, and the box with it. The box grows to the left, and everything hangs
        // on its right edge, which stands still.
        Melt(p: activity == nil ? 0 : 1, words: words, width: activity == nil ? Melt.dots.width : Melt.width(of: words),
             whole: tells && activity != nil && !Theme.Motion.reduce)
            .animation(tells ? Self.bounce : Theme.Motion.soft, value: activity)
            .onChange(of: activity, initial: true) { _, now in if let now { last = now } }
            .transition(.inTurn)
            .accessibilityElement()
            .accessibilityLabel(activity ?? "Thinking")
    }
}

/// 0: the dots. 1: the words. In between each dot gets smaller while its third
/// of the letters grows out of it, every letter straight to its own place.
/// Never blurred or stretched: until 26 December that was one thick white bar.
struct Melt: View, @preconcurrency Animatable {
    var p: Double
    let words: String
    /// Now, on its way from the dots to the words, or from some words to others.
    var width: CGFloat
    /// The words already, whatever `p` is: as big as there is room, so no letter is ever cut off.
    var whole = false
    var animatableData: AnimatablePair<Double, CGFloat> { get { .init(p, width) } set { (p, width) = (newValue.first, newValue.second) } }

    static let dots = CGSize(width: 30, height: 14), line: CGFloat = 17, widest: CGFloat = 340
    private static let room: CGFloat = 4
    /// macOS draws the letters of a text a little fuller than their outlines, light ones the most (measured).
    private var fuller: CGFloat { scheme == .dark ? 0.34 : 0.19 }
    @Environment(\.colorScheme) private var scheme

    static func width(of words: String) -> CGFloat {
        min(widest, (words as NSString).size(withAttributes: [.font: NSFont.systemFont(ofSize: 14)]).width.rounded(.up) + 1)
    }

    /// 0 before `from`, 1 after `to`, and no corner in between.
    static func ease(_ x: Double, _ from: Double, _ to: Double) -> Double {
        let v = min(1, max(0, (x - from) / (to - from)))
        return v * v * (3 - 2 * v)
    }

    /// The middle of dot `i`, from the right edge.
    static func dot(_ i: Int) -> CGFloat { CGFloat(i) * 12 - 27 }

    /// Where the middle of a letter is, from the right edge: `home` is its place in the words.
    static func place(_ home: CGFloat, of i: Int, count: Int, at q: Double) -> CGFloat {
        let from = dot(min(2, 3 * i / max(1, count)))
        return from + (home - from) * q
    }

    var body: some View {
        let q = whole ? 1 : min(1, max(0, p))
        // One takes the place of the other at once, where they look the same. Faded over, the words were there twice.
        ZStack(alignment: .trailing) {
            if q <= 0 {
                ThinkingDots().transition(.identity)
            } else if q >= 1 {
                // The next words are there at once, too, and in their place: hence another view, not one that changes.
                // They take the room themselves: a view that had just come in was put on the left of the ZStack.
                ZStack(alignment: .trailing) {
                    text.scaleEffect(whole ? min(1, max(0.1, width / Self.width(of: words))) : 1, anchor: .trailing)
                        .frame(width: max(0, width), alignment: .trailing)
                        .id(words)
                        .transition(Theme.Motion.reduce ? .inTurn : .identity)
                }.transition(.identity)
            } else if Theme.Motion.reduce {
                ZStack(alignment: .trailing) { ThinkingDots().opacity(1 - q); text.opacity(q) }.transition(.identity)
            } else {
                TimelineView(.animation) { context in growing(q, time: context.date.timeIntervalSinceReferenceDate) }
                    .frame(width: max(Self.dots.width, Self.width(of: words)) + 2 * Self.room, height: Self.line + 2 * Self.room)
                    .padding(-Self.room)
                    .transition(.identity)
            }
        }
        .frame(width: max(0, width), height: Self.dots.height + (Self.line - Self.dots.height) * q, alignment: .trailing)
    }

    private var text: some View {
        Text(words).font(.system(size: 14)).lineLimit(1).frame(width: Self.width(of: words), alignment: .leading)
    }

    private func growing(_ q: Double, time t: Double) -> some View {
        Canvas { ctx, size in
            let right = size.width - Self.room, mid = size.height / 2, full = Self.width(of: words)
            let small = Self.ease(q, 0, 0.6)
            for i in 0..<3 {
                let wave = sin(2 * .pi * (t / 1.2 - Double(i) * 0.16)) * (1 - small), r = 3 * (1 - small)
                // It stays in the middle of its letters.
                let x = right + Self.dot(i) + (full * (CGFloat(i) + 0.5) / 3 - full - Self.dot(i)) * q
                var dots = ctx
                dots.opacity = 0.85
                dots.fill(Path(ellipseIn: CGRect(x: x - r, y: mid - 3 * wave - r, width: 2 * r, height: 2 * r)), with: .foreground)
            }
            // As small as the room between them, so they never run into each other.
            let letters = Letters.of(words)
            ctx.opacity = Self.ease(q, 0.05, 0.5)
            for (i, letter) in letters.enumerated() {
                let home = letter.middle.x - full
                let at = CGAffineTransform(translationX: right + Self.place(home, of: i, count: letters.count, at: q), y: mid + (letter.middle.y - Self.line / 2) * q)
                let path = letter.path.applying(CGAffineTransform(scaleX: q, y: q).concatenating(at))
                ctx.fill(path, with: .foreground)
                ctx.stroke(path, with: .foreground, lineWidth: fuller * q)
            }
        }
    }
}

/// The outlines of the letters of a line, each around its own middle, which is
/// where `Text` puts it.
struct Letters {
    let path: Path
    /// From the top left corner of the line.
    let middle: CGPoint

    @MainActor private static var last: (words: String, letters: [Letters]) = ("", [])

    @MainActor static func of(_ words: String) -> [Letters] {
        if last.words == words { return last.letters }
        let font = NSFont.systemFont(ofSize: 14)
        var line = CTLineCreateWithAttributedString(NSAttributedString(string: words, attributes: [.font: font]))
        let more = CTLineCreateWithAttributedString(NSAttributedString(string: "\u{2026}", attributes: [.font: font]))
        line = CTLineCreateTruncatedLine(line, Double(Melt.widest), .end, more) ?? line
        // The line is as high as its font, in the middle of `Melt.line`.
        let base = (Melt.line - (font.ascender - font.descender)) / 2 + font.ascender
        var letters: [Letters] = []
        for run in CTLineGetGlyphRuns(line) as? [CTRun] ?? [] {
            let count = CTRunGetGlyphCount(run)
            var glyphs = [CGGlyph](repeating: 0, count: count), places = [CGPoint](repeating: .zero, count: count)
            CTRunGetGlyphs(run, CFRange(), &glyphs)
            CTRunGetPositions(run, CFRange(), &places)
            let own = (CTRunGetAttributes(run) as NSDictionary)[kCTFontAttributeName] as! CTFont
            for (glyph, place) in zip(glyphs, places) {
                guard let outline = CTFontCreatePathForGlyph(own, glyph, nil), !outline.isEmpty else { continue }  // a space
                let box = outline.boundingBoxOfPath
                let flip = CGAffineTransform(translationX: -box.midX, y: -box.midY).concatenating(CGAffineTransform(scaleX: 1, y: -1))
                letters.append(Letters(path: Path(outline).applying(flip), middle: CGPoint(x: place.x + box.midX, y: base - place.y - box.midY)))
            }
        }
        letters.sort { $0.middle.x < $1.middle.x }
        last = (words, letters)
        return letters
    }
}
