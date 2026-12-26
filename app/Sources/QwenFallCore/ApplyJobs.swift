import Foundation

/// The user's own jobs for the "Work History" of an application: `my-jobs.txt`
/// in the data folder. The brain reads it (src/qwenfall/jobs.py); Settings
/// shows what is in it and opens it.
public struct ApplyJobs: Equatable, Sendable {
    public static let fileName = "my-jobs.txt"

    public struct Job: Equatable, Sendable {
        public var title = "", company = "", start = "", end = ""
        public var dates: String { [start, end].filter { !$0.isEmpty }.joined(separator: " \u{2013} ") }
    }

    public let jobs: [Job]

    /// The same lines as the brain takes: "Job title:" begins a job, and what stands under "Description:" is no line of its own.
    public init(_ text: String = "") {
        var out: [Job] = [], inside = false
        for raw in text.components(separatedBy: .newlines) {
            let line = raw.trimmingCharacters(in: .whitespaces)
            guard !line.hasPrefix("#"), let colon = line.firstIndex(of: ":") else { continue }
            let name = line[..<colon].trimmingCharacters(in: .whitespaces).lowercased()
            let value = line[line.index(after: colon)...].trimmingCharacters(in: .whitespaces)
            let begins = ["job title", "title", "position"].contains(name)
            if inside, !begins { continue }
            inside = name == "description"
            if begins { out.append(Job(title: value)); continue }
            guard let path = Self.lines[name] else { continue }
            if out.isEmpty { out.append(Job()) }
            out[out.count - 1][keyPath: path] = value
        }
        jobs = out.filter { !$0.title.isEmpty && !$0.company.isEmpty }
    }

    private static var lines: [String: WritableKeyPath<Job, String>] {
        ["company": \.company, "company name": \.company, "employer": \.company, "start": \.start, "start date": \.start, "from": \.start,
         "end": \.end, "end date": \.end, "to": \.end]
    }

    public func fits(_ search: String) -> Bool {
        ApplyDetails.says(["Work history jobs experience"] + jobs.flatMap { [$0.title, $0.company] }, search)
    }

    public static let template = """
    # Your jobs, for the work history of an application. Copy the lines below for each job.
    # Dates like "Jun 2024"; "Present" for a job you still have. This file stays on this Mac.

    Job title:
    Company:
    Start:
    End:
    City:
    State:
    Country: United States
    Description:

    """

    public static func load(_ directory: URL) -> ApplyJobs {
        ApplyJobs((try? String(contentsOf: directory.appendingPathComponent(fileName), encoding: .utf8)) ?? "")
    }

    /// The file, made with its empty lines when there is none yet. What is there is never written over.
    public static func make(_ directory: URL) -> URL? {
        let file = directory.appendingPathComponent(fileName), fm = FileManager.default
        if fm.fileExists(atPath: file.path) { return file }
        try? fm.createDirectory(at: directory, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
        return fm.createFile(atPath: file.path, contents: Data(template.utf8), attributes: [.posixPermissions: 0o600]) ? file : nil
    }
}
