import SwiftUI
import TantisCore

// How a written answer looks (28 December 2026): the first sentence leads, the
// points hang under it, and where it was looked up is a small note at the foot.

/// The whole written answer in the corner box: up to 380 x 440 pt, then the
/// text scrolls and the sources stay under it.
struct AnswerView: View {
    let text: String
    var shown = Int.max
    var sources: [SayEvent.Source] = []
    var pictures = false

    /// With the box's own 13 and 9 around it: 380 wide, 440 high.
    static let width: CGFloat = 346, height: CGFloat = 414

    var body: some View {
        let parsed = AnswerBlock.parse(text)
        let blocks = AnswerBody(blocks: parsed, count: shown, accent: Theme.Palette.ink, wordByWord: true, pictures: pictures, pages: pictures ? Self.pages(parsed, sources) : [:])
        let note = shown == .max ? Self.note(sources) : nil  // after the last word
        Footed(width: Self.width, height: Self.height) {
            ViewThatFits(in: .vertical) {
                blocks
                FadingScroll { blocks }
            }
            if let note {
                Rectangle().fill(Theme.Palette.ink.opacity(Theme.Accessibility.increaseContrast ? 0.6 : 0.16)).frame(height: 0.5)
                    .transition(.inTurn)
                Text(note)
                    .font(.system(size: 11))
                    .lineSpacing(1)
                    .lineLimit(3)
                    .foregroundStyle(Theme.Palette.ink.opacity(Theme.Accessibility.increaseContrast ? 1 : 0.68))
                    .transition(.inTurn)
                    .accessibilityAddTraits(.isStaticText)
            }
        }
        .padding(.horizontal, 4)
        .padding(.vertical, 4)
    }

    /// The page that each picture is from, where there is one for each: a click on it opens that.
    static func pages(_ blocks: [AnswerBlock], _ sources: [SayEvent.Source]) -> [String: URL] {
        let addresses = blocks.compactMap { if case .image(_, let address) = $0 { address } else { nil } }
        guard addresses.count == sources.count else { return [:] }
        return Dictionary(zip(addresses, sources).compactMap { a, s in
            guard let url = s.url.flatMap(URL.init(string:)), PageReader.refusal(url) == nil else { return nil }
            return (a, url)
        }, uniquingKeysWith: { first, _ in first })
    }

    /// "Source: a.org" or "Sources: a.org, b.org"; nil without any. Each once.
    static func note(_ sources: [SayEvent.Source]) -> String? {
        var names: [String] = []
        for s in sources {
            var name = s.name.trimmingCharacters(in: .whitespacesAndNewlines)
            if name.isEmpty { name = s.url.flatMap { URL(string: $0)?.host() } ?? "" }
            if name.lowercased().hasPrefix("www.") { name.removeFirst(4) }
            if !name.isEmpty, !names.contains(where: { $0.caseInsensitiveCompare(name) == .orderedSame }) { names.append(name) }
        }
        return names.isEmpty ? nil : (names.count == 1 ? "Source: " : "Sources: ") + names.joined(separator: ", ")
    }
}

/// The answer, and under it a hairline and a note, both as wide as the wider of the two.
struct Footed: Layout {
    let width: CGFloat, height: CGFloat
    static let above: CGFloat = 11, below: CGFloat = 7

    private func sizes(_ views: Subviews) -> (body: CGSize, foot: CGSize) {
        let foot = views.count == 3 ? views[2].sizeThatFits(ProposedViewSize(width: width, height: nil)) : .zero
        let room = height - (views.count == 3 ? foot.height + Self.above + Self.below : 0)
        return (views[0].sizeThatFits(ProposedViewSize(width: width, height: room)), foot)
    }

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let (body, foot) = sizes(subviews)
        return CGSize(width: min(width, max(body.width, foot.width)), height: body.height + (subviews.count == 3 ? foot.height + Self.above + Self.below : 0))
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        let (body, foot) = sizes(subviews)
        subviews[0].place(at: bounds.origin, proposal: ProposedViewSize(width: bounds.width, height: body.height))
        guard subviews.count == 3 else { return }
        let line = bounds.minY + body.height + Self.above
        subviews[1].place(at: CGPoint(x: bounds.minX, y: line), proposal: ProposedViewSize(width: bounds.width, height: 0.5))
        subviews[2].place(at: CGPoint(x: bounds.minX, y: line + Self.below), proposal: ProposedViewSize(width: bounds.width, height: foot.height))
    }
}

private struct ScrollEnds: PreferenceKey {
    static let defaultValue = CGRect.zero
    static func reduce(value: inout CGRect, nextValue: () -> CGRect) { if nextValue() != .zero { value = nextValue() } }
}

/// A scroll view that fades out at an edge where more follows.
struct FadingScroll<Content: View>: View {
    @ViewBuilder var content: Content
    @ViewState private var within = CGRect.zero

    var body: some View {
        GeometryReader { outer in
            ScrollView(.vertical) {
                content.background(GeometryReader { g in
                    Color.clear.preference(key: ScrollEnds.self, value: g.frame(in: .named("answer")))
                })
            }
            .scrollIndicators(.never)
            .coordinateSpace(name: "answer")
            .onPreferenceChange(ScrollEnds.self) { within = $0 }
            .mask {
                let above = within.minY < -1, below = within == .zero || within.maxY > outer.size.height + 1
                VStack(spacing: 0) {
                    LinearGradient(colors: [.black.opacity(above ? 0 : 1), .black], startPoint: .top, endPoint: .bottom).frame(height: 18)
                    Color.black
                    LinearGradient(colors: [.black, .black.opacity(below ? 0 : 1)], startPoint: .top, endPoint: .bottom).frame(height: 34)
                }
            }
        }
    }
}

/// The blocks of an answer, the first `count` words of them.
struct AnswerBody: View {
    var blocks: [AnswerBlock]
    var count = Int.max
    let accent: Color
    /// Each word its own view, so it can come in by itself (chat box).
    var wordByWord = false
    var pictures = false
    var pages: [String: URL] = [:]

    private static let size: CGFloat = 13.5

    enum Piece {
        case lead(String)
        case block(AnswerBlock)
        case pictures([(alt: String, address: String)])
    }
    struct Part {
        var piece: Piece
        var above: CGFloat
        var words: Int
    }

    /// The first sentence leads where something follows it, and pictures in a row share the row.
    static func parts(_ blocks: [AnswerBlock], count: Int = .max) -> [Part] {
        var pieces: [Piece] = blocks.map { .block($0) }
        if case .paragraph(let t) = blocks.first, blocks.count > 1 || t.count > 150 {
            if let split = AnswerRepair.lead(t) {
                pieces.replaceSubrange(0...0, with: [.lead(split.lead), .block(.paragraph(split.rest))])
            } else if blocks.count > 1, t.count <= 220 {
                pieces[0] = .lead(t)
            }
        }
        var out: [Part] = [], left = count, last: AnswerBlock?
        for piece in pieces where left > 0 {
            var words = 1
            switch piece {
            case .lead(let t): words = AnswerCard.words(AnswerCard.attributed(t)).count
            case .block(let b):
                switch b {
                case .heading(_, let t), .paragraph(let t), .bullet(let t), .subbullet(let t), .numbered(_, let t): words = AnswerCard.words(AnswerCard.attributed(t)).count
                default: break
                }
            case .pictures: break
            }
            if case .block(.image(let alt, let address)) = piece {
                if case .pictures(var row) = out.last?.piece, row.count < 3 {
                    row.append((alt, address))
                    out[out.count - 1].piece = .pictures(row)
                    out[out.count - 1].words += 1
                } else {
                    out.append(Part(piece: .pictures([(alt, address)]), above: out.isEmpty ? 0 : 11, words: 1))
                }
                last = .image(alt: alt, address: address)
                left -= 1
                continue
            }
            var above: CGFloat = 11
            if case .block(let b) = piece {
                switch (last, b) {
                case (.bullet, .bullet), (.numbered, .numbered), (.subbullet, .bullet), (.subbullet, .numbered), (.bullet, .numbered), (.numbered, .bullet): above = 8
                case (.bullet, .subbullet), (.numbered, .subbullet), (.subbullet, .subbullet): above = 5
                case (.heading, _): above = 7
                case (_, .heading): above = 16
                case (.paragraph, .paragraph): above = 8
                default: break
                }
                last = b
            }
            out.append(Part(piece: piece, above: out.isEmpty ? 0 : above, words: left))
            left -= words
        }
        return out
    }

    /// As wide as the widest step number, so the steps' text stands in one column.
    private var numberWidth: CGFloat {
        let most = blocks.reduce(1) { if case .numbered(let n, _) = $1 { max($0, String(n).count) } else { $0 } }
        return CGFloat(most) * 8.5 + 5
    }

    var body: some View {
        let parts = Self.parts(blocks, count: count)
        VStack(alignment: .leading, spacing: 0) {
            ForEach(Array(parts.enumerated()), id: \.offset) { _, part in
                view(part).padding(.top, part.above)
            }
        }
    }

    @ViewBuilder private func view(_ part: Part) -> some View {
        switch part.piece {
        case .lead(let t):
            // A long one in semibold would be a block of bold.
            inline(t, part.words, size: 14.5, weight: t.count > 100 ? .medium : .semibold)
                .accessibilityElement(children: .ignore).accessibilityLabel(String(AnswerCard.attributed(t).characters))
        case .pictures(let row):
            AnswerPictures(row: row, allowed: pictures, pages: pages)
        case .block(let b):
            block(b, part.words)
        }
    }

    @ViewBuilder private func block(_ b: AnswerBlock, _ count: Int) -> some View {
        switch b {
        case .heading(let level, let t):
            inline(t, count, size: level == 1 ? 16 : level == 2 ? 14.5 : 13, weight: .semibold,
                   color: Theme.Palette.ink.opacity(level == 3 ? 0.75 : 1))
                .accessibilityElement(children: .ignore).accessibilityLabel(String(AnswerCard.attributed(t).characters))
                .accessibilityAddTraits(.isHeader)
        case .paragraph(let t):
            said(t, count)
        case .bullet(let t):
            point(t, count, indent: 0) {
                Circle().fill(accent.opacity(0.55)).frame(width: 4.5, height: 4.5).frame(width: 9, height: 16.5, alignment: .leading)
            }
        case .subbullet(let t):
            point(t, count, indent: 16) {
                Circle().stroke(accent.opacity(0.6), lineWidth: 1).frame(width: 4, height: 4).frame(width: 9, height: 16.5, alignment: .leading)
            }
        case .numbered(let n, let t):
            point(t, count, indent: 0) {
                Text("\(n).").font(.system(size: Self.size, weight: .medium)).monospacedDigit().foregroundStyle(accent.opacity(0.6))
                    .frame(width: numberWidth, alignment: .trailing)
            }
        case .code(let t):
            Text(Self.breakable(t)).font(.system(size: 11.5, design: .monospaced)).lineSpacing(2.5).foregroundStyle(Theme.Palette.ink)
                .fixedSize(horizontal: false, vertical: true)
                .environment(\.layoutDirection, .leftToRight)
                .padding(.horizontal, 10).padding(.vertical, 8)
                .background(RoundedRectangle(cornerRadius: 9, style: .continuous).fill(Theme.Palette.ink.opacity(0.07)))
        case .table(let rows):
            table(rows)
        case .image:
            EmptyView()  // in `pictures`
        case .rule:
            Rectangle().fill(Theme.Palette.ink.opacity(0.16)).frame(width: 120, height: 0.5).padding(.vertical, 1)
        }
    }

    private func point<Mark: View>(_ t: String, _ count: Int, indent: CGFloat, @ViewBuilder mark: () -> Mark) -> some View {
        HStack(alignment: .top, spacing: 6) {
            mark().accessibilityHidden(true)
            // "Warm days:" over its own points is a label too.
            said(t, count, label: AnswerRepair.label(t) ?? (t.hasSuffix(":") && t.count <= 44 ? t : nil))
        }
        .padding(.leading, indent)
    }

    private func said(_ t: String, _ count: Int, label: String? = nil) -> some View {
        inline(t, count, size: Self.size, label: label)
            .accessibilityElement(children: .ignore).accessibilityLabel(String(AnswerCard.attributed(t).characters))
    }

    /// Cells in columns where they fit; else each row by itself, its first cell as the label.
    @ViewBuilder private func table(_ rows: [[String]]) -> some View {
        let columns = rows.map(\.count).max() ?? 0
        let longest = (0..<columns).map { c in rows.map { c < $0.count ? $0[c].count : 0 }.max() ?? 0 }
        if columns <= 4, longest.reduce(0, +) + 3 * columns <= 50 {
            Grid(alignment: .leadingFirstTextBaseline, horizontalSpacing: 18, verticalSpacing: 5) {
                ForEach(Array(rows.enumerated()), id: \.offset) { i, row in
                    GridRow {
                        ForEach(0..<columns, id: \.self) { c in
                            Text(AnswerCard.attributed(c < row.count ? row[c] : ""))
                                .font(.system(size: i == 0 ? 11.5 : 13, weight: i == 0 ? .semibold : .regular))
                                .monospacedDigit()
                                .foregroundStyle(Theme.Palette.ink.opacity(i == 0 ? 0.7 : 1))
                                .fixedSize()
                        }
                    }
                    if i == 0 { Rectangle().fill(Theme.Palette.ink.opacity(0.18)).frame(height: 0.5).gridCellUnsizedAxes(.horizontal) }
                }
            }
        } else {
            VStack(alignment: .leading, spacing: 9) {
                ForEach(Array(rows.dropFirst().enumerated()), id: \.offset) { _, row in
                    VStack(alignment: .leading, spacing: 3) {
                        said(row.first ?? "", .max, label: row.first)
                        ForEach(Array(row.enumerated().dropFirst()), id: \.offset) { c, cell in
                            let name = c < rows[0].count ? rows[0][c] : ""
                            said(name.isEmpty ? cell : name + ": " + cell, .max)
                        }
                    }
                }
            }
        }
    }

    /// The words with their bold, code and label, all bold as semibold.
    private func styled(_ s: String, size: CGFloat, weight: Font.Weight, label: String?) -> AttributedString {
        var md = AnswerCard.attributed(s)
        for run in md.runs {
            guard let intent = run.inlinePresentationIntent else { continue }
            if intent.contains(.code) {
                md[run.range].font = .system(size: size - 1.5, design: .monospaced)
                md[run.range].inlinePresentationIntent = nil
            } else if intent.contains(.stronglyEmphasized) {
                md[run.range].font = intent.contains(.emphasized) ? .system(size: size, weight: .semibold).italic() : .system(size: size, weight: .semibold)
                md[run.range].inlinePresentationIntent = nil
            }
        }
        if let label {
            let n = AnswerCard.attributed(label).characters.count
            if n <= md.characters.count {
                md[md.startIndex..<md.index(md.startIndex, offsetByCharacters: n)].font = .system(size: size, weight: .semibold)
            }
        }
        return md
    }

    @ViewBuilder private func inline(_ s: String, _ count: Int, size: CGFloat, weight: Font.Weight = .regular,
                                     color: Color = Theme.Palette.ink, label: String? = nil) -> some View {
        let text = styled(s, size: size, weight: weight, label: label)
        Group {
            if wordByWord {
                WordFlow(width: 380, maxHeight: .infinity, gap: size * 0.27, lineGap: 3.5) {
                    ForEach(Array(AnswerCard.words(text).prefix(count).enumerated()), id: \.offset) { _, word in
                        Text(Self.breakable(word)).transition(.asymmetric(insertion: .word, removal: .identity))
                    }
                }
            } else {
                Text(text).lineSpacing(3.5).fixedSize(horizontal: false, vertical: true)
            }
        }
        .font(.system(size: size, weight: weight))
        .foregroundStyle(color)
    }

    /// A long address breaks after a slash and the like, not in the middle of a name.
    static func breakable(_ word: AttributedString) -> AttributedString {
        guard word.characters.count > 24 else { return word }
        var out = AttributedString()
        var from = word.startIndex, at = word.startIndex
        while at < word.endIndex {
            let c = word.characters[at]
            let next = word.characters.index(after: at)
            if "/?&=_.-".contains(c), next < word.endIndex, word.characters[next] != "/" {
                out.append(AttributedString(word[from..<next]))
                out.append(AttributedString("\u{200B}"))
                from = next
            }
            at = next
        }
        out.append(AttributedString(word[from..<word.endIndex]))
        return out
    }

    static func breakable(_ code: String) -> String {
        code.split(separator: " ", omittingEmptySubsequences: false)
            .map { $0.count > 30 ? String(breakable(AttributedString(String($0))).characters) : String($0) }.joined(separator: " ")
    }
}
