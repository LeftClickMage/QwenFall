import Foundation
import Testing
@testable import QwenFallCore

/// Settings > Apply with Simplify edits the user's own text file. The person is made up.
@Suite struct ApplyDetailsTests {
    let sample = """
    # Your details
    First name: Sam
    Phone number: 555 0100

    # ---- Where you live
    City: Lakewood
    Zip code: 07000
    Are you a U.S. citizen?: Yes
    Resume for film, video: ~/film.pdf
    Shift available: Day | Any
    """

    func field(_ key: String) -> ApplyDetails.Field { ApplyDetails.known.first { $0.key == key }! }

    func folder() throws -> URL {
        let d = FileManager.default.temporaryDirectory.appendingPathComponent("apply-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: d, withIntermediateDirectories: true)
        return d
    }

    @Test func readsWhatIsThere() {
        let d = ApplyDetails(sample)
        #expect(d[field("First name")] == "Sam")
        #expect(d[field("Phone")] == "555 0100")
        #expect(d[field("State")] == "")
        #expect(d.others.map(\.question) == ["Are you a U.S. citizen?", "Resume for film, video", "Shift available"])
        #expect(d.others.map(\.isFile) == [false, true, false])
        #expect(d.others[2].answer == "Day | Any")
    }

    @Test func theSearchFindsQuestionsAndAnswers() {
        let d = ApplyDetails(sample + "\nPreviously worked here: No\nResume: ~/cv.pdf\n")
        #expect(d.found("") == nil && d.found("  ?") == nil)
        #expect(d.found("citizen") == ["Are you a U.S. citizen?"])
        #expect(d.found("RESUME")?.isSuperset(of: ["Resume", "Resume for film, video"]) == true)  // its title has accents
        #expect(d.found("worked before") == ["Previously worked here"])
        #expect(d.found("lakewood")?.contains("City") == true)
        #expect(d.found("mobile number")?.contains("Phone") == true)  // another name of it
        #expect(d.found("zebra") == [])
    }

    @Test func aChangeTouchesOneLine() {
        var d = ApplyDetails(sample)
        d.set("Phone", to: "555 0199")
        d.set("Are you a U.S. citizen?", to: "No")
        #expect(d.text == sample.replacingOccurrences(of: "Phone number: 555 0100", with: "Phone number: 555 0199").replacingOccurrences(of: "citizen?: Yes", with: "citizen?: No") + "\n")
    }

    @Test func aNewAnswerGoesBesideItsNeighbours() {
        var d = ApplyDetails(sample)
        d.set("State", to: "New Jersey")
        d.set("Address", to: "1 Main St")
        let at = { (s: String) in d.lines.firstIndex(of: s)! }
        #expect(at("Address: 1 Main St") + 1 == at("City: Lakewood"))
        #expect(at("City: Lakewood") + 1 == at("State: New Jersey"))
        d.set("Major", to: "Film")
        #expect(d.lines.last == "Major: Film")
        d.set("GPA", to: "")
        #expect(!d.text.contains("GPA"))
    }

    @Test func linesStayLines() {
        var d = ApplyDetails()
        d.set("# Shift: day or night?", to: "Day\nor night")
        #expect(d.lines == ["Shift - day or night?: Day or night"])
        d.set(" : ", to: "x")
        #expect(d.lines.count == 1)
        d.set("Shift - day or night?", to: "")
        #expect(d.others == [.init(question: "Shift - day or night?", answer: "")])
        d.remove("shift - day or night?")
        #expect(d.text == "")
    }

    @Test func theFirstLineWithAnAnswerCounts() {
        var d = ApplyDetails("City:\nCity: Lakewood\n")
        #expect(d[field("City")] == "Lakewood")
        d.set("City", to: "Trenton")
        #expect(d.lines == ["City:", "City: Trenton"])
    }

    @Test func whatTheBrainAddedMeanwhileStays() throws {
        let dir = try folder(), file = dir.appendingPathComponent(ApplyDetails.fileName)
        #expect(try ApplyDetails.load(dir) == nil)
        try ApplyDetails.change(dir) { $0.set("City", to: "Lakewood") }
        #expect(try String(contentsOf: file, encoding: .utf8).hasPrefix("# Your answers"))
        try (String(contentsOf: file, encoding: .utf8) + "Shift available: Day\n").write(to: file, atomically: true, encoding: .utf8)
        try ApplyDetails.change(dir) { $0.set("State", to: "New Jersey") }
        let now = try #require(try ApplyDetails.load(dir))
        #expect(now.others.map(\.question) == ["Shift available"])
        #expect(now[field("City")] == "Lakewood" && now[field("State")] == "New Jersey")
        #expect(try FileManager.default.attributesOfItem(atPath: file.path)[.posixPermissions] as? Int == 0o600)
        #expect(try FileManager.default.contentsOfDirectory(atPath: dir.path) == [ApplyDetails.fileName])
    }

    @Test func aLinkedFileStaysALink() throws {
        let dir = try folder(), real = try folder().appendingPathComponent("mine.txt")
        try "City: Lakewood\n".write(to: real, atomically: true, encoding: .utf8)
        try FileManager.default.createSymbolicLink(at: dir.appendingPathComponent(ApplyDetails.fileName), withDestinationURL: real)
        try ApplyDetails.change(dir) { $0.set("City", to: "Trenton") }
        #expect(try String(contentsOf: real, encoding: .utf8) == "City: Trenton\n")
    }

    @Test func aFileThatCannotBeReadIsNeverWrittenOver() throws {
        let dir = try folder(), file = dir.appendingPathComponent(ApplyDetails.fileName), odd = Data([0x43, 0xFF, 0xFE, 0x00])
        try odd.write(to: file)
        #expect(throws: ApplyDetails.Trouble.unreadable) { try ApplyDetails.change(dir) { $0.set("City", to: "Trenton") } }
        #expect(try Data(contentsOf: file) == odd)
    }
}

/// The menus of the same page.
@Suite struct ApplyChoicesTests {
    func hit(_ list: [ApplyDetails.Choice], _ answer: String) -> String? { list.first { $0.fits(answer) }?.title }

    @Test func whatTheFileSaysInItsOwnWordsIsFound() {
        #expect(hit(ApplyDetails.disability, "No, I do not have a disability") == "No, I don't have a disability")
        #expect(hit(ApplyDetails.disability, "No") == "No, I don't have a disability")
        #expect(hit(ApplyDetails.veteran, "I\u{2019}m not a protected veteran") == "No, I am not a protected veteran")
        #expect(hit(ApplyDetails.degrees, "Bachelor's Degree | BS") == "Bachelor's degree")
        #expect(hit(ApplyDetails.howHeard, "LinkedIn | Other") == "LinkedIn")
        #expect(hit(ApplyDetails.pronouns, "he/him/his") == "He/him/his")
        #expect(hit(ApplyDetails.states, "nj") == "New Jersey")
        #expect(hit(ApplyDetails.countries, "United States") == "United States of America")
        #expect(hit(ApplyDetails.races, "Decline to self-identify") == "I do not wish to answer")
        #expect(hit(ApplyDetails.genders, "Agender") == nil)
        #expect(hit(ApplyDetails.genders, "") == nil)
    }

    @Test func everyLineOfAMenuIsItself() {
        for case .menu(let list, _) in ApplyDetails.known.map(\.kind) {
            #expect(Set(list.map(\.value)).count == list.count)
            for c in list { #expect(list.first { $0.fits(c.value) } == c && list.filter { $0.fits(c.title) } == [c], "\(c.title)") }
        }
        #expect(ApplyDetails.states.count == 51)
        #expect(ApplyDetails.countries.count > 190)
    }

    @Test func yesAndNoInTheOtherAnswers() {
        let d = ApplyDetails("Can you work on weekends?: yes\nWhy us?: No reason\nShift: Yes | Day\nEmpty:\n")
        #expect(d.others.map(\.isYesNo) == [true, false, false, false])
    }
}
