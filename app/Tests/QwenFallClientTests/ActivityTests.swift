import AppKit
import Foundation
import SwiftUI
import Testing
@testable import QwenFallClient

/// 26 December, the owner: the dots say what QwenFall is working on, but only under the pointer, and the bubble
/// bounces a little each time that changes.
@MainActor
@Suite struct ActivityTests {
    private func working(_ first: String? = "Opening YouTube") -> BuddyModel {
        let m = BuddyModel()
        m.visible = false
        m.autopilot = true
        m.boxRect = CGRect(x: 1700, y: 40, width: 56, height: 32)
        m.setLabel("Working", detail: first)
        return m
    }
    private let on = CGPoint(x: 1720, y: 50), away = CGPoint(x: 300, y: 300)

    @Test func theWordsShowOnlyUnderThePointer() {
        let m = working(), t = BuddyModel.now
        m.advance(pointer: away, now: t)
        #expect(m.chatBox(at: t) == ChatBoxContent(busy: true, autopilot: true))
        m.advance(pointer: on, now: t + 0.1)
        #expect(m.chatBox(at: t + 0.1) == ChatBoxContent(busy: true, activity: "Opening YouTube", autopilot: true))
        #expect(m.chatBox(at: t + 0.1)?.takesClicks == false)  // clicks still reach the window under it
        m.advance(pointer: away, now: t + 0.2)
        #expect(m.chatBox(at: t + 0.2)?.activity == nil)
    }

    @Test func qwenFallsOwnPointerDoesNotOpenIt() {
        let m = working()
        m.stepHover(on, ours: true)
        #expect(!m.onDots)
        m.stepHover(on, ours: false)
        #expect(m.onDots)
    }

    @Test func alsoBesideTheCompanion() {
        let m = working()
        m.visible = true
        m.stepHover(on, ours: false)
        #expect(m.chatBox(at: BuddyModel.now)?.activity == "Opening YouTube")
        #expect(m.labelText == "Working")  // its pill does not tell
    }

    @Test func eachChangeIsOneTap() {
        let m = working(), t = BuddyModel.now
        #expect(m.taps == 0)  // the dots have just come in
        m.setLabel("Working", detail: "Opening YouTube")
        m.setLabel("Thinking", detail: "Opening YouTube")
        m.stepActivity(at: t + 1)
        #expect(m.taps == 0)
        m.setLabel("Working", detail: "Reading the page")
        m.stepActivity(at: t + 2)
        #expect(m.taps == 1 && m.activity == "Reading the page")
        m.setLabel("Working", detail: "Clicking “Play”")  // faster than a bounce: only the newest, in its turn
        m.setLabel("Working", detail: "Writing the abstract")
        #expect(m.taps == 1 && m.activity == "Reading the page")
        m.stepActivity(at: t + 2.1)
        #expect(m.taps == 1)
        m.stepActivity(at: t + 2 + BuddyModel.betweenTaps)
        #expect(m.taps == 2 && m.activity == "Writing the abstract")
    }

    @Test func aLabelOfItsOwnSaysItToo() {
        let m = working(nil)
        #expect(m.activity == nil)
        m.setLabel("Writing section 3 of 8")
        #expect(m.activity == "Writing section 3 of 8" && m.state == .working)
        m.setLabel("Listening")
        #expect(m.activity == nil)
    }

    @Test func theBounceIsSmallAndEndsWhereItBegan() {
        for width: CGFloat in [56, 300] {
            let gives = (0...100).map { Boing(turns: CGFloat($0) / 100).give(width) }
            #expect(gives.first == 0 && abs(gives.last!) < 0.001)
            let least = gives.min()!, most = gives.max()!
            #expect(least < 0 && most > 0 && -least > most)  // in first, then a little too far out
            #expect(-least * width < 14 && -least * width > 5)
        }
    }

    /// 26 December: on their way the dots were a thick white bar, and the words jumped to the side at its end.
    @Test func theLettersGrowOutOfTheDotsWithoutABarOrAJump() throws {
        func bright(_ p: Double, _ words: String) throws -> (share: Double, columns: [Int]) {
            let size = CGSize(width: Melt.width(of: words), height: Melt.line)
            let view = Melt(p: p, words: words, width: size.width).foregroundStyle(.white).environment(\.colorScheme, .dark).frame(width: size.width, height: size.height, alignment: .trailing).background(.black)
            let r = ImageRenderer(content: view)
            r.scale = 2
            let image = NSBitmapImageRep(cgImage: try #require(r.cgImage))
            var sum = 0.0, columns: [Int] = []
            for x in 0..<image.pixelsWide {
                var most = 0.0
                for y in 0..<image.pixelsHigh {
                    let b = Double(image.colorAt(x: x, y: y)?.usingColorSpace(.deviceRGB)?.redComponent ?? 0)
                    sum += b
                    most = max(most, b)
                }
                if most > 0.5 { columns.append(x) }
            }
            return (sum / Double(image.pixelsWide * image.pixelsHigh), columns)
        }
        for words in ["Clicking “video thumbnail of Overnight In…”", "Reading"] {
            let end = try bright(1, words), nearly = try bright(0.999, words)
            #expect(end.share > 0.02)
            for p in stride(from: 0.05, through: 0.95, by: 0.05) {
                let now = try bright(p, words).share
                #expect(now < end.share * 1.3, "\(words) at \(p): \(now), the words \(end.share)")
            }
            // The drawn letters are where the text is that takes their place.
            #expect(abs(nearly.columns.first! - end.columns.first!) <= 1 && abs(nearly.columns.last! - end.columns.last!) <= 1)
            #expect(abs(nearly.share - end.share) < end.share * 0.06)
        }
    }

    /// Nothing passes its place or leaves the box, whose left edge comes along with `p`.
    @Test func everyLetterGoesStraightToItsPlace() {
        for (i, home) in [-300.0, -150, -4].enumerated() {
            let way = stride(from: 0.0, through: 1, by: 0.05).map { Melt.place(home, of: i, count: 3, at: $0) }
            #expect(abs(way.last! - home) < 0.001 && way.first! == Melt.dot(i))
            #expect(zip(way, way.dropFirst()).allSatisfy { home < Melt.dot(i) ? $1 <= $0 : $1 >= $0 })
        }
    }

    @Test func theWordsGetTheRoomTheyNeedAndNoMore() {
        #expect(Melt.width(of: "Reading") > Melt.dots.width && Melt.width(of: "Reading") < Melt.width(of: "Writing the abstract"))
        #expect(Melt.width(of: String(repeating: "wide ", count: 40)) == Melt.widest)
        #expect(Melt.ease(0, 0, 0.6) == 0 && Melt.ease(1, 0, 0.6) == 1 && Melt.ease(0.3, 0, 0.6) == 0.5)
    }
}
