import Testing

@testable import QwenFallCore

/// An unplugged monitor left QwenFall looking at its last picture for minutes.
@Suite struct ScreenSightTests {
    let monitor = DisplayGeometry(id: 4, x: 0, y: 0, widthPt: 2560, heightPt: 1440, scale: 1)
    let laptop = DisplayGeometry(id: 1, x: 2560, y: 796, widthPt: 1800, heightPt: 1169, scale: 2)
    let laptopAlone = DisplayGeometry(id: 1, x: 0, y: 0, widthPt: 1800, heightPt: 1169, scale: 2)

    /// What each check says, half a second apart or at the given times.
    func checks(_ s: inout ScreenSight, _ at: [(Double, [DisplayGeometry])]) -> [Bool] {
        var out: [Bool] = []
        for (now, displays) in at { out.append(s.lost(now: now, displays: displays)) }
        return out
    }

    @Test func anUnpluggedMonitorIsNoticedOnceWhenTheDisplaysSettle() {
        var s = ScreenSight(displays: [monitor, laptop], needsFrames: true)
        s.lastFrame = 10
        let told = checks(&s, [(10.1, [monitor, laptop]), (10.6, []), (11.1, [laptop]), (11.6, [laptopAlone]), (12.1, [laptopAlone]), (12.6, [laptopAlone])])
        #expect(told == [false, false, false, false, true, false])
    }

    @Test func picturesThatStopAreNoticed() {
        var s = ScreenSight(displays: [laptopAlone], needsFrames: true)
        let before = checks(&s, [(60, [laptopAlone])])  // none yet: still starting, or locked
        s.lastFrame = 60
        let after = checks(&s, [(69, [laptopAlone]), (70.5, [laptopAlone])])
        #expect(before == [false] && after == [false, true])
    }

    @Test func aPrivateAppMaySendNone() {
        var s = ScreenSight(displays: [laptopAlone], needsFrames: false)
        s.lastFrame = 1
        let told = checks(&s, [(600, [laptopAlone])])
        #expect(told == [false])
    }

    @Test func aPluggedInMonitorAndANewResolutionAreNoticed() {
        for now in [[laptopAlone, DisplayGeometry(id: 4, x: 1800, y: 0, widthPt: 2560, heightPt: 1440, scale: 1)],
                    [DisplayGeometry(id: 1, x: 0, y: 0, widthPt: 1512, heightPt: 982, scale: 2)]] {
            var s = ScreenSight(displays: [laptopAlone], needsFrames: true)
            s.lastFrame = 1
            let told = checks(&s, [(1.5, now), (2, now), (2.5, now)])
            #expect(told == [false, true, false])
        }
    }

    typealias Front = DisplayFollower.Front

    /// Runs the checks, from the pointer and app 7 on display 1.
    func follow(from front: Front? = Front(pid: 7, display: 1), working: Bool = false, _ at: [(UInt32?, Front?)]) -> [UInt32?] {
        var f = DisplayFollower(pointer: 1, front: front)
        var out: [UInt32?] = []
        for (p, w) in at { out.append(f.next(pointer: p, front: w, working: working, asking: w == nil)) }
        return out
    }

    @Test func betweenTasksTheLastMoveToAnotherDisplayCounts() {
        let a = Front(pid: 7, display: 1), b = Front(pid: 8, display: 2)
        // Crossing display 2 on the way to 3, then an app in front on 2, then nothing new.
        #expect(follow([(1, a), (2, a), (3, a), (3, a), (3, b), (3, b)]) == [nil, nil, nil, 3, 2, nil])
    }

    @Test func duringATaskOnlyWhatIsInFrontCounts() {
        // Its own pointer moves are not the user's, also not once it is done.
        let a = Front(pid: 7, display: 1), moved = Front(pid: 7, display: 4)
        var f = DisplayFollower(pointer: 1, front: a)
        var out: [UInt32?] = []
        for (p, w, working) in [(2, a, true), (2, a, true), (nil, moved, true), (2, moved, true), (2, moved, false)] as [(UInt32?, Front, Bool)] {
            out.append(f.next(pointer: p, front: w, working: working, asking: false))
        }
        #expect(out == [nil, nil, 4, nil, nil])
    }

    @Test func anAppThatComesForwardCountsAlsoAfterOneWithoutWindows() {
        // Missed on a real Mac: nothing with a window in front at the start, then the same display twice.
        let none = Front(pid: 7, display: nil), b = Front(pid: 8, display: 2)
        #expect(follow(from: none, [(1, none), (1, b), (1, none), (1, Front(pid: 9, display: 2))]) == [nil, 2, nil, 2])
        // Without its window for one check: still the same app in the same place.
        #expect(follow(from: b, [(1, Front(pid: 8, display: nil)), (1, b)]) == [nil, nil])
    }

    @Test func theCommandBoxAsksAboutTheAppBehindIt() {
        // Working on 2, the user goes to the icon on 1.
        let b = Front(pid: 8, display: 2)
        #expect(follow([(2, b), (2, b), (1, b), (1, b), (1, nil)]) == [2, 2, nil, 1, 2])
    }
}

/// No pictures while nothing is asked (the owner's wish, 20 December).
@Suite struct ScreenWishTests {
    func at(_ w: inout ScreenWish, _ times: [Double]) -> [Bool] { times.map { w.wanted(now: $0, active: false) } }

    @Test func nothingIsLookedAtBeforeSomethingIsAsked() {
        var w = ScreenWish()
        #expect(at(&w, [0, 5000]) == [false, false])
    }

    @Test func thePressStartsItAndItEndsALittleAfter() {
        var w = ScreenWish()
        w.asked(now: 100)
        #expect(at(&w, [100, 109.9, 110, 200]) == [true, true, false, false])
    }

    @Test func aTaskKeepsItGoingHoweverLongItTakes() {
        var w = ScreenWish()
        w.asked(now: 0)
        let during = w.wanted(now: 500, active: true)
        #expect(during)
        #expect(at(&w, [509, 510]) == [true, false])
    }
}
