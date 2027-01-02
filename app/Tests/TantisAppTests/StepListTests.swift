import AppKit
import SwiftUI
import Testing
@testable import TantisApp

@Test func theStepListFollowsUntilTheUserGoesBack() {
    var f = StepFollow()
    f.measured(top: 0, content: 72, viewport: 72)
    #expect(f.following && !f.hiddenAbove && !f.hiddenBelow)  // a short task: nothing to do

    f.measured(top: 0, content: 240, viewport: 204)
    #expect(f.following && f.hiddenBelow)  // a new step, not in view yet
    f.measured(top: 0.3, content: 240, viewport: 204)
    #expect(f.following)  // the card bounces as the step comes in
    f.measured(top: -36, content: 240, viewport: 204)
    #expect(f.following && f.hiddenAbove && !f.hiddenBelow)

    for top in [-34.5, -33.0, -31.5] { f.measured(top: top, content: 240, viewport: 204) }
    #expect(!f.following)  // back, however slowly
    f.measured(top: -31.5, content: 264, viewport: 204)
    #expect(!f.following)  // a new step leaves the reader where they are

    f.measured(top: -60, content: 264, viewport: 204)
    #expect(f.following)  // back at the bottom
    f.measured(top: -60, content: 288, viewport: 204)
    #expect(f.following)
}

@Test func theStepListLeavesRoomForTheRestOfThePopover() {
    let max = { StepList<EmptyView>.maxHeight(screen: $0, answer: $1) }
    #expect(max(2000, false) == 228)  // never more than nine and a half rows
    #expect(max(875, false) == 228)  // a 14-inch MacBook
    #expect(max(875, true) == 84)  // with an answer above it
    #expect(max(500, false) == 84)  // never less than three and a half
}

private final class StepCount: ObservableObject {
    @Published var count = 3
    @Published var redraws = 0
}

private struct ListHost: View {
    @ObservedObject var steps: StepCount
    var body: some View {
        // Redrawn by the test. A `TimelineView` around the list drew it without end on macOS 26.
        let _ = steps.redraws
        StepList(count: steps.count, maxHeight: 204) {
            ForEach((0..<steps.count).map(String.init), id: \.self) { Text($0).frame(height: 24).id($0) }
        }
        .frame(width: 300)
    }
}

/// In a window that is never shown: the real scroll view, moved by hand.
@MainActor @Test func theStepListScrollsWithoutAScrollbar() async throws {
    _ = NSApplication.shared
    let steps = StepCount()
    let host = NSHostingView(rootView: ListHost(steps: steps))
    let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 300, height: 400), styleMask: [.borderless], backing: .buffered, defer: false)
    window.isReleasedWhenClosed = false
    window.contentView = host
    func settle() async throws {
        for _ in 0..<8 {
            steps.redraws += 1
            host.layoutSubtreeIfNeeded()
            try await Task.sleep(nanoseconds: 50_000_000)
        }
    }
    try await settle()
    #expect(host.fittingSize.height == 72)  // as tall as three steps

    steps.count = 28
    try await settle()
    #expect(host.fittingSize.height == 204)
    let list = try #require(Shots.scrollViews(in: host).first)
    let clip = list.contentView
    var offset: CGFloat { clip.bounds.minY }
    #expect(!list.hasVerticalScroller)
    #expect(offset == CGFloat(28 * 24 - 204))  // the newest step is in view

    clip.scroll(to: NSPoint(x: 0, y: 100))
    list.reflectScrolledClipView(clip)
    try await settle()
    #expect(offset == 100)  // the redraws leave it there
    steps.count = 30
    try await settle()
    #expect(offset == 100)  // and so do new steps

    clip.scroll(to: NSPoint(x: 0, y: 30 * 24 - 204))
    list.reflectScrolledClipView(clip)
    try await settle()
    steps.count = 33
    try await settle()
    #expect(offset == CGFloat(33 * 24 - 204))  // following again
}

/// The popover itself with a long task: open, then closed while the task goes on. It has to
/// come to rest each time: on macOS 26 it once drew the Now card without end and the app hung.
@MainActor @Test func thePopoverComesToRestWhileALongTaskRuns() async throws {
    _ = NSApplication.shared
    let state = testState()
    func steps(_ n: Int) -> [Step] {
        (0..<n).map { Step(id: "s\($0)", line: "wait", text: "Step \($0)", status: $0 == n - 1 ? .active : .done) }
    }
    var task = TaskRecord(id: "1", title: "A long task", state: "active", started: Date(), mode: "background")
    task.steps = steps(3)
    state.tasks = [task]
    let host = NSHostingView(rootView: PopoverView(state: state))
    let window = NSWindow(contentRect: NSRect(origin: .zero, size: host.fittingSize), styleMask: [.borderless], backing: .buffered, defer: false)
    window.isReleasedWhenClosed = false
    window.contentView = host
    window.alphaValue = 0  // drawn like a window on the screen, seen by nobody
    window.ignoresMouseEvents = true
    window.orderFrontRegardless()
    defer { window.close() }
    /// Adds steps and waits until they have slid in; true when the newest one is in view.
    func newest(_ n: Int) async throws -> Bool {
        state.tasks[0].steps = steps(n)
        let height = CGFloat(n) * 24, start = Date()
        func list() -> NSScrollView? { Shots.scrollViews(in: host).first }
        func off() -> CGFloat { abs((list()?.documentView?.frame.height ?? 0) - height) }
        while off() > 0.1, Date().timeIntervalSince(start) < 20 {
            host.layoutSubtreeIfNeeded()
            try await Task.sleep(nanoseconds: 50_000_000)
        }
        #expect(off() <= 0.1)
        try await Task.sleep(nanoseconds: 200_000_000)
        return abs((list()?.contentView.bounds.maxY ?? 0) - height) < 1
    }
    #expect(state.current != nil)
    #expect(try await newest(28))
    #expect(try await newest(33))
    let list = try #require(Shots.scrollViews(in: host).first)
    list.contentView.scroll(to: NSPoint(x: 0, y: 100))  // the user reads an earlier step
    list.reflectScrolledClipView(list.contentView)
    try await Task.sleep(nanoseconds: 300_000_000)
    #expect(try await !newest(36))
    #expect(abs(list.contentView.bounds.minY - 100) < 1)
    list.contentView.scroll(to: NSPoint(x: 0, y: 36 * 24 - list.contentView.bounds.height))
    list.reflectScrolledClipView(list.contentView)
    try await Task.sleep(nanoseconds: 300_000_000)
    window.orderOut(nil)
    #expect(try await newest(40))
}

/// The clock of the running task goes on by itself, and only as often as it was told.
@MainActor @Test func aTickingPartIsDrawnAgainAtItsPace() async throws {
    final class Drawn { var dates: Set<Date> = [] }
    let drawn = Drawn()
    _ = NSApplication.shared
    let host = NSHostingView(rootView: Ticking(every: 0.1) { now in
        let _ = drawn.dates.insert(now)
        Text("\(now.timeIntervalSince1970)")
    })
    let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 200, height: 40), styleMask: [.borderless], backing: .buffered, defer: false)
    window.isReleasedWhenClosed = false
    window.contentView = host
    defer { window.close() }
    let start = Date()
    while drawn.dates.count < 4, Date().timeIntervalSince(start) < 10 {
        host.layoutSubtreeIfNeeded()
        try await Task.sleep(nanoseconds: 50_000_000)
    }
    #expect(drawn.dates.count >= 4)
    #expect(Double(drawn.dates.count) <= Date().timeIntervalSince(start) / 0.1 + 2)
}
