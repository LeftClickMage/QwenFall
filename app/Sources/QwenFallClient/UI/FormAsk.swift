import QwenFallCore
import SwiftUI

/// What the corner box shows of a form's questions: one at a time.
struct AskContent: Equatable {
    var question: FormQuestion
    var number = 1
    var of = 1
    /// Answered before, and looked at once more.
    var picked: String?
}

/// "Have you applied to this company before?  [Yes] [No]": a question that a
/// form asks and the user's file does not answer.
struct FormAsk: View {
    let ask: AskContent
    var pick: (String) -> Void = { _ in }
    var back: () -> Void = {}
    var later: () -> Void = {}
    var draft: Binding<String> = .constant("")
    @ViewState private var typed = ""
    @ViewState private var typing = false

    static let width: CGFloat = 320
    /// Short choices stand side by side, sentences one under the other.
    static func sideBySide(_ choices: [String]) -> Bool { choices.allSatisfy { $0.count <= 18 } }
    var choices: [String] { ask.question.choices }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .firstTextBaseline) {
                Text(ask.of > 1 ? "Question \(ask.number) of \(ask.of)" : "The form asks").font(.system(size: 12)).opacity(0.7)
                Spacer(minLength: 8)
                if ask.number > 1 { small("Back", back) }
                small("Not now", later)
            }
            Text(ask.question.question).font(.system(size: 14, weight: .medium)).lineSpacing(2).lineLimit(8).fixedSize(horizontal: false, vertical: true)
            if let note = ask.question.note { Text(note).font(.system(size: 12)).opacity(0.7).lineLimit(3).fixedSize(horizontal: false, vertical: true) }
            if !choices.isEmpty { buttons }
            if choices.isEmpty || typing {
                AnswerBox(text: $typed) { pick(typed) }
            } else {
                small("Something else\u{2026}") { typing = true }
            }
        }
        .frame(width: Self.width, alignment: .leading)
        .onAppear {
            if !draft.wrappedValue.isEmpty { (typed, typing) = (draft.wrappedValue, true) } else if choices.isEmpty { typed = ask.picked ?? "" }
        }
        .onChange(of: typed) { _, now in draft.wrappedValue = now }
    }

    @ViewBuilder private var buttons: some View {
        if Self.sideBySide(choices) {
            Wrapped(spacing: 8) { ForEach(choices, id: \.self) { c in Button(c) { pick(c) }.buttonStyle(GlassTextButton(prominent: c == ask.picked)) } }
        } else if choices.count > 6 {
            ScrollView { rows }.frame(height: 250)
        } else { rows }
    }

    private var rows: some View {
        VStack(alignment: .leading, spacing: 6) {
            ForEach(choices, id: \.self) { c in Button { pick(c) } label: { Text(c).multilineTextAlignment(.leading) }.buttonStyle(ChoiceRow(chosen: c == ask.picked)) }
        }
    }

    private func small(_ title: String, _ act: @escaping () -> Void) -> some View {
        Button(title, action: act).buttonStyle(.plain).font(.system(size: 12)).opacity(0.7).contentShape(Rectangle())
    }
}

/// Where an answer is typed: a box with an edge that shows on a white page,
/// too, and the arrow that sends it in its top right corner. Return sends as
/// well.
struct AnswerBox: View {
    @Binding var text: String
    let send: () -> Void
    static let arrow: CGFloat = 26
    private var empty: Bool { text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    var body: some View {
        TextField("", text: $text, prompt: Text("Type your answer").foregroundStyle(Theme.Palette.ink.opacity(0.55)), axis: .vertical)
            .textFieldStyle(.plain)
            .font(.system(size: 14))
            .foregroundStyle(Theme.Palette.ink)
            .lineLimit(3...8)
            .onSubmit { if !empty { send() } }
            .accessibilityLabel("Your answer")
            .padding(.leading, 11).padding(.vertical, 9).padding(.trailing, Self.arrow + 14)
            .frame(maxWidth: .infinity, alignment: .topLeading)
            .background(RoundedRectangle(cornerRadius: 12, style: .continuous).fill(Theme.Palette.surface))
            .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous).strokeBorder(Theme.Palette.ink.opacity(0.45), lineWidth: 1).allowsHitTesting(false))
            .overlay(alignment: .topTrailing) {
                Button(action: send) {
                    Image(systemName: "arrow.up").font(.system(size: 13, weight: .bold)).foregroundStyle(Theme.Palette.surface)
                        .frame(width: Self.arrow, height: Self.arrow)
                        .background(Circle().fill(Theme.Palette.ink.opacity(empty ? 0.35 : 1)))
                        .contentShape(Circle())
                }
                .buttonStyle(.plain).disabled(empty).padding(6)
                .help("Send").accessibilityLabel("Send the answer")
            }
    }
}

/// A choice that is a sentence: as wide as the box, on as many lines as it needs.
struct ChoiceRow: ButtonStyle {
    let chosen: Bool
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 13, weight: .medium))
            .foregroundStyle(chosen ? Theme.Palette.surface : Theme.Palette.ink)
            .fixedSize(horizontal: false, vertical: true)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.horizontal, 12).padding(.vertical, 7)
            .background(RoundedRectangle(cornerRadius: 12, style: .continuous).fill(chosen ? AnyShapeStyle(Theme.Palette.ink) : AnyShapeStyle(.quaternary)))
            .opacity(configuration.isPressed ? 0.7 : 1)
            .contentShape(Rectangle())
    }
}

/// Side by side, and on to the next line when the width is used up.
struct Wrapped: Layout {
    var spacing: CGFloat = 8

    private func places(_ width: CGFloat, _ views: Subviews) -> (size: CGSize, at: [CGPoint]) {
        var at: [CGPoint] = [], x: CGFloat = 0, y: CGFloat = 0, tall: CGFloat = 0, widest: CGFloat = 0
        for v in views {
            let s = v.sizeThatFits(.unspecified)
            if x > 0, x + s.width > width { (x, y, tall) = (0, y + tall + spacing, 0) }
            at.append(CGPoint(x: x, y: y))
            x += s.width + spacing
            tall = max(tall, s.height)
            widest = max(widest, x - spacing)
        }
        return (CGSize(width: widest, height: y + tall), at)
    }

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize { places(proposal.width ?? .infinity, subviews).size }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        for (v, p) in zip(subviews, places(bounds.width, subviews).at) { v.place(at: CGPoint(x: bounds.minX + p.x, y: bounds.minY + p.y), proposal: .unspecified) }
    }
}
