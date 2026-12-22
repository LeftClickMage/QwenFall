import Foundation
import Testing
@testable import QwenFallCore

/// `open "name"`: the line instant commands send for "open Safari" and
/// "open the Downloads folder" (src/qwenfall/instant.py).
@Suite struct OpenCommandTests {
    @Test func parses() throws {
        #expect(CommandParser.parse("open \"Safari\"")?.command == .open(target: "Safari"))
        #expect(CommandParser.parse("open \"~/Projects\"")?.command == .open(target: "~/Projects"))
        #expect(CommandParser.parse("open \"\"")?.command == nil)
        #expect(CommandParser.parse("Open the app and click Send") == nil)  // prose
        let c = Command.open(target: "Safari")
        #expect(c.verb == "open" && c.isMutating && c.point == nil)
        var held = HeldState()
        #expect(try EventPlanner.plan(c, mapping: nil, held: &held).isEmpty)  // no input events
    }

    let home = "/Homes/me"
    let folders: Set<String> = ["/Homes/me", "/Homes/me/Downloads", "/Homes/me/Desktop", "/Homes/me/Projects", "/Applications"]
    let apps: [String: [String]] = [
        "/Applications": ["Safari.app", "Visual Studio Code.app", "Notes.txt"],
        "/System/Applications": ["System Settings.app", "Notes.app"],
        "/System/Applications/Utilities": ["Terminal.app"],
    ]

    func resolve(_ name: String) -> OpenTarget? {
        OpenTarget.resolve(name, home: home, isFolder: { folders.contains($0) }, list: { apps[$0] ?? [] })
    }

    @Test func resolvesFoldersAndApps() {
        #expect(resolve("downloads") == .folder(path: "/Homes/me/Downloads"))
        #expect(resolve("Desktop") == .folder(path: "/Homes/me/Desktop"))
        #expect(resolve("home") == .folder(path: "/Homes/me"))
        #expect(resolve("applications") == .folder(path: "/Applications"))
        #expect(resolve("~/Projects") == .folder(path: "/Homes/me/Projects"))
        #expect(resolve("~") == .folder(path: "/Homes/me"))
        #expect(resolve("safari") == .app(path: "/Applications/Safari.app"))
        #expect(resolve("visual studio code") == .app(path: "/Applications/Visual Studio Code.app"))
        #expect(resolve("System Settings") == .app(path: "/System/Applications/System Settings.app"))
        #expect(resolve("terminal.app") == .app(path: "/System/Applications/Utilities/Terminal.app"))
        #expect(resolve("Notes") == .app(path: "/System/Applications/Notes.app"))  // never Notes.txt
    }

    @Test func refusesFilesMissingThingsAndTraversal() {
        #expect(resolve("Nonexistent") == nil)
        #expect(resolve("") == nil)
        #expect(resolve("~/Projects/../../../etc") == nil)  // standardized, not a known folder
        #expect(resolve("/etc/passwd") == nil)  // only plain folders, never files
        #expect(resolve("~/Downloads/../Desktop") == .folder(path: "/Homes/me/Desktop"))
        #expect(resolve("Utilities/Terminal") == nil)  // app names have no slash
        #expect(resolve("~someone") == nil)
    }
}

/// 17 December: "open youtube.com" was not found before it went to the
/// browser, and "Open VS Code" and "Open Teams" found nothing.
@Suite struct OpenNicknameTests {
    @Test func aBareAddressIsAWebsite() {
        #expect(OpenTarget.webAddress("youtube.com")?.absoluteString == "https://youtube.com")
        #expect(OpenTarget.webAddress("en.wikipedia.org/wiki/Mars")?.absoluteString == "https://en.wikipedia.org/wiki/Mars")
        #expect(OpenTarget.webAddress("Visual Studio Code.app") == nil)
        #expect(OpenTarget.webAddress("Safari") == nil)
        #expect(OpenTarget.webAddress("Notes.txt") == nil)
    }

    @Test func everydayNamesHaveTheirFullNames() {
        #expect(OpenTarget.nicknames["vs code"]?.name == "Visual Studio Code")
        #expect(OpenTarget.nicknames["teams"]?.bundle == "com.microsoft.teams2")
        #expect(OpenTarget.nicknames.keys.allSatisfy { $0 == $0.lowercased() })
    }
}

/// 18 December: "Quit Ray Cast", "Quit one drive" and "Quit recast" found nothing.
@Suite struct SpokenAppNameTests {
    let open = ["Finder", "Raycast", "OneDrive", "Messages", "Orion", "Photos"]

    @Test func spacesAndAMissingSDoNotMatter() {
        #expect(OpenTarget.closest("Ray Cast", in: open) == "Raycast")
        #expect(OpenTarget.closest("one drive", in: open) == "OneDrive")
        #expect(OpenTarget.closest("message", in: open) == "Messages")
    }

    @Test func aLetterOrTwoOffIsTheSameApp() {
        #expect(OpenTarget.closest("recast", in: open) == "Raycast")
        #expect(OpenTarget.closest("Podcasts", in: open) == nil)
        #expect(OpenTarget.closest("Pages", in: open) == nil)
        #expect(OpenTarget.closest("Notes", in: open) == nil)
    }

    @Test func openFindsTheAppWithoutItsSpaces() {
        let r = OpenTarget.resolve("Ray Cast", home: "/Users/Shared", isFolder: { _ in false },
                                   list: { $0 == "/Applications" ? ["Raycast.app", "Xcode.app"] : [] })
        #expect(r == .app(path: "/Applications/Raycast.app"))
    }
}
