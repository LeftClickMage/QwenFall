import Testing
@testable import QwenFallCore

@Suite struct MappingAndPlanTests {
    let main = DisplayGeometry(id: 1, x: 0, y: 0, widthPt: 1512, heightPt: 982, scale: 2)

    @Test func frameSizeCapsLongEdge() {
        let (w, h) = Mapping.frameSize(widthPt: 1512, heightPt: 982, scale: 2)
        #expect(w == 1280)
        #expect(h == 831)
        let (w2, h2) = Mapping.frameSize(widthPt: 800, heightPt: 600, scale: 1)
        #expect(w2 == 800 && h2 == 600)
    }

    @Test func toGlobalAndBack() {
        let m = Mapping(shotW: 1280, shotH: 831, display: main)
        let p = m.toGlobal(640, 415)
        #expect(abs(p.x - 756.6) < 0.2)
        #expect(abs(p.y - 491.0) < 0.6)
        let s = m.toShot(p.x, p.y)
        #expect(s?.x == 640)
        #expect(s?.y == 415)
        // clamps outside points
        let c = m.toGlobal(-50, 99999)
        #expect(c.x > 0 && c.y < 982)
    }

    @Test func secondaryDisplayWithNegativeOrigin() {
        let left = DisplayGeometry(id: 2, x: -1920, y: -200, widthPt: 1920, heightPt: 1080, scale: 1)
        let m = Mapping(shotW: 1280, shotH: 720, display: left)
        let p = m.toGlobal(0, 0)
        #expect(abs(p.x - (-1919.2)) < 0.1)
        #expect(abs(p.y - (-199.25)) < 0.06)
        #expect(m.toShot(10, 10) == nil)  // that point is on the main display
        #expect(left.contains(-5, 0))
        #expect(!left.contains(5, 0))
    }

    @Test func aRetinaDisplayIsSentAtHalfItsResolution() {
        #expect(Mapping.frameSize(widthPt: 1512, heightPt: 982, scale: 2, maxEdge: 1568) == (1512, 982))
        #expect(Mapping.frameSize(widthPt: 1728, heightPt: 1117, scale: 2, maxEdge: 1568) == (1568, 1014))
        #expect(Mapping.frameSize(widthPt: 1920, heightPt: 1080, scale: 1, maxEdge: 1568) == (1568, 882))
        #expect(Mapping.frameSize(widthPt: 1280, heightPt: 800, scale: 1, maxEdge: 1568) == (1280, 800))
    }

    @Test func planClickAndDouble() throws {
        var held = HeldState()
        let m = Mapping(shotW: 1512, shotH: 982, display: DisplayGeometry(id: 1, x: 0, y: 0, widthPt: 1512, heightPt: 982, scale: 1))
        let evs = try EventPlanner.plan(.click(x: 10, y: 20, button: .left, count: 1), mapping: m, held: &held)
        // The pointer arrives, then the button is held for a moment: pages miss a press of no length.
        #expect(evs.map(\.kind) == [.mouseMove, .sleep, .mouseDown, .sleep, .mouseUp])
        #expect(evs[2].x == 10.5)
        let dbl = try EventPlanner.plan(.double(x: 10, y: 20), mapping: m, held: &held)
        #expect(dbl.filter { $0.kind == .mouseDown }.map(\.clickState) == [1, 2])
        #expect(throws: EventPlanner.PlanError.noMapping) { try EventPlanner.plan(.move(x: 1, y: 1), mapping: nil, held: &held) }
    }

    @Test func planPressWithHeldModifier() throws {
        var held = HeldState()
        _ = try EventPlanner.plan(.hold(key: "shift"), mapping: nil, held: &held)
        #expect(held.flags == 0x0002_0000)
        let evs = try EventPlanner.plan(.press(keys: ["cmd", "t"]), mapping: nil, held: &held)
        #expect(evs.map(\.describe) == [
            "key_down(cmd=0x37) flags=0x120000",
            "key_down(t=0x11) flags=0x120000",
            "key_up(t=0x11) flags=0x120000",
            "key_up(cmd=0x37) flags=0x20000",
        ])
    }

    @Test func aRepeatedKeyGoesDownAndUpEachTime() throws {
        var held = HeldState()
        let evs = try EventPlanner.plan(.press(keys: ["l", "l", "l"]), mapping: nil, held: &held)
        #expect(evs.map(\.kind) == [.keyDown, .keyUp, .keyDown, .keyUp, .keyDown, .keyUp])
        #expect(evs.allSatisfy { $0.key == "l" && $0.flags == 0 })
        #expect(held.keys.isEmpty)
    }

    @Test func holdMouseMakesMoveADrag() throws {
        var held = HeldState()
        let m = Mapping(shotW: 100, shotH: 100, display: DisplayGeometry(id: 1, x: 0, y: 0, widthPt: 100, heightPt: 100, scale: 1))
        _ = try EventPlanner.plan(.holdMouse(button: .left), mapping: m, held: &held)
        let mv = try EventPlanner.plan(.move(x: 50, y: 50), mapping: m, held: &held)
        #expect(mv.first?.kind == .mouseDrag)
        _ = try EventPlanner.plan(.hold(key: "cmd"), mapping: nil, held: &held)
        #expect(held.names == ["cmd", "mouse_left"])
        let rel = EventPlanner.releaseAll(&held)
        #expect(rel.map(\.kind) == [.mouseUp, .keyUp])
        #expect(held.isEmpty)
    }

    @Test func releaseAllAtThePressPointDragsBackThenLetsGoThere() {
        var held = HeldState()
        held.button = .left
        held.keys = ["shift"]
        let rel = EventPlanner.releaseAll(&held, at: (x: 10, y: 72))
        #expect(rel.map(\.kind) == [.mouseDrag, .mouseUp, .keyUp])
        #expect(rel[0].x == 10 && rel[0].y == 72 && rel[1].x == 10 && rel[1].y == 72)
        #expect(held.isEmpty)
    }

    @Test func typeChunksAt20UTF16Units() throws {
        var held = HeldState()
        let text = String(repeating: "a", count: 45)
        let evs = try EventPlanner.plan(.type(text: text), mapping: nil, held: &held)
        #expect(evs.map { $0.text?.count ?? 0 } == [20, 20, 5])
        // emoji are 2 UTF-16 units and must not be split
        let e = try EventPlanner.plan(.type(text: String(repeating: "\u{1F600}", count: 11)), mapping: nil, held: &held)
        #expect(e.map { $0.text?.utf16.count ?? 0 } == [20, 2])
    }

    @Test func scrollDirection() throws {
        var held = HeldState()
        let m = Mapping(shotW: 100, shotH: 100, display: DisplayGeometry(id: 1, x: 0, y: 0, widthPt: 100, heightPt: 100, scale: 1))
        let evs = try EventPlanner.plan(.scroll(x: 5, y: 5, dx: 0, dy: 120), mapping: m, held: &held)
        #expect(evs[1].dy == -3)
        let small = try EventPlanner.plan(.scroll(x: 5, y: 5, dx: 0, dy: -5), mapping: m, held: &held)
        #expect(small[1].dy == 1)
    }

    /// 23 December: a piece with a space at its edge scrambled the text in Zen.
    @Test func typedPiecesAreNotCutBesideASpace() throws {
        var held = HeldState()
        for text in ["Let f(x) = x^2 + 3x. What is f'(2)? A) 4 B) 5 C) 6 D) 7 E) 10 Which choice is correct?", "A lab measures the same rod four times, and writes it down.",
                     "a", " ", "", String(repeating: " ", count: 45), "word " + String(repeating: "x", count: 50) + " end", "\u{1F600}\u{1F600} \u{1F600}\u{1F600}\u{1F600}\u{1F600}\u{1F600}\u{1F600}\u{1F600}\u{1F600}\u{1F600}\u{1F600} a b"] {
            let pieces = try EventPlanner.plan(.type(text: text), mapping: nil, held: &held).compactMap(\.text)
            #expect(pieces.joined() == text)
            #expect(pieces.allSatisfy { $0.utf16.count <= 20 && !$0.isEmpty })
            if text.contains("choice") || text.contains("rod") {
                #expect(pieces.dropLast().allSatisfy { $0.last?.isWhitespace == false } && pieces.dropFirst().allSatisfy { $0.first?.isWhitespace == false })
            }
        }
    }

    /// 23 December: Zen moves one page for one event, whatever it says. The steps add up to the whole way.
    @Test func aLongScrollIsManySteps() throws {
        var held = HeldState()
        let m = Mapping(shotW: 100, shotH: 100, display: DisplayGeometry(id: 1, x: 0, y: 0, widthPt: 100, heightPt: 100, scale: 1))
        for (dx, dy) in [(0, 60_000), (0, -2_600), (900, 0), (-500, 1_000)] {
            let steps = try EventPlanner.plan(.scroll(x: 5, y: 5, dx: dx, dy: dy), mapping: m, held: &held).filter { $0.kind == .scroll }
            #expect(steps.count > 1 && steps.allSatisfy { abs($0.dx) <= 10 && abs($0.dy) <= 10 })
            #expect(steps.map(\.dy).reduce(0, +) == -Int((Double(dy) / 40).rounded()))
            #expect(steps.map(\.dx).reduce(0, +) == -Int((Double(dx) / 40).rounded()))
        }
    }

    /// 23 December: Safari takes 25 quick presses for one. Up and down are held a moment each; the video keys are not.
    @Test func arrowsPressedManyTimesAreHeld() throws {
        var held = HeldState()
        for (count, hold) in [(25, 100), (200, 25)] {
            let evs = try EventPlanner.plan(.press(keys: Array(repeating: "down", count: count)), mapping: nil, held: &held)
            #expect(evs.filter { $0.kind == .keyDown }.count == count && evs.filter { $0.kind == .keyUp }.count == count)
            #expect(evs.map(\.ms).max() == hold && evs.map(\.ms).reduce(0, +) <= 6000)
        }
        for keys in [["down"], ["l", "l", "l"], ["cmd", "down"]] {
            #expect(try EventPlanner.plan(.press(keys: keys), mapping: nil, held: &held).allSatisfy { $0.kind != .sleep })
        }
    }
}
