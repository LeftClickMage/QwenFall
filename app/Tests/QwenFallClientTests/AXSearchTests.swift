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

    @Test func plainTextsLeaveRoomForControls() {
        // 21 December: a page of formulas beside a long chat, and Submit was not listed.
        #expect(AXSearch.textLimit(limit: 400, windows: 1) == 300)
        #expect(AXSearch.textLimit(limit: 400, windows: 2) == 150)
        #expect(AXSearch.textLimit(limit: 400, windows: 0) == 300)
        #expect(AXSearch.textLimit(limit: 60, windows: 9) == 40)
    }
}
