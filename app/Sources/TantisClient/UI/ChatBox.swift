import NaturalLanguage
import SwiftUI
import TantisCore

/// What the corner chat box says. A value, so the box keeps its last words
/// while it fades out instead of emptying first.
struct ChatBoxContent: Equatable {
    /// What the user is saying, word by word.
    var words: [String] = []
    /// What Tantis answers.
    var reply: String?
    /// `reply` is a written answer: headings and lists, and it scrolls when long.
    var written = false
    /// Where the answer was looked up: a small line under it, never part of what a click copies.
    var sources: [SayEvent.Source] = []
    /// The answer's picture addresses were put there by code, so they may be asked for. Never for
    /// an address a model wrote: asking for it could carry words out. Nothing sets it yet.
    var pictures = false
    /// What a finished task did.
    var summary: String?
    /// How many words of `reply` or `summary` are out; nil for all.
    var shown: Int?
    /// One plain line when there is no reply: "Listening", "Stopped", an error.
    var status: String?
    /// Thinking or acting: three moving dots.
    var busy = false
    /// What it is doing, in place of the dots: while the pointer is on them, and a moment when it changes.
    var activity: String?
    /// It has just changed: the box bounces into the words, instead of the dots growing into them.
    var tells = false
    /// The action waiting for a yes or no.
    var confirm: String?
    /// That is Autopilot, which starts by itself unless it is stopped.
    var startsAutopilot = false
    /// The reply was just copied.
    var copied = false
    /// Tantis has the mouse: navy glass.
    var autopilot = false
    /// A Hidden Lookup runs: violet glass. The mouse stays the user's.
    var lookup = false
    /// `words` are what was asked, in full, before they go into the dots (`SentWords`).
    var sent = false
    /// A question of a form, with buttons.
    var ask: AskContent?

    /// What a click copies. Nothing while Tantis works: a box that takes
    /// clicks would stand in the way of its own clicks under it.
    var copyText: String? {
        if busy || confirm != nil || ask != nil { return nil }
        guard pictures, let reply else { return reply }
        return ([AnswerBlock.withoutPictures(reply)] + sources.compactMap(\.url)).filter { !$0.isEmpty }.joined(separator: "\n")
    }
    var takesClicks: Bool { confirm != nil || ask != nil || copyText != nil }
    /// Autopilot wins over a lookup: its colour says the mouse is not the user's, which matters more.
    var liquid: Liquid? { autopilot ? .navy : lookup ? .violet : nil }

    /// About one line, and no buttons.
    var short: Bool {
        confirm == nil && ask == nil && words.reduce(0) { $0 + $1.count + 1 } + [reply, summary, status, activity].reduce(0) { $0 + ($1?.count ?? 0) } <= 40
            && reply?.contains("\n") != true
    }
}

/// The liquid in the corner box. It belongs to the corner, not to the box: the dots that take the place of the words are
/// another box (`turn`), and one with state of its own started empty, so the violet poured in a second time (28 December 2026).
struct BoxWater: Equatable {
    /// How much of the box is filled, 0 to 1.
    var level: CGFloat = 0
    /// Which: kept while it drains.
    var liquid = Liquid.navy
    var emptied = -Double.infinity
    /// Goes up by one each time water comes in or goes out (Wobble).
    var wobbles: CGFloat = 0

    /// The box is full of what it says from the start: for a box drawn by itself.
    static func full(_ liquid: Liquid?) -> BoxWater { BoxWater(level: liquid == nil ? 0 : 1, liquid: liquid ?? .navy) }
}

/// Places the chat box in the top right corner and fades it in and out.
/// The overlay ticks 60 times a second; this only follows when something in it
/// has changed.
struct ChatBoxCorner: View, Equatable {
    let model: BuddyModel
    let content: ChatBoxContent?
    /// Until the question is answered with no, or Autopilot starts.
    let secondsLeft: Int
    /// How much the bubble moves (BubbleSkin).
    let stir: CGFloat
    let inset: CGSize
    /// What was asked goes into the dots now.
    let popping: Bool
    /// Goes up by one when the dots take the place of the words: they are another box.
    let turn: Int
    /// Goes up by one each time the task does something else.
    let taps: Int

    init(model: BuddyModel, time: Double, inset: CGSize) {
        self.model = model
        self.inset = inset
        turn = model.sentCount
        taps = model.taps
        popping = !model.visible && model.sent?.popped != nil
        content = model.chatBox(at: time)
        secondsLeft = model.confirm.map { Int($0.remaining(at: time).rounded(.up)) } ?? 0
        stir = content.map { Self.stir($0, voice: model.micLevel) } ?? 0
    }

    static func == (a: Self, b: Self) -> Bool {
        a.model === b.model && a.content == b.content && a.secondsLeft == b.secondsLeft && a.stir == b.stir && a.inset == b.inset && a.popping == b.popping && a.turn == b.turn && a.taps == b.taps
    }

    @StateObject private var under = UnderBubble()
    /// 1, or a little more before the words go into the dots.
    @ViewState private var swell: CGFloat = 1
    /// 0 to 1: their way into the dots (IntoDots).
    @ViewState private var gone = 0.0
    @ViewState private var water = BoxWater()
    /// How long the liquid takes to leave when an answer takes its place: it is read on clear glass, so it goes quickly.
    static var clearing: Animation { Theme.Motion.reduce ? Water.flow : .easeInOut(duration: 0.45) }

    var body: some View {
        let up = content != nil, inwards = popping && content?.sent != true
        ZStack(alignment: .topTrailing) {
            Color.clear
            if let content {
                // A box that comes in with a liquid into a dry corner is drawn dry first: then it pours in.
                ChatBox(content: content, gap: inset.width, under: under.now, stir: stir, taps: taps, edge: model.edge, secondsLeft: secondsLeft,
                        water: coloured(content.liquid),
                        answer: { model.answerConfirm($0) },
                        pick: { model.pick($0) }, back: { model.askAgain() }, later: { model.putOff() },
                        draft: Binding(get: { model.askDraft }, set: { model.askDraft = $0 }))
                    .equatable()
                    .onHover { if content.confirm != nil { model.hoverConfirm($0) } }
                    .contentShape(ChatBox.shape)
                    .onTapGesture { model.copyReply() }
                    .background(GeometryReader { g in
                        // Only a question and a finished reply take clicks; they pass through the rest.
                        Color.clear.preference(key: PillFrameKey.self, value: content.takesClicks ? g.frame(in: .named("overlay")) : .null)
                            .preference(key: BoxFrameKey.self, value: g.frame(in: .named("overlay")))
                            .onChange(of: g.size, initial: true) { _, s in under.fit(s) }
                    })
                    .modifier(EdgeSlide(edge: model.edge))
                    .padding(.trailing, inset.width)
                    .padding(.top, inset.height)
                    // Not a transition of its own: SwiftUI kept the one the box came in with.
                    .modifier(AroundDots(scale: content.sent ? swell : 1, inset: inset).ignoredByLayout())
                    .modifier(IntoDots(p: content.sent ? gone : 0, inset: inset))
                    .transition(inwards ? .fromWords(inset) : .bubble)
                    .id([AnyHashable(ObjectIdentifier(model.edge)), AnyHashable(turn)])  // after a swipe the next box is another one
            }
        }
        // While words are heard they keep up with the voice; the rest takes its time.
        .animation(content.map { $0.reply == nil && !$0.words.isEmpty } == true ? Theme.Motion.heard : Theme.Motion.soft, value: content)
        .onChange(of: up ? Wet.box(content?.liquid) : .gone, initial: true) { was, now in pour(was, now, answer: content?.reply != nil) }
        .onChange(of: popping && !inwards) { _, out in
            guard out else { return (swell, gone) = (1, 0) }  // unseen: the dots or an answer are there
            if !Theme.Motion.reduce { withAnimation(.easeOut(duration: SentWords.swell)) { swell = AroundDots.swollen } }
            // Faster and faster.
            withAnimation(.timingCurve(0.45, 0, 0.8, 0.6, duration: SentWords.shrink).delay(SentWords.swell)) { gone = 1 }
        }
        .task(id: up) {
            if up { return under.start(inset: inset) }
            try? await Task.sleep(for: .seconds(0.3))  // until it is gone
            if Task.isCancelled { return }
            under.stop()
            await under.prepare()
        }
    }

    /// A dry box is already of the colour that will pour into it: set along with the pour, violet came in blue.
    private func coloured(_ liquid: Liquid?) -> BoxWater {
        var now = water
        if let liquid, now.level == 0, BuddyModel.now - now.emptied > Water.seconds { now.liquid = liquid }
        return now
    }

    /// No box, or a box and what is in it.
    enum Wet: Equatable { case gone, box(Liquid?) }

    /// One way in and one way out for each liquid, whatever boxes come and go meanwhile. `answer`: it drains for a reply.
    private func pour(_ was: Wet, _ now: Wet, answer: Bool) {
        guard case .box(let liquid) = now else {  // the box goes with what was in it; the next one starts dry
            water = BoxWater()
            return
        }
        let before: Liquid? = if case .box(let old) = was { old } else { nil }
        if let liquid {
            // Into an empty box it comes in its own colour. One that takes the place of another, also of one still
            // on its way out, turns into it.
            if water.level == 0, BuddyModel.now - water.emptied > Water.seconds { water.liquid = liquid } else { withAnimation(Water.flow) { water.liquid = liquid } }
            guard water.level < 1 || before != liquid else { return }
            if water.level < 1 { model.pours += 1 }
        } else {
            guard before != nil else { return }
            water.emptied = BuddyModel.now
            model.drains += 1
        }
        withAnimation(liquid == nil && answer ? Self.clearing : Water.flow) { water.level = liquid == nil ? 0 : 1 }
        // A long answer that wobbles as it grows looks unsteady.
        if liquid != nil || !answer { withAnimation(.linear(duration: Wobble.seconds)) { water.wobbles += 1 } }
    }

    /// The bubble moves while Tantis listens, works or talks, not under an
    /// answer that is being read.
    static func stir(_ c: ChatBoxContent, voice: Double) -> CGFloat {
        if !c.words.isEmpty || c.status == "Listening" || c.status == BuddyModel.startingUp { return 1 + (4 * min(1, voice)).rounded() / 4 }
        return c.busy || c.shown != nil || c.confirm != nil || c.liquid != nil ? 1 : 0  // a form's question stands still
    }
}

/// Plain text on glass: the user's words while they speak, dots while Tantis
/// works on them, then the answer.
struct ChatBox: View, Equatable {
    let content: ChatBoxContent
    /// From the box to the right edge of the screen, where the navy comes from.
    var gap: CGFloat = 0
    /// What is under the box.
    var under: Under?
    /// How much the bubble moves (BubbleSkin).
    var stir: CGFloat = 0
    var taps = 0
    /// How far two fingers have it into the edge of the screen. Only the skin watches it.
    var edge: EdgeOffset?
    var secondsLeft = 0
    var answer: (Bool) -> Void = { _ in }
    var pick: (String) -> Void = { _ in }
    var back: () -> Void = {}
    var later: () -> Void = {}
    var draft: Binding<String> = .constant("")

    init(content: ChatBoxContent, gap: CGFloat = 0, under: Under? = nil, stir: CGFloat = 0, taps: Int = 0, edge: EdgeOffset? = nil, secondsLeft: Int = 0,
         water: BoxWater? = nil, answer: @escaping (Bool) -> Void = { _ in }, pick: @escaping (String) -> Void = { _ in }, back: @escaping () -> Void = {},
         later: @escaping () -> Void = {}, draft: Binding<String> = .constant("")) {
        (self.content, self.gap, self.under, self.stir, self.taps, self.edge, self.secondsLeft) = (content, gap, under, stir, taps, edge, secondsLeft)
        (self.answer, self.pick, self.back, self.later, self.draft) = (answer, pick, back, later, draft)
        self.water = water ?? .full(content.liquid)
    }
    /// What the corner has in it.
    var water: BoxWater

    static let shape = RoundedRectangle(cornerRadius: 20, style: .continuous)

    /// Without `answer`: the same question gets the same buttons.
    static func == (a: Self, b: Self) -> Bool {
        a.content == b.content && a.gap == b.gap && a.under == b.under && a.stir == b.stir && a.taps == b.taps && a.secondsLeft == b.secondsLeft && a.edge === b.edge && a.water == b.water
    }
    private var level: CGFloat { water.level }
    private var liquid: Liquid { water.liquid }
    /// Goes up by one with each tap (Boing).
    @ViewState private var boings: CGFloat = 0

    @Environment(\.colorScheme) private var scheme

    var body: some View {
        // A short label is light where it is dark under it, and dark elsewhere,
        // also within a letter.
        let patches = content.short && !Theme.Accessibility.reduceTransparency && !Theme.Accessibility.increaseContrast ? under?.patches : nil
        let dark = patches == nil && Under.lightWords(under, short: content.short, scheme: scheme)
        words
            .foregroundStyle(Theme.Palette.ink)
            .shadow(color: .white.opacity(patches == nil ? 0 : 0.5), radius: 1.5)
            .environment(\.colorScheme, dark ? .dark : .light)
            .mask { PatchMask(patches: patches, light: false) }
            .overlay {
                if let patches {
                    words
                        .foregroundStyle(Theme.Palette.ink)
                        .shadow(color: .black.opacity(0.5), radius: 1.5)
                        .environment(\.colorScheme, .dark)
                        .mask { PatchMask(patches: patches, light: true) }
                        .allowsHitTesting(false)
                        .accessibilityHidden(true)
                }
            }
            // Over the navy the same words are light, up to the very edge of the water.
            .overlay {
                if !content.written {
                    words
                        .foregroundStyle(.white)
                        .shadow(color: .black.opacity(0.45), radius: 1.5, y: 0.5)
                        .environment(\.colorScheme, .dark)
                        .mask { Water(level: level) }
                        .allowsHitTesting(false)
                        .accessibilityHidden(true)
                }
            }
            .clipShape(Self.shape)
            .modifier(BubbleSkin(water: Water(level: level), liquid: liquid, under: under, short: content.short, reading: content.written && !content.short, stir: stir, edge: edge, gap: gap))
            .background(alignment: .trailing) {
                Pour(level: Theme.Motion.reduce ? 0 : level)
                    .fill(liquid.color.opacity(liquid.depth))
                    .frame(width: gap)
                    .offset(x: gap)
                    .allowsHitTesting(false)
            }
            .modifier(Wobble(turns: water.wobbles).ignoredByLayout())
            .modifier(Boing(turns: boings).ignoredByLayout())
            .onChange(of: taps) { withAnimation(.linear(duration: Boing.seconds)) { boings += 1 } }
            .accessibilityElement(children: .contain)
    }

    var words: some View {
        lines
            // Long speech scrolls up and fades out under the top edge.
            .mask { VStack(spacing: 0) { LinearGradient(colors: [.clear, .black], startPoint: .top, endPoint: .bottom).frame(height: 9); Color.black } }
    }

    var lines: some View {
        VStack(alignment: .leading, spacing: 10) {
            if !content.words.isEmpty {
                SpokenWords(words: content.words, maxHeight: content.sent ? 440 : 136).equatable()
            }
            if let reply = content.reply { if content.written { written(reply) } else { spoken(reply) } }
            if content.copied { Text("Copied").font(.system(size: 12, weight: .medium)).opacity(0.7).transition(.inTurn) }
            if let summary = content.summary { spoken(summary) }
            if let status = content.status { line(status).opacity(0.8) }
            if content.startsAutopilot {
                autopilotCountdown.transition(.inTurn)
            } else if let confirm = content.confirm {
                question(confirm).transition(.inTurn)
            }
            if let ask = content.ask {
                FormAsk(ask: ask, pick: pick, back: back, later: later, draft: draft).id(ask.number).transition(.inTurn)
            }
            if content.busy {
                DotsToWords(activity: content.activity, tells: content.tells)
            }
        }
        .geometryGroup()
        .padding(.horizontal, 13)
        .padding(.vertical, 9)
    }

    /// Tantis's words, the way the user's come in.
    func spoken(_ text: String) -> some View {
        let words = text.split(whereSeparator: \.isWhitespace).map(String.init)
        return SpokenWords(words: Array(words.prefix(content.shown ?? words.count)), maxHeight: 440).equatable()
    }

    /// The whole answer, up to 380 x 440 pt, then it scrolls. A short one
    /// is an ordinary line. Where it was looked up stands under it (AnswerView).
    @ViewBuilder func written(_ text: String) -> some View {
        if content.sources.isEmpty, text.count <= 120, !text.contains("\n"), !text.contains("![") {
            spoken(text)
        } else {
            WrittenWords(text: text, shown: content.shown ?? .max, sources: content.sources, pictures: content.pictures).equatable()
        }
    }

    /// As wide as its words, up to 300 pt, then it wraps.
    func line(_ text: String) -> some View {
        HugUpTo(width: 300) {
            Text(text)
                .font(.system(size: 14))
                .lineSpacing(2)
                .lineLimit(8)
        }
        .transition(.inTurn)
    }

    /// A button's words and the key that does the same (AnswerKeys).
    func keyed(_ words: String, _ key: String) -> some View {
        HStack(spacing: 6) {
            Text(words).monospacedDigit()
            Image(systemName: key).font(.system(size: 10, weight: .semibold))
                .opacity(0.6).accessibilityHidden(true)
        }
    }

    /// No answer in time means yes, so it says how to stop it.
    var autopilotCountdown: some View {
        VStack(alignment: .leading, spacing: 10) {
            VStack(alignment: .leading, spacing: 2) {
                Text("Autopilot in \(max(1, secondsLeft))").font(.system(size: 14)).monospacedDigit()
                Text("Press Delete to stop it").font(.system(size: 12)).opacity(0.7)
            }
            HStack(spacing: 8) {
                Button { answer(false) } label: { keyed("Stop", "delete.left") }
                    .buttonStyle(GlassTextButton(prominent: true))
                    .keyboardShortcut(.cancelAction)
                Button { answer(true) } label: { keyed("Start now", "return") }
                    .buttonStyle(GlassTextButton(prominent: false))
                    .keyboardShortcut(.defaultAction)
            }
        }
    }

    /// No answer in time means no, so the countdown sits on Cancel.
    func question(_ summary: String) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            line(summary + "?")
            HStack(spacing: 8) {
                Button { answer(false) } label: { keyed("Cancel (\(secondsLeft))", "delete.left") }
                    .buttonStyle(GlassTextButton(prominent: false))
                    .keyboardShortcut(.cancelAction)
                Button { answer(true) } label: { keyed("Allow", "return") }
                    .buttonStyle(GlassTextButton(prominent: true))
                    .keyboardShortcut(.defaultAction)
            }
        }
    }
}

extension AnyTransition {
    /// A word coming into focus in its place: it starts the moment it is
    /// heard, on its own clock (never after the word before it), is readable
    /// within a few frames, and settles over `Theme.Motion.wordIn`.
    static var word: AnyTransition {
        Theme.Motion.reduce
            ? .opacity
            : .modifier(active: WordIn(shown: 0), identity: WordIn(shown: 1)).animation(Theme.Motion.wordIn)
    }

    /// What was there goes first, then this comes in, so two texts never overlap.
    static var inTurn: AnyTransition {
        .asymmetric(insertion: .opacity.animation(.easeOut(duration: Theme.Duration.fast).delay(0.08)),
                    removal: .opacity.animation(.easeOut(duration: 0.08)))
    }
}

/// A word on its way in: faint, a little soft, and a few points low.
struct WordIn: ViewModifier {
    var shown: Double
    func body(content: Content) -> some View {
        content
            .opacity(shown)
            .blur(radius: 2.5 * (1 - shown))
            .offset(y: 3 * (1 - shown))
    }
}

/// The words as they are recognized: each one comes into focus in its place,
/// and the box grows with it.
struct SpokenWords: View, Equatable {
    let words: [String]
    var maxHeight: CGFloat = 136

    var body: some View {
        WordFlow(width: 300, maxHeight: maxHeight) {
            ForEach(Array(words.enumerated()), id: \.offset) { _, word in
                Text(word)
                    .font(.system(size: 14))
                    .contentTransition(.identity)  // a corrected word just changes
                    .transition(.asymmetric(insertion: .word, removal: .identity))
            }
        }
        // The box grows to the left: its words move with it as one, so a new
        // word never lands on one that is still on its way.
        .geometryGroup()
        .environment(\.layoutDirection, rightToLeft ? .rightToLeft : .leftToRight)
        .transition(.asymmetric(insertion: .identity, removal: .opacity.animation(.easeOut(duration: 0.08))))
        .accessibilityElement()
        .accessibilityLabel(words.joined(separator: " "))
    }

    var rightToLeft: Bool { Self.rightToLeft(words.joined(separator: " ")) }

    /// Arabic and Hebrew run the other way.
    static func rightToLeft(_ text: String) -> Bool {
        NSLocale.characterDirection(forLanguage: NLLanguageRecognizer.dominantLanguage(for: text)?.rawValue ?? "en") == .rightToLeft
    }
}

/// A written answer, word by word too, with its headings and lists. It stays
/// at its top: reading starts there while the rest comes in.
struct WrittenWords: View, Equatable {
    let text: String
    let shown: Int
    var sources: [SayEvent.Source] = []
    var pictures = false

    var body: some View {
        AnswerView(text: text, shown: shown, sources: sources, pictures: pictures)
            .geometryGroup()
            .environment(\.layoutDirection, SpokenWords.rightToLeft(text) ? .rightToLeft : .leftToRight)
            .environment(\.openURL, OpenURLAction { _ in .discarded })
            .transition(.asymmetric(insertion: .identity, removal: .opacity.animation(.easeOut(duration: 0.08))))
    }
}

/// Words in lines of at most `width`, as wide as the longest line. Past
/// `maxHeight` the last lines stay in view.
struct WordFlow: Layout {
    let width: CGFloat, maxHeight: CGFloat
    var gap: CGFloat = 4, lineGap: CGFloat = 3

    func arrange(_ subviews: Subviews, in room: CGFloat?) -> (places: [CGRect], size: CGSize) {
        var places: [CGRect] = [], x: CGFloat = 0, y: CGFloat = 0, line: CGFloat = 0, widest: CGFloat = 0
        let width = min(width, (room ?? width) + 0.5)
        for view in subviews {
            let s = view.sizeThatFits(ProposedViewSize(width: width, height: nil))
            if x > 0, x + s.width > width { x = 0; y += line + lineGap; line = 0 }
            places.append(CGRect(origin: CGPoint(x: x, y: y), size: s))
            x += s.width + gap
            line = max(line, s.height)
            widest = max(widest, x - gap)
        }
        return (places, CGSize(width: widest, height: y + line))
    }

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let size = arrange(subviews, in: proposal.width).size
        return CGSize(width: size.width, height: min(size.height, maxHeight))
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        let (places, size) = arrange(subviews, in: bounds.width)
        let up = max(0, size.height - maxHeight)
        for (view, r) in zip(subviews, places) {
            view.place(at: CGPoint(x: bounds.minX + r.minX, y: bounds.minY + r.minY - up), proposal: ProposedViewSize(r.size))
        }
    }

    /// A list's dot or number sits on the first line.
    func explicitAlignment(of guide: VerticalAlignment, in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGFloat? {
        guide == .firstTextBaseline ? subviews.first.map { $0.dimensions(in: ProposedViewSize(width: width, height: nil))[guide] } : nil
    }
}

/// Its one child at its own width, wrapped at `width`
/// (`frame(maxWidth:)` would always take the full width).
struct HugUpTo: Layout {
    let width: CGFloat
    /// What a child that scrolls may take; nil for as high as it likes.
    var height: CGFloat?
    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        subviews.first?.sizeThatFits(ProposedViewSize(width: width, height: height)) ?? .zero
    }
    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        subviews.first?.place(at: bounds.origin, proposal: ProposedViewSize(bounds.size))
    }
}

/// Three dots rising and falling one after the other.
struct ThinkingDots: View {
    var body: some View {
        TimelineView(.animation) { context in
            let t = context.date.timeIntervalSinceReferenceDate
            HStack(spacing: 6) {
                ForEach(0..<3, id: \.self) { i in
                    let wave = sin(2 * .pi * (t / 1.2 - Double(i) * 0.16))
                    Circle()
                        .frame(width: 6, height: 6)
                        .offset(y: Theme.Motion.reduce ? 0 : -3 * wave)
                        .opacity(Theme.Motion.reduce ? 0.65 + 0.3 * wave : 1)
                }
            }
        }
        .opacity(0.85)
        .frame(height: 14)
        .accessibilityElement()
        .accessibilityLabel("Thinking")
    }
}

struct GlassTextButton: ButtonStyle {
    let prominent: Bool
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 13, weight: .medium))
            .foregroundStyle(prominent ? Theme.Palette.surface : Theme.Palette.ink)
            .padding(.horizontal, 13)
            .frame(height: 28)
            .background(Capsule().fill(prominent ? AnyShapeStyle(Theme.Palette.ink) : AnyShapeStyle(.quaternary)))
            .opacity(configuration.isPressed ? 0.7 : 1)
            .contentShape(Rectangle())
    }
}

/// Navy water in the box. It comes in from the right edge and sweeps left,
/// and drains back out the way it came. Its front bulges and ripples, with a
/// few beads that run ahead of it. Everything follows from `level`, so it is
/// still at both ends.
struct Water: Shape {
    var level: CGFloat
    var animatableData: CGFloat { get { level } set { level = newValue } }

    static let seconds = 1.0
    static var flow: Animation { Theme.Motion.reduce ? .easeOut(duration: 0.2) : .timingCurve(0.25, 0.46, 0.45, 0.94, duration: seconds) }
    static let swing: CGFloat = 16
    /// How much of the colour is in it; the rest is what is under the box.
    static let depth = 0.68

    /// The front from top to bottom.
    func front(in r: CGRect) -> [CGPoint] {
        // Full and empty are both past the edge of the box, ripples included.
        let x = r.maxX + Self.swing - level * (r.width + 2 * Self.swing)
        return (0...24).map { i in
            let v = CGFloat(i) / 24
            let bulge = 0.6 * sin(.pi * v), ripple = 0.35 * sin(2 * .pi * (1.15 * v + 1.6 * level))
            return CGPoint(x: x - Self.swing * (bulge + ripple), y: r.minY + v * r.height)
        }
    }

    func path(in r: CGRect) -> Path {
        guard level > 0 else { return Path() }
        guard level < 1 else { return Path(r) }
        let line = front(in: r), far = r.maxX + 1
        var p = Path()
        p.addLines([CGPoint(x: far, y: r.minY)] + line + [CGPoint(x: far, y: r.maxY)])
        p.closeSubpath()
        for (i, v) in [0.28, 0.55, 0.8].enumerated() {
            let t = (2.2 * level + CGFloat(i) / 3).truncatingRemainder(dividingBy: 1)
            let radius = (4.5 - CGFloat(i)) * (1 - t) * sin(.pi * level)
            let x = line[Int(v * 24)].x - 2 - 26 * t
            p.addEllipse(in: CGRect(x: x - radius, y: r.minY + v * r.height - radius, width: 2 * radius, height: 2 * radius))
        }
        return p
    }
}

/// Light along the front of the water.
struct WaterLight: Shape {
    var water: Water
    var animatableData: CGFloat { get { water.level } set { water.level = newValue } }
    func path(in r: CGRect) -> Path {
        guard water.level > 0, water.level < 1 else { return Path() }
        return Path { $0.addLines(water.front(in: r)) }
    }
}

/// The box gives like a bubble when water runs in or out: wider and flatter,
/// then narrower and taller, less each time. Its right edge stays where the
/// water comes through. Still at every whole number of `turns`.
struct Wobble: GeometryEffect {
    var turns: CGFloat
    var animatableData: CGFloat { get { turns } set { turns = newValue } }
    static let seconds = 1.3

    /// Points wider and flatter.
    var give: CGFloat {
        let p = turns - turns.rounded(.down)
        return Theme.Motion.reduce ? 0 : 7 * sin(2 * .pi * 3 * p) * (1 - p) * (1 - p)
    }

    func effectValue(size: CGSize) -> ProjectionTransform {
        guard size.width > 0, size.height > 0 else { return ProjectionTransform() }
        let x = 1 + give / size.width, y = 1 - 0.7 * give / size.height
        return ProjectionTransform(CGAffineTransform(a: x, b: 0, c: 0, d: y, tx: size.width * (1 - x), ty: size.height * (1 - y) / 2))
    }
}

/// The box was tapped: it gives, springs back a little too far, and is still.
/// Around its own middle, and by the same few points for a wide box.
struct Boing: GeometryEffect {
    var turns: CGFloat
    var animatableData: CGFloat { get { turns } set { turns = newValue } }
    static let seconds = 0.6

    /// How much bigger, in parts of the box; less than nothing at first.
    func give(_ width: CGFloat) -> CGFloat {
        let p = turns - turns.rounded(.down)
        return Theme.Motion.reduce ? 0 : -min(0.2, 14 / max(1, width)) * sin(2 * .pi * 2 * p) * (1 - p) * (1 - p)
    }

    func effectValue(size: CGSize) -> ProjectionTransform {
        let s = 1 + give(size.width)
        return ProjectionTransform(CGAffineTransform(a: s, b: 0, c: 0, d: s, tx: size.width * (1 - s) / 2, ty: size.height * (1 - s) / 2))
    }
}

/// The water between the box and the edge of the screen, on its way in or
/// out: it reaches over, pours, thins out and lets go.
struct Pour: Shape {
    var level: CGFloat
    var animatableData: CGFloat { get { level } set { level = newValue } }

    func path(in r: CGRect) -> Path {
        guard level > 0, level < 0.85 else { return Path() }
        let reach = min(1, level / 0.1), strength = level < 0.5 ? 1 : (0.85 - level) / 0.35
        let left = r.maxX - reach * (r.width + 2), neck = min(9, 0.22 * r.height) * strength, mouth = min(20, 0.42 * r.height) * strength
        return Path { p in
            p.move(to: CGPoint(x: r.maxX, y: r.midY - mouth))
            p.addQuadCurve(to: CGPoint(x: left, y: r.midY - neck), control: CGPoint(x: (left + r.maxX) / 2, y: r.midY - neck))
            p.addQuadCurve(to: CGPoint(x: left, y: r.midY + neck), control: CGPoint(x: left - neck * (1 - reach), y: r.midY))
            p.addQuadCurve(to: CGPoint(x: r.maxX, y: r.midY + mouth), control: CGPoint(x: (left + r.maxX) / 2, y: r.midY + neck))
            p.closeSubpath()
        }
    }
}

/// Clear Liquid Glass on macOS 26 and later, with light along its edge and a
/// sheen from the top; the overlay's material before that. The thin veil under
/// it keeps the words readable over any window.
struct Glass<S: InsettableShape>: ViewModifier {
    let shape: S
    @Environment(\.colorScheme) var scheme

    func body(content: Content) -> some View {
        if #available(macOS 26.0, *), !Theme.Accessibility.reduceTransparency, !Theme.Accessibility.increaseContrast {
            content
                .foregroundStyle(Theme.Palette.ink)
                .shadow(color: .black.opacity(scheme == .dark ? 0.35 : 0), radius: 1.5, y: 0.5)
                .background(shape.fill(sheen))
                .background(Color.clear.glassEffect(.clear, in: shape).opacity(0.93))
                .background(shape.fill(scheme == .dark ? Color.black.opacity(0.24) : .white.opacity(0.25)))
                .overlay(Film(shape: shape))
                .shadow(color: .black.opacity(0.2), radius: 12, y: 5)
        } else {
            content.floatingSurface(shape, material: .regularMaterial)
        }
    }

    var sheen: LinearGradient {
        let top = scheme == .dark ? 0.2 : 0.4
        return LinearGradient(stops: [.init(color: .white.opacity(top), location: 0), .init(color: .white.opacity(top / 6), location: 0.4),
                                      .init(color: .clear, location: 0.7), .init(color: .white.opacity(top / 2.5), location: 1)],
                              startPoint: .top, endPoint: .bottom)
    }
}
