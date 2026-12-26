import AppKit
import Foundation
import Testing
@testable import QwenFallClient
@testable import QwenFallCore

@Suite struct AXSearchTests {
    @Test func targetSetButNotFoundReadsNoApp() {
        // Whatever app is frontmost, a missing target never falls back to it.
        let missing = "qwenfall-no-such-app-\(UUID().uuidString)"
        #expect(AXSearch.app(target: missing) == nil)
        let m = Mapping(shotW: 1280, shotH: 831, display: DisplayGeometry(id: 1, x: 0, y: 0, widthPt: 1512, heightPt: 982, scale: 2))
        let (name, els) = AXSearch.elements(of: AXSearch.app(target: missing), mapping: m)
        #expect(name == nil && els.isEmpty)
        #expect(AXSearch.windowRects(of: AXSearch.app(target: missing), mapping: m).isEmpty)
    }

    /// 23 December: Safari gave "What is x2" for x with a raised 2.
    @Test func onlyAVideosOwnBarIsListedAsASlider() {
        #expect(AXSearch.isSeekBar(role: "AXSlider", name: "Seek slider"))
        #expect(!AXSearch.isSeekBar(role: "AXSlider", name: "Volume") && !AXSearch.isSeekBar(role: "AXButton", name: "Seek"))
    }

    @Test func raisedCharactersAreWrittenAsPowers() {
        func text(_ parts: (String, Int)...) -> NSAttributedString {
            let out = NSMutableAttributedString()
            for (s, level) in parts { out.append(NSAttributedString(string: s, attributes: level == 0 ? [:] : [NSAttributedString.Key("AXSuperscript"): level])) }
            return out
        }
        #expect(RaisedText.marked(text(("What is x", 0), ("2", 1), (" when x is 3?", 0)), plain: "What is x2 when x is 3?") == "What is x^2 when x is 3?")
        #expect(RaisedText.marked(text(("10", 0), ("-3", 1), (" m and a", 0), ("1", -1)), plain: "10-3 m and a1") == "10^(-3) m and a_1")
        #expect(RaisedText.marked(text(("the 21", 0), ("st", 1), (" day", 0)), plain: "the 21st day") == "the 21st day")
        #expect(RaisedText.marked(text(("2", 0), ("3", 1)), plain: "Close 23") == "Close 23")  // its name is another
        #expect(RaisedText.mayHoldPower("x2") && !RaisedText.mayHoldPower("Mercury") && !RaisedText.mayHoldPower("2"))
        var r = RaisedText()
        #expect(r.written("x2", of: AXNode.application(pid: getpid())) == "x2")
    }

    /// The tabs and the toolbar come before the page: "Exam 2" on a tab cannot say what is raised in it, and that
    /// was taken for "not Safari", so no power of the whole page was marked.
    @Test func aTabWithANumberDoesNotEndTheSearchForPowers() {
        let power = NSMutableAttributedString(string: "x")
        power.append(NSAttributedString(string: "2", attributes: [NSAttributedString.Key("AXSuperscript"): 1]))
        var r = RaisedText(), asked = 0
        for tab in ["Exam 2", "(3) Inbox", "Section 4"] { #expect(r.written(tab) { asked += 1; return nil } == tab) }
        #expect(r.written("x2") { asked += 1; return power } == "x^2")
        for _ in 0..<20 { _ = r.written("Tab 5") { asked += 1; return nil } }
        #expect(r.written("x2") { asked += 1; return power } == "x^2" && asked == 25)
        // An engine that never says it is not asked for ever.
        var other = RaisedText(), tries = 0
        for _ in 0..<50 { _ = other.written("x2") { tries += 1; return nil } }
        #expect(tries == RaisedText.misses)
    }

    /// 23 December: Zen lists one page of a split view, and the others are looked for where they are.
    @Test func eachPageOfASplitIsLookedFor() {
        let whole = CGRect(x: 8, y: 39, width: 1783, height: 1073)
        #expect(!SplitPages.isPart(CGRect(x: 8, y: 48, width: 1775, height: 1064), of: whole))  // alone
        #expect(!SplitPages.isPart(CGRect(x: 8, y: 88, width: 1775, height: 1024), of: whole))  // under a toolbar
        for (across, down) in [(2, 1), (1, 2), (3, 1), (4, 1), (2, 2)] {
            for i in 0..<across {
                for j in 0..<down {
                    let w = whole.width / Double(across), h = whole.height / Double(down)
                    let page = CGRect(x: whole.minX + Double(i) * w, y: whole.minY + Double(j) * h, width: w, height: h)
                    #expect(SplitPages.isPart(page, of: whole))
                    #expect(SplitPages.points(in: whole).contains { page.insetBy(dx: 20, dy: 20).contains($0) })
                }
            }
        }
        #expect(AXSearch.windowRects(of: nil, mapping: nil, split: true).isEmpty)
    }

    @Test func onlyWebAddressesAreReadAndWithoutAPassword() throws {
        func read(_ s: String) throws -> String? { AXNode.webAddress(try #require(URL(string: s))) }
        #expect(try read("https://www.youtube.com/@IShowSpeed") == "https://www.youtube.com/@IShowSpeed")
        #expect(try read("https://me:secret@example.com/a?b=1") == "https://example.com/a?b=1")
        #expect(try read("file:///tmp/a.html") == nil && read("javascript:void(0)") == nil && read("about:blank") == nil)
        #expect(try read("https://example.com/" + String(repeating: "a", count: 3000)) == nil)
        #expect(AXSearch.page(of: nil) == nil)
    }

    @Test func boundTargetThatExitedReadsNoApp() throws {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/sleep")
        p.arguments = ["5"]
        try p.run()
        let id = try #require(ProcessIdentity.of(p.processIdentifier))
        // A command-line process is no NSRunningApplication, so nil is fine
        // here; it must never be some other process.
        let alive = AXSearch.app(target: "sleep", bound: id)
        #expect(alive == nil || alive?.processIdentifier == p.processIdentifier)
        p.terminate()
        p.waitUntilExit()
        #expect(AXSearch.app(target: "sleep", bound: id) == nil)  // never another process, never the frontmost app
    }

    @Test func boundTargetWinsOverName() throws {
        let me = ProcessInfo.processInfo.processIdentifier
        let id = try #require(ProcessIdentity.of(me))
        // The name points at Finder; only the bound instance (or nothing, as
        // the test runner is no GUI app) may be read, never Finder.
        let a = AXSearch.app(target: "Finder", bound: id)
        #expect(a == nil || a?.processIdentifier == me)
        #expect(a?.bundleIdentifier != "com.apple.finder")
    }

    @Test func stateReportsNoOtherFrontmostAppWhileATargetIsSet() {
        #expect(ClientSession.reportedFrontmost(name: "Mail", pid: 10, hasTarget: true, targetPID: 20) == nil)
        #expect(ClientSession.reportedFrontmost(name: "Mail", pid: 10, hasTarget: true, targetPID: nil) == nil)
        #expect(ClientSession.reportedFrontmost(name: "FixtureApp", pid: 20, hasTarget: true, targetPID: 20) == "FixtureApp")
        #expect(ClientSession.reportedFrontmost(name: "Mail", pid: 10, hasTarget: false, targetPID: nil) == "Mail")
    }

    @Test func boxesOfAFormAreListedWithoutAName() {
        #expect(AXSearch.roles.contains("AXIncrementor"))
        #expect(AXSearch.listsNameless("AXTextField") && AXSearch.listsNameless("AXIncrementor") && AXSearch.listsNameless("AXComboBox"))
        #expect(!AXSearch.listsNameless("AXButton") && !AXSearch.listsNameless("AXImage"))
    }

    @Test func secureFieldsAreNeverListed() {
        #expect(AXSearch.isSecure(role: "AXTextField", subrole: "AXSecureTextField"))
        #expect(AXSearch.isSecure(role: "AXSecureTextField", subrole: ""))
        #expect(!AXSearch.isSecure(role: "AXTextField", subrole: ""))
    }

    @Test func theWindowsThatAreSeenAreReadFirst() {
        // 22 December: the exam and Gemini side by side, four more Safari windows behind them.
        func r(_ x: Double, _ y: Double, _ w: Double, _ h: Double) -> CGRect { CGRect(x: x, y: y, width: w, height: h) }
        let exam = r(2, 42, 896, 1125), chat = r(900, 39, 900, 1130), settings = r(964, 204, 836, 600), wide = r(2, 42, 1106, 1125)
        let front = AXSearch.readingOrder([exam, chat, settings, wide], onScreen: [chat, exam, settings, wide])
        #expect(front.order == [1, 0, 2, 3] && front.seen == 2)
        // Listed by Accessibility in another order: the window server's counts.
        #expect(AXSearch.readingOrder([wide, exam, chat], onScreen: [exam, chat, wide]).order == [1, 2, 0])
        // Minimized or on another Space: after what is seen, before what is covered.
        let away = AXSearch.readingOrder([r(5, 5, 300, 300), settings, chat, nil], onScreen: [chat, settings])
        #expect(away.order == [2, 0, 3, 1] && away.seen == 1)
        // Partly covered is seen; two windows at one place are two windows.
        #expect(AXSearch.readingOrder([wide, chat], onScreen: [chat, wide]).seen == 2)
        #expect(AXSearch.readingOrder([exam, exam], onScreen: [exam, exam]) == ([0, 1], 1))
        // One window, or no list from the window server: as they come.
        #expect(AXSearch.readingOrder([chat, exam], onScreen: []) == ([0, 1], 0))
        #expect(AXSearch.frontTitle(of: nil) == nil)
    }

    /// 26 December, three browser windows: the third lay behind the video and reached out of the screen on the right and
    /// at the bottom. Nobody could see any of it, and still its links were listed among the buttons of the video.
    @Test func whatReachesOutOfTheScreenIsNotInSight() {
        let screen = CGRect(x: 0, y: 0, width: 1800, height: 1169)
        let front = CGRect(x: 2, y: 42, width: 1795, height: 1125), video = CGRect(x: 5, y: 44, width: 1795, height: 1125)
        let third = CGRect(x: 602, y: 419, width: 1795, height: 1125)
        #expect(AXSearch.readingOrder([front, video, third], onScreen: [front, video, third], screens: [screen]) == ([0, 1, 2], 1))
        // On a second display beside it, that part is seen.
        let beside = CGRect(x: 1800, y: 0, width: 1920, height: 1080)
        #expect(AXSearch.readingOrder([front, third], onScreen: [front, third], screens: [screen, beside]).seen == 2)
        #expect(AXSearch.hidden(CGRect(x: 700, y: 900, width: 80, height: 20), under: [front]))
        #expect(!AXSearch.hidden(CGRect(x: 1900, y: 900, width: 80, height: 20), under: [front]))
        #expect(!AXSearch.hidden(CGRect(x: 700, y: 900, width: 80, height: 20), under: []))
    }

    /// 25 December: an application was laid over the page of the job in a page of its own, which the browser does not call a
    /// dialog. A form that stands in a page, with no text of it underneath, is a part of that page like any other.
    @Test func aPageThatIsLaidOverAnotherOneIsTold() {
        func over(_ frame: CGRect, advert: Bool = false) -> [Int] {
            var pages = AXSearch.InnerPages()
            pages.list(0, page: 0, at: CGRect(x: 194, y: 180, width: 922, height: 106), text: true)
            pages.list(1, page: 0, at: CGRect(x: 194, y: 500, width: 1026, height: 48), text: true)
            pages.list(2, page: 0, at: CGRect(x: 1068, y: 340, width: 180, height: 50), text: false)
            let form = pages.add(frame, in: 0)
            pages.list(3, page: form, at: CGRect(x: frame.minX + 20, y: frame.minY + 40, width: 100, height: 20), text: true)
            let human = pages.add(CGRect(x: frame.minX + 20, y: frame.minY + 300, width: 300, height: 74), in: form)
            pages.list(4, page: human, at: CGRect(x: frame.minX + 30, y: frame.minY + 310, width: 20, height: 20), text: false)
            return pages.over()
        }
        #expect(over(CGRect(x: 600, y: 60, width: 600, height: 1648)) == [3, 4])
        #expect(over(CGRect(x: 194, y: 700, width: 1026, height: 1648)) == [])  // under the texts
        #expect(over(CGRect(x: 600, y: 60, width: 150, height: 90)) == [])
        #expect(AXSearch.InnerPages().over() == [])
    }

    /// 24 December, 22:36: "Save" on the page of a job board, in a window behind the one in front, was read as a box of the
    /// company's page, and "Apply" there was then taken for the last button of a form. An application is read from the
    /// window on top; the other tasks read what is behind it as well (the owner).
    @Test func anApplicationIsReadFromTheWindowOnTop() {
        let front = CGRect(x: 0, y: 39, width: 1800, height: 1130), board = CGRect(x: 393, y: 567, width: 1800, height: 1130)
        let read = AXSearch.readingOrder([board, front], onScreen: [front, board])
        #expect(read == ([1, 0], 2))  // all that is there, the one on top first
        #expect(AXSearch.onTop(read.order) { _ in true } == [1])
        #expect(AXSearch.onTop([3, 1, 0, 2]) { $0 != 3 && $0 != 2 } == [3, 1, 2])  // with the window that asks for a file
        #expect(AXSearch.onTop([4, 5]) { _ in false } == [4, 5] && AXSearch.onTop([]) { _ in true }.isEmpty)
    }

    /// 23 December: each call to an app that hangs waited 6 s, and the next question waited behind all of them.
    @Test func anAppThatHangsIsNotReadAndOneThatCannotAnswerIs() {
        func ask(_ error: AXError, after: Double) -> Bool { AXNode.answers(within: 0.1) { Thread.sleep(forTimeInterval: after); return error } }
        #expect(!ask(.cannotComplete, after: 0.11))
        #expect(ask(.cannotComplete, after: 0) && ask(.success, after: 0.11) && ask(.apiDisabled, after: 0))
        #expect(AXSearch.awake(nil, within: 0.1) == nil)
    }

    @Test func theShorterWaitEndsWithTheReading() {
        #expect(AXNode.patience == nil)
        AXNode.waiting(2) {
            #expect(AXNode.patience == 2)
            AXNode.waiting(0.5) { #expect(AXNode.patience == 0.5) }
            #expect(AXNode.patience == 2)
        }
        #expect(AXNode.patience == nil)
    }

    @Test func aWindowInTheDockHasNoPlacesOnTheScreen() {
        #expect(AXSearch.onDesk([true]) == [])  // also when it is the only one
        #expect(AXSearch.onDesk([false, true, false]) == [0, 2] && AXSearch.onDesk([]) == [])
    }

    @Test func whatIsBelowItsWindowIsNotOnTheScreen() {
        let pane = CGRect(x: 20, y: 60, width: 1000, height: 800)  // it ends at 860, the screen at 1169
        func at(_ y: Double, _ h: Double = 30) -> CGRect? { AXSearch.within(CGRect(x: 700, y: y, width: 200, height: h), pane: pane) }
        #expect(at(300) == CGRect(x: 700, y: 300, width: 200, height: 30))
        #expect(at(922) == nil && at(859.5) == nil && at(20) == nil)  // below it, at its edge, above it
        #expect(at(840) == CGRect(x: 700, y: 840, width: 200, height: 20))  // cut off
        #expect(AXSearch.within(CGRect(x: 1100, y: 300, width: 50, height: 20), pane: pane) == nil)  // beside it
        let menu = CGRect(x: 700, y: 922, width: 200, height: 30)
        #expect(AXSearch.within(menu, pane: nil) == menu && AXSearch.within(menu, pane: .zero) == menu)
    }

    @Test func aLineOfADropDownThatIsScrolledAwayIsNoPlaceToClick() {
        // 24 December: Zen gives the lines under the end of a list of states places on the page; a click there closed it.
        let box = CGRect(x: 134, y: 531, width: 298, height: 300)
        func away(_ y: Double) -> Bool { AXSearch.scrolledAway(CGRect(x: 134, y: y, width: 298, height: 32), in: box) }
        #expect(!away(531) && !away(799) && away(831) && away(1343) && away(415))
        #expect(!AXSearch.scrolledAway(CGRect(x: 0, y: 900, width: 9, height: 9), in: .zero))  // a list that says nothing of its size
        #expect(AXSearch.isListBox(role: "AXList", subrole: "AXUnknown") && AXSearch.isListBox(role: "AXList", subrole: nil))
        #expect(!AXSearch.isListBox(role: "AXList", subrole: "AXContentList") && !AXSearch.isListBox(role: "AXGroup", subrole: nil))  // a menu may hang out of it
    }

    @Test func theFilesOfAWindowThatAsksForOneAreLeftOut() {
        // 24 December: the address of the page was looked for among 2,785 files, and each look at the window waited for that.
        #expect(AXSearch.listsFiles(role: "AXOutline", identifier: "ListView") && AXSearch.listsFiles(role: "AXBrowser", identifier: ""))
        #expect(AXSearch.listsFiles(role: "AXScrollArea", identifier: "IconView"))
        #expect(!AXSearch.listsFiles(role: "AXButton", identifier: "OKButton") && !AXSearch.listsFiles(role: "AXTextField", identifier: "PathTextField"))
        #expect(!AXSearch.listsFiles(role: "AXWebArea", identifier: "") && !AXSearch.listsFiles(role: "AXGroup", identifier: ""))
    }

    @Test func aFormGoesOnAboveAndBelowItsWindow() {
        let m = Mapping(shotW: 1280, shotH: 831, display: DisplayGeometry(id: 1, x: 0, y: 0, widthPt: 1512, heightPt: 982, scale: 2))
        let below = CGRect(x: 100, y: 1964, width: 300, height: 40), above = CGRect(x: 100, y: -982, width: 300, height: 40)
        #expect(AXSearch.corners(below, m, beyond: false) == nil && AXSearch.corners(above, m, beyond: false) == nil)
        #expect(AXSearch.corners(below, m, beyond: true)?.0.y == 1662 && AXSearch.corners(above, m, beyond: true)?.0.y == -831)
        let seen = CGRect(x: 100, y: 200, width: 300, height: 40)
        #expect(AXSearch.corners(seen, m, beyond: true)?.0.y == AXSearch.corners(seen, m, beyond: false)?.0.y)
    }

    @Test func plainTextsLeaveRoomForControls() {
        // 21 December: a page of formulas beside a long chat, and Submit was not listed.
        #expect(AXSearch.textLimit(limit: 400, windows: 1) == 300)
        #expect(AXSearch.textLimit(limit: 400, windows: 2) == 150)
        #expect(AXSearch.textLimit(limit: 400, windows: 0) == 300)
        #expect(AXSearch.textLimit(limit: 60, windows: 9) == 40)
    }
}
