import AppKit
import SwiftUI
import Testing
@testable import TantisApp

@Test func theStepListFollowsUntilTheUserGoesBack() {
    var f = StepFollow()
    let none = f.measured(top: 0, content: 72, viewport: 72)
    #expect(!none && f.following && !f.hiddenAbove && !f.hiddenBelow)  // a short task: nothing to do

    let grown = f.measured(top: 0, content: 240, viewport: 204)
    #expect(grown && f.hiddenBelow)  // go to the newest step
    let there = f.measured(top: -36, content: 240, viewport: 204)
    #expect(!there && f.following && f.hiddenAbove && !f.hiddenBelow)

    let up = f.measured(top: -20, content: 240, viewport: 204)
    #expect(!up && !f.following)
    let more = f.measured(top: -20, content: 264, viewport: 204)
    #expect(!more && !f.following)  // a new step leaves the reader where they are

    _ = f.measured(top: -60, content: 264, viewport: 204)
    #expect(f.following)  // back at the bottom
    let again = f.measured(top: -60, content: 288, viewport: 204)
    #expect(again)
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
}

private struct ListHost: View {
    @ObservedObject var steps: StepCount
    var body: some View {
        // Redrawn all the time, as the Now card is.
        TimelineView(.periodic(from: .now, by: 0.05)) { _ in
            StepList(count: steps.count, last: "\(steps.count - 1)", maxHeight: 204) {
                ForEach((0..<steps.count).map(String.init), id: \.self) { Text($0).frame(height: 24).id($0) }
            }
            .frame(width: 300)
        }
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
