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

    @Test func plainTextsLeaveRoomForControls() {
        // 21 December: a page of formulas beside a long chat, and Submit was not listed.
        #expect(AXSearch.textLimit(limit: 400, windows: 1) == 300)
        #expect(AXSearch.textLimit(limit: 400, windows: 2) == 150)
        #expect(AXSearch.textLimit(limit: 400, windows: 0) == 300)
        #expect(AXSearch.textLimit(limit: 60, windows: 9) == 40)
    }
}
