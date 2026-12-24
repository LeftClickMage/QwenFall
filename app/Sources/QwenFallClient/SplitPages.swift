import ApplicationServices
import Foundation

/// Two or more pages side by side in one window: the split view of Zen and Firefox.
///
/// 23 December, Zen 1.27.1: the window lists only the first page of a split, so an exam was read and the chat
/// beside it was not. The other pages answer when they are asked what is at a point of the screen, and from there
/// it is a few steps up to the page.
struct SplitPages {
    let container: AXNode  // what holds the pages; it lists only the first
    let pages: [AXNode]  // all of them, the one with the keys first

    /// The split of `window`, or nil without one: a page that is as wide and high as its place is alone in it.
    static func of(_ window: AXNode, in root: AXNode) -> SplitPages? {
        guard let listed = panel(under: window), let container = listed.parent,
              let whole = container.frame, let first = listed.frame, isPart(first, of: whole) else { return nil }
        var pages: [AXNode] = []
        func add(_ n: AXNode?) {
            guard let n, !pages.contains(where: { CFEqual($0.element, n.element) }) else { return }
            pages.append(n)
        }
        add(root.focused.flatMap { panel(above: $0, in: container) })
        add(listed)
        for p in points(in: whole) where !pages.contains(where: { $0.frame?.contains(p) == true }) {
            add(root.element(at: p).flatMap { panel(above: $0, in: container) })
        }
        return pages.count > 1 ? SplitPages(container: container, pages: pages) : nil
    }

    /// Enough of a margin that a border or a toolbar beside the page is no split.
    static func isPart(_ page: CGRect, of whole: CGRect) -> Bool {
        page.width < whole.width - 120 || page.height < whole.height - 160
    }

    /// Four across and three down: each page of a split has one of them, also of four beside each other.
    static func points(in r: CGRect) -> [CGPoint] {
        [0.3, 0.55, 0.8].flatMap { y in [0.125, 0.375, 0.625, 0.875].map { x in CGPoint(x: r.minX + r.width * x, y: r.minY + r.height * y) } }
    }

    /// The page that a window lists, by its subrole: a few levels down, and never inside a page.
    private static func panel(under window: AXNode) -> AXNode? {
        var level = [window]
        for _ in 0..<5 {
            var next: [AXNode] = []
            for n in level {
                let f = n.facts
                if f.subrole == "AXTabPanel" { return n }
                if f.role != "AXWebArea", f.role != "AXToolbar" { next += f.children }
            }
            level = next
        }
        return nil
    }

    private static func panel(above n: AXNode, in container: AXNode) -> AXNode? {
        var at = n
        for _ in 0..<120 {
            guard let up = at.parent else { return nil }
            if CFEqual(up.element, container.element) { return at }
            at = up
        }
        return nil
    }
}
