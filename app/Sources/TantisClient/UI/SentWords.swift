import SwiftUI

/// What the user just asked, as the AI got it. When the talk keys are let go
/// the words stay in the box long enough to read, and until the task does its
/// first thing; then the box gets a little bigger and shrinks into the dots,
/// around their middle, which come in saying what that is. The AI starts at
/// once; nothing of its work waits for this.
struct SentWords: Equatable {
    private(set) var words: [String]
    /// The final text is in: until then it may still change.
    private(set) var final: Bool
    /// When these words were there to read.
    private(set) var since: Double
    let start: Double
    /// When the box began to swell.
    private(set) var popped: Double?
    /// The dots took the place of the words.
    private(set) var inside = false

    static let swell = 0.14
    static let shrink = 0.22
    /// The dots take over a moment before the words are gone.
    static let arrive = swell + shrink - 0.05
    /// The dots are there at least this long, also when the task is done.
    static let dots = 0.45
    /// The final text comes within a second or so, and something to do soon after; without them, they go anyway.
    static let longestWait = 5.0

    init(words: [String], start: Double, final: Bool) {
        (self.words, self.start, self.since, self.final) = (words, start, start, final)
    }

    /// They were read along while they were said, so a glance is enough.
    static func reading(_ count: Int) -> Double { min(3, max(1.2, 0.6 + 0.16 * Double(count))) }

    /// Changed words take their time to be read again.
    mutating func update(_ new: [String], final: Bool, at t: Double) {
        guard popped == nil else { return }
        if new != words { (words, since) = (new, t) }
        self.final = self.final || final
    }

    /// `hold`: there is nothing yet to say in their place.
    func stepped(to t: Double, hold: Bool = false) -> SentWords? {
        var now = self
        if let popped {
            now.inside = t - popped > Self.arrive
            return t - popped > Self.arrive + Self.dots ? nil : now
        }
        if t - start > Self.longestWait || final && !hold && t - since > Self.reading(words.count) { now.popped = t }
        return now
    }
}

/// Bigger or smaller around the middle of the dots, which is where it is for
/// the dots alone: in the top right corner of the box. Nothing moves
/// sideways, and nothing is laid out again.
struct AroundDots: GeometryEffect {
    var scale: CGFloat
    /// From the top right corner of the view to the box.
    let inset: CGSize
    var animatableData: CGFloat { get { scale } set { scale = newValue } }
    /// The box with only the dots in it.
    static let dots = CGSize(width: 56, height: 32)
    static let swollen: CGFloat = 1.05
    /// So small that it is out of sight behind the dots.
    static let gone: CGFloat = 0.1

    func middle(_ size: CGSize) -> CGPoint { CGPoint(x: size.width - inset.width - Self.dots.width / 2, y: inset.height + Self.dots.height / 2) }

    func effectValue(size: CGSize) -> ProjectionTransform {
        let m = middle(size)
        return ProjectionTransform(CGAffineTransform(a: scale, b: 0, c: 0, d: scale, tx: m.x * (1 - scale), ty: m.y * (1 - scale)))
    }
}

/// The words on their way: whole until they are about as small as the dots.
struct IntoDots: ViewModifier, @preconcurrency Animatable {
    /// 0 to 1.
    var p: Double
    let inset: CGSize
    var animatableData: Double { get { p } set { p = newValue } }

    func body(content: Content) -> some View {
        content
            .modifier(AroundDots(scale: 1 - (1 - AroundDots.gone) * p, inset: inset).ignoredByLayout())
            .opacity(min(1, (1 - p) / 0.2))
    }
}

extension AnyTransition {
    /// The dots, as the words arrive: they pop up around the same middle.
    @MainActor static func fromWords(_ inset: CGSize) -> AnyTransition {
        if Theme.Motion.reduce { return .opacity }
        let small = AnyTransition.modifier(active: AroundDots(scale: 0.6, inset: inset), identity: AroundDots(scale: 1, inset: inset))
        return .asymmetric(
            insertion: small.animation(.spring(response: 0.3, dampingFraction: 0.5)).combined(with: .opacity.animation(.easeOut(duration: 0.05))),
            removal: bubble)
    }
}
