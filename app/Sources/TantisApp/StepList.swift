import TantisClient
import SwiftUI

/// Whether the step list keeps to its newest step, from where its rows are.
/// On its own so it can be tested.
struct StepFollow: Equatable {
    private(set) var following = true
    /// The first row's top from the list's top (negative once scrolled), and
    /// the heights of all rows and of the part that shows.
    private(set) var top: CGFloat = 0, content: CGFloat = 0, viewport: CGFloat = 0

    /// The furthest the rows have gone up at this size, and how far down from there is the user's doing.
    /// The card bounces a little with each new step, which moves the rows by a part of a point.
    private var furthest: CGFloat = 0
    static let slack: CGFloat = 4

    var hiddenAbove: Bool { top < -0.5 }
    var hiddenBelow: Bool { top + content > viewport + 0.5 }

    /// Takes a new measurement.
    mutating func measured(top: CGFloat, content: CGFloat, viewport: CGFloat) {
        let resized = content != self.content || viewport != self.viewport
        // Rows that move down without a change of size: the user went back.
        // Going to the newest step only ever moves them up.
        furthest = resized ? top : min(furthest, top)
        (self.top, self.content, self.viewport) = (top, content, viewport)
        if top + content <= viewport + Self.slack { following = true } else if top > furthest + Self.slack { following = false }
    }
}

/// The steps of the current task, at most `maxHeight` tall, scrolling without a
/// scrollbar. A short list is exactly as tall as its rows. A fade (a line with
/// Reduce Transparency or Increase Contrast) marks an edge with more behind it.
struct StepList<Rows: View>: View {
    static var row: CGFloat { 24 }

    /// What the main screen leaves for the steps once the rest of the popover
    /// is there. It ends in half a row, so a long list visibly goes on.
    static func maxHeight(screen: CGFloat?, answer: Bool, needs: Int = 0, notes: Int = 0) -> CGFloat {
        let rest: CGFloat = 610 + (answer ? 190 : 0) + (needs > 0 ? 20 + 36 * CGFloat(needs) : 0) + 40 * CGFloat(notes)
        let rows = (((screen ?? 850) - rest) / row - 0.5).rounded(.down)
        return (min(9, max(3, rows)) + 0.5) * row
    }

    let count: Int
    let maxHeight: CGFloat
    @ViewBuilder let rows: () -> Rows
    @ViewState private var follow = StepFollow()

    var height: CGFloat { min(CGFloat(count) * Self.row, maxHeight) }

    var body: some View {
        let height = height
        ScrollView(.vertical) {
            ZStack(alignment: .topLeading) {
                Rectangle().fill(P.hairlineStrong).frame(width: 1).padding(.leading, 7.5).padding(.vertical, 8)
                VStack(alignment: .leading, spacing: 0, content: rows)
            }
            .onGeometryChange(for: CGRect.self) { $0.frame(in: .named("steps")) } action: { frame in
                follow.measured(top: frame.minY, content: frame.height, viewport: height)
            }
        }
        // The system keeps the newest step in view. A scroll of our own got lost while the card bounces.
        .defaultScrollAnchor(follow.following ? .bottom : nil)
        .coordinateSpace(.named("steps"))
        .scrollIndicators(.never)  // `.hidden` still shows one with a mouse connected
        .scrollBounceBehavior(.basedOnSize)
        .frame(height: height)
        .mask { fade }
        .overlay(alignment: .top) { edge(follow.hiddenAbove) }
        .overlay(alignment: .bottom) { edge(follow.hiddenBelow) }
    }

    private var solid: Bool { Theme.Accessibility.reduceTransparency || Theme.Accessibility.increaseContrast }

    private var fade: some View {
        VStack(spacing: 0) {
            end(follow.hiddenAbove && !solid, from: .top, to: .bottom)
            Color.black
            end(follow.hiddenBelow && !solid, from: .bottom, to: .top)
        }
        .animation(Theme.Motion.reduce ? nil : .easeOut(duration: Theme.Duration.fast),
                   value: [follow.hiddenAbove, follow.hiddenBelow])
    }

    private func end(_ on: Bool, from: UnitPoint, to: UnitPoint) -> some View {
        LinearGradient(colors: [.black.opacity(on ? 0 : 1), .black], startPoint: from, endPoint: to)
            .frame(height: Self.row)
    }

    private func edge(_ hidden: Bool) -> some View {
        Rectangle().fill(P.hairlineStrong).frame(height: 1).opacity(hidden && solid ? 1 : 0)
            .allowsHitTesting(false).accessibilityHidden(true)
    }
}
