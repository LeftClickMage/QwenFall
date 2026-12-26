import Foundation
import QwenFallCore
import Testing
@testable import QwenFallApp

/// The boxes of Settings > Apply with Simplify and the text file under them.
@MainActor @Suite struct ApplyModelTests {
    func made(_ text: String?) throws -> (ApplyModel, URL) {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("apply-model-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let file = dir.appendingPathComponent(ApplyDetails.fileName)
        try text?.write(to: file, atomically: true, encoding: .utf8)
        let m = ApplyModel(delay: 60)
        m.open(dir)
        return (m, file)
    }
    func field(_ key: String) -> ApplyDetails.Field { ApplyDetails.groups.flatMap(\.fields).first { $0.key == key }! }

    @Test func aSpaceOnTheWayIsNotTakenAway() throws {
        let (m, file) = try made("State: Indiana\n")
        m.edit("State", "New ")
        m.flush()
        #expect(m.value(field("State")) == "New ")
        m.refresh()
        #expect(m.value(field("State")) == "New ")
        m.edit("State", "New Jersey")
        m.flush()
        #expect(try String(contentsOf: file, encoding: .utf8) == "State: New Jersey\n")
    }

    @Test func nothingIsMadeByLooking() throws {
        let (m, file) = try made(nil)
        m.refresh()
        m.flush()
        #expect(!m.fileThere && !FileManager.default.fileExists(atPath: file.path))
        m.edit("City", "Lakewood")
        m.flush()
        #expect(m.fileThere && m.value(field("City")) == "Lakewood")
    }

    @Test func aChangeByHandShowsUp() throws {
        let (m, file) = try made("City: Lakewood\n")
        try "City: Trenton\nShift available: Day\n".write(to: file, atomically: true, encoding: .utf8)
        try FileManager.default.setAttributes([.modificationDate: Date().addingTimeInterval(5)], ofItemAtPath: file.path)
        m.refresh()
        #expect(m.value(field("City")) == "Trenton")
        #expect(m.details.others.map(\.question) == ["Shift available"])
        m.remove("Shift available")
        #expect(try String(contentsOf: file, encoding: .utf8) == "City: Trenton\n")
    }

    @Test func theJobsShowUpAndAreNeverWrittenOver() throws {
        let (m, file) = try made(nil)
        #expect(m.jobs.jobs.isEmpty)
        let jobs = try #require(ApplyJobs.make(m.directory))
        #expect(jobs.deletingLastPathComponent().path == file.deletingLastPathComponent().path)
        #expect(ApplyJobs.load(m.directory).jobs.isEmpty)  // empty lines are no job
        let text = "Job title: Baker\nCompany: Rye House\nStart: Jun 2024\nEnd: Present\nDescription:\n- Company: a line of the description\n\nJob title: Usher\nCompany: The Lyric\nStart: Jan 2023\nEnd: May 2024\n"
        try text.write(to: jobs, atomically: true, encoding: .utf8)
        m.refresh()
        #expect(m.jobs.jobs.map(\.company) == ["Rye House", "The Lyric"])
        #expect(m.jobs.jobs.first?.dates == "Jun 2024 \u{2013} Present")
        #expect(m.jobs.fits("rye house") && m.jobs.fits("jobs") && !m.jobs.fits("visa"))
        #expect(ApplyJobs.make(m.directory) != nil)
        #expect(try String(contentsOf: jobs, encoding: .utf8) == text)
    }

    @Test func aFileThatIsNoTextIsLeftAlone() throws {
        let (m, file) = try made(nil)
        try Data([0xFF, 0xFE, 0x00]).write(to: file)
        m.edit("City", "Lakewood")
        m.flush()
        #expect(m.trouble != nil)
        #expect(try Data(contentsOf: file) == Data([0xFF, 0xFE, 0x00]))
    }
}
