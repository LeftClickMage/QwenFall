import AppKit
import Foundation
import SwiftUI
import Testing
@testable import QwenFallClient

/// 26 December, the owner: the dots say what QwenFall is working on under the pointer, and each time that changes
/// the bubble bounces into the words, which go back into the dots after two seconds.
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

    private static let dots = ChatBoxContent(busy: true, autopilot: true)
    private static func says(_ words: String) -> ChatBoxContent { ChatBoxContent(busy: true, activity: words, tells: true, autopilot: true) }

    @Test func eachChangeShowsItsWordsForTwoSeconds() {
        let m = working(nil), t = BuddyModel.now + 1
        #expect(m.chatBox(at: t) == Self.dots)
        m.setLabel("Working", detail: "Opening YouTube")  // the first one, too
        m.advance(pointer: away, now: t)
        #expect(m.taps == 1 && m.chatBox(at: t) == Self.says("Opening YouTube"))
        #expect(m.chatBox(at: t)?.takesClicks == false)  // clicks still reach the window under it
        m.advance(pointer: away, now: t + 1.9)
        #expect(m.chatBox(at: t + 1.9) == Self.says("Opening YouTube"))
        m.advance(pointer: away, now: t + 2.05)
        #expect(m.chatBox(at: t + 2.05) == Self.dots)
        m.setLabel("Working", detail: "Reading the page")
        m.advance(pointer: away, now: t + 3)
        #expect(m.taps == 2 && m.chatBox(at: t + 3) == Self.says("Reading the page"))
        m.setLabel("Working", detail: "Writing the abstract")  // within the two seconds: they start anew
        m.advance(pointer: away, now: t + 4.5)
        #expect(m.taps == 3 && m.chatBox(at: t + 4.5) == Self.says("Writing the abstract"))
        m.advance(pointer: away, now: t + 6.4)
        #expect(m.chatBox(at: t + 6.4) == Self.says("Writing the abstract"))
        m.advance(pointer: away, now: t + 6.55)
        #expect(m.chatBox(at: t + 6.55) == Self.dots)
    }

    @Test func underThePointerTheWordsStay() {
        let m = working(), t = BuddyModel.now
        m.advance(pointer: on, now: t)
        m.advance(pointer: on, now: t + 5)
        #expect(m.chatBox(at: t + 5) == ChatBoxContent(busy: true, activity: "Opening YouTube", autopilot: true))
        m.setLabel("Working", detail: "Reading the page")
        m.advance(pointer: on, now: t + 6)
        #expect(m.taps == 2 && m.chatBox(at: t + 6) == Self.says("Reading the page"))
        m.advance(pointer: away, now: t + 7)  // it left, but the words have not had their time
        #expect(m.chatBox(at: t + 7)?.activity == "Reading the page")
        m.advance(pointer: away, now: t + 8.1)
        #expect(m.chatBox(at: t + 8.1) == Self.dots)
    }

    @Test func aQuestionAndSpokenWordsAreNotTalkedOver() {
        let asked = working(), t = BuddyModel.now
        asked.requestConfirm(id: "1", summary: "Press Send", countdown: 30)
        #expect(asked.chatBox(at: t)?.confirm != nil && asked.chatBox(at: t)?.activity == nil)
        let answered = working()
        answered.say("It is open.")
        #expect(answered.chatBox(at: t + 0.1)?.reply != nil && answered.chatBox(at: t + 0.1)?.activity == nil)
        let m = working(nil)
        m.microphoneOpen = true
        m.transcript("open YouTube", final: false)
        m.setLabel("Working", detail: "Opening YouTube")
        var now = t
        while now < t + 1 { now += 1 / 60; m.advance(pointer: away, now: now) }
        #expect(m.chatBox(at: now)?.words == ["open", "YouTube"] && m.chatBox(at: now)?.activity == nil)
    }

    /// What was asked gives way to what is done, which then has its two seconds, however late the final text is.
    @Test func afterTheSentWordsWhatIsDone() throws {
        for late in [0.5, 3.0] {
            let m = BuddyModel()
            m.visible = false
            m.microphoneOpen = true
            m.transcript("open YouTube", final: false)
            var now = BuddyModel.now
            func run(_ seconds: Double) { for _ in 0..<Int(seconds * 60) { now += 1 / 60; m.advance(pointer: away, now: now) } }
            run(0.5)
            m.microphoneOpen = false
            m.set(state: .thinking)
            m.setLabel("Working", detail: "Opening YouTube")
            m.stepActivity(at: now)
            run(late)  // the final text
            m.transcript("Open YouTube.")
            while m.chatBox(at: now)?.sent == true { run(0.05); #expect(now < BuddyModel.now + 20) }
            #expect(m.chatBox(at: now) == ChatBoxContent(busy: true, activity: "Opening YouTube", tells: true) && m.taps == 0)
            run(1.8)
            #expect(m.chatBox(at: now)?.activity == "Opening YouTube")
            run(0.3)
            #expect(m.chatBox(at: now) == ChatBoxContent(busy: true))
        }
    }

    @Test func thePointerShowsThemAnyTime() {
        let m = working(), t = BuddyModel.now + 3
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

    @Test func besideTheCompanionOnlyUnderThePointer() {
        let m = BuddyModel()
        m.autopilot = true
        m.boxRect = CGRect(x: 1700, y: 40, width: 56, height: 32)
        m.setLabel("Working", detail: "Opening YouTube")
        #expect(m.taps == 0 && m.chatBox(at: BuddyModel.now) == Self.dots)
        m.stepHover(on, ours: false)
        #expect(m.chatBox(at: BuddyModel.now)?.activity == "Opening YouTube")
        #expect(m.labelText == "Working")  // its pill does not tell
    }

    /// 26 December, the owner's recording: two bounces over the words just spoken, one for each thing that was
    /// only said to be working out, and then the pop into the search.
    @Test func theSpokenWordsGiveWayToTheFirstActionInOneMotion() throws {
        let search = "Searching YouTube for Mr. Beast"
        let (m, run, clock) = asked()
        run(0.02)
        m.setLabel("Thinking")
        m.setLabel("Working", detail: "Working out what to do")
        run(1.7)
        m.setLabel("Working", detail: "Working out which video it is")
        run(1.2)  // past the time to read them
        #expect(m.chatBox(at: clock())?.sent == true && m.sent?.popped == nil && m.taps == 0)
        m.setLabel("Working", detail: search)
        var turned = 0.0
        while m.chatBox(at: clock())?.sent == true { run(1.0 / 60); turned += 1.0 / 60; #expect(turned < 1 && m.taps == 0) }
        #expect(m.sentCount == 1 && m.taps == 0)  // the pop is the motion: the dots come in saying it
        #expect(m.chatBox(at: clock()) == ChatBoxContent(busy: true, activity: search, tells: true))
        run(1.9)
        #expect(m.chatBox(at: clock())?.activity == search && m.taps == 0)
        run(0.3)
        #expect(m.chatBox(at: clock()) == ChatBoxContent(busy: true))
        m.setLabel("Working", detail: "Clicking “Unwatched”")  // later ones bounce once each
        run(1)
        #expect(m.taps == 1 && m.chatBox(at: clock())?.activity == "Clicking “Unwatched”")
    }

    /// An action that is there at once does not cut the time to read, and is not lost to it, however long that is.
    @Test func anEarlyActionWaitsForTheWordsToBeRead() {
        let (m, run, clock) = asked("Can you play me a video by that channel that I have not watched yet, the newest one there is, please?")
        m.setLabel("Working", detail: "Opening YouTube")
        run(2.8)
        #expect(m.chatBox(at: clock())?.sent == true && m.taps == 0)
        run(0.6)
        #expect(m.chatBox(at: clock()) == ChatBoxContent(busy: true, activity: "Opening YouTube", tells: true) && m.taps == 0)
    }

    @Test func withoutAnActionByTheCapTheWordsGoIntoTheDots() {
        let (m, run, clock) = asked()
        m.setLabel("Working", detail: "Working out what to do")
        run(SentWords.longestWait - 0.1)
        #expect(m.chatBox(at: clock())?.sent == true)
        run(0.6)
        #expect(m.chatBox(at: clock()) == ChatBoxContent(busy: true) && m.taps == 0)
        m.setLabel("Working", detail: "Opening YouTube")
        run(0.1)
        #expect(m.taps == 1 && m.chatBox(at: clock()) == Self.plain("Opening YouTube"))
    }

    @Test func aTaskThatEndsWithoutAnActionLetsTheWordsGo() {
        let (m, run, clock) = asked()
        m.setLabel("Working", detail: "Working out what to do")
        run(0.5)
        m.setLabel("Listening")
        run(2.5)
        #expect(m.chatBox(at: clock())?.sent != true && m.taps == 0)
        run(2)
        #expect(m.chatBox(at: clock()) == nil)
    }

    @Test func workingOutWhatToDoIsForThePointerAlone() {
        let m = working(nil), t = BuddyModel.now + 1
        m.setLabel("Working", detail: "Working out what to do")
        m.advance(pointer: away, now: t)
        #expect(m.taps == 0 && m.chatBox(at: t) == Self.dots)
        m.advance(pointer: on, now: t + 0.1)
        #expect(m.chatBox(at: t + 0.1)?.activity == "Working out what to do" && m.taps == 0)
        m.setLabel("Working", detail: "Opening YouTube")  // at once: nothing bounced that it would have to wait for
        m.advance(pointer: away, now: t + 0.2)
        #expect(m.taps == 1 && m.chatBox(at: t + 0.2) == Self.says("Opening YouTube"))
    }

    /// What was asked, let go of and heard in full, the task not yet begun; with a clock that runs the frames.
    private func asked(_ words: String = "Can you play me a Mr. Beast video that I haven't watched yet?") -> (BuddyModel, (Double) -> Void, () -> Double) {
        let m = BuddyModel()
        m.visible = false
        m.boxRect = CGRect(x: 1700, y: 40, width: 56, height: 32)
        m.microphoneOpen = true
        m.transcript(words, final: false)
        var now = BuddyModel.now - 1.5  // the release is then at the real time, which `sent` takes as its start
        let run = { (seconds: Double) in for _ in 0..<max(1, Int((seconds * 60).rounded())) { now += 1.0 / 60; m.advance(pointer: CGPoint(x: 300, y: 300), now: now) } }
        run(1.5)
        m.microphoneOpen = false
        m.set(state: .thinking)
        m.transcript(words)
        return (m, run, { now })
    }

    private static func plain(_ words: String) -> ChatBoxContent { ChatBoxContent(busy: true, activity: words, tells: true) }

    @Test func eachChangeIsOneTap() {
        let m = working(), t = BuddyModel.now
        m.advance(pointer: away, now: t)
        #expect(m.taps == 1)  // the first, into a box that is up with its dots
        m.setLabel("Working", detail: "Opening YouTube")
        m.setLabel("Thinking", detail: "Opening YouTube")
        m.advance(pointer: away, now: t + 1)
        #expect(m.taps == 1)
        m.setLabel("Working", detail: "Reading the page")
        m.advance(pointer: away, now: t + 2)
        #expect(m.taps == 2 && m.activity == "Reading the page")
        m.setLabel("Working", detail: "Clicking “Play”")  // faster than a bounce: only the newest, in its turn
        m.setLabel("Working", detail: "Writing the abstract")
        #expect(m.taps == 2 && m.activity == "Reading the page")
        m.advance(pointer: away, now: t + 2.1)
        #expect(m.taps == 2)
        m.advance(pointer: away, now: t + 2.01 + BuddyModel.betweenTaps)
        #expect(m.taps == 3 && m.activity == "Writing the abstract")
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

    /// The words the box bounces into are whole at every width on the way, never cut off, and hang on the right edge.
    @Test func theWordsAreWholeFromTheFirstFrame() throws {
        let words = "Opening YouTube", full = Melt.width(of: words)
        for width in [Melt.dots.width, full / 2, full, full + 6] {
            let view = Melt(p: 0.2, words: words, width: width, whole: true).foregroundStyle(.white).environment(\.colorScheme, .dark)
                .frame(width: full + 20, height: Melt.line, alignment: .trailing).background(.black)
            let r = ImageRenderer(content: view)
            r.scale = 2
            let image = NSBitmapImageRep(cgImage: try #require(r.cgImage))
            let lit = (0..<image.pixelsWide).filter { x in (0..<image.pixelsHigh).contains { (image.colorAt(x: x, y: $0)?.usingColorSpace(.deviceRGB)?.redComponent ?? 0) > 0.25 } }
            let first = CGFloat(try #require(lit.first)) / 2, last = CGFloat(try #require(lit.last)) / 2
            #expect(first >= full + 20 - width - 0.5 && last > full + 20 - 4, "\(width): \(first) to \(last)")
            #expect(last - first > min(width, full) * 0.85, "\(width): \(first) to \(last)")
        }
    }

    @Test func theWordsGetTheRoomTheyNeedAndNoMore() {
        #expect(Melt.width(of: "Reading") > Melt.dots.width && Melt.width(of: "Reading") < Melt.width(of: "Writing the abstract"))
        #expect(Melt.width(of: String(repeating: "wide ", count: 40)) == Melt.widest)
        #expect(Melt.ease(0, 0, 0.6) == 0 && Melt.ease(1, 0, 0.6) == 1 && Melt.ease(0.3, 0, 0.6) == 0.5)
    }
}
