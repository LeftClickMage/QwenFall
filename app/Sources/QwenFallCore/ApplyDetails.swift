import Foundation

/// The user's answers for application forms: `my-details.txt` in the data
/// folder, one "First name: Sam" a line. The brain reads it for every form and
/// adds answers to it (src/qwenfall/details.py); Settings edits the same lines,
/// so the boxes and the file are never two versions of the truth.
public struct ApplyDetails: Equatable, Sendable {
    public static let fileName = "my-details.txt"
    public static let sentFileName = "applications.txt"

    public enum Kind: Equatable, Sendable {
        case text, file
        /// A menu. `open`: an answer that is not in it can be typed.
        case menu([Choice], open: Bool)
        static let yesNo = Kind.menu(ApplyDetails.yesNo, open: false)
    }

    public struct Field: Identifiable, Equatable, Sendable {
        /// What the file calls it, when the line is new.
        public let key: String
        public let title: String
        public let kind: Kind
        public let hint: String
        /// Other names of the same line. The brain takes each for the same thing (tests/test_apply_settings_fields.py).
        public let also: [String]
        public var id: String { key }
        init(_ key: String, _ title: String? = nil, _ kind: Kind = .text, hint: String = "", also: [String] = []) {
            (self.key, self.title, self.kind, self.hint, self.also) = (key, title ?? key, kind, hint, also)
        }
        var names: Set<String> { Set(([key] + also).map(ApplyDetails.plain)) }
    }

    public struct Group: Identifiable, Equatable, Sendable {
        public let title: String
        public let fields: [Field]
        public var id: String { title }
    }

    // One field a line: tests/test_apply_settings_fields.py reads them.
    public static let groups: [Group] = [
        Group(title: "You", fields: [
            Field("First name", also: ["Legal first name", "Given name"]),
            Field("Last name", also: ["Legal last name", "Family name", "Surname"]),
            Field("Full name", also: ["Name", "Full legal name"]),
            Field("Preferred first name", also: ["Preferred name", "Nickname"]),
            Field("Pronouns", nil, .menu(pronouns, open: true), also: ["Preferred pronouns"]),
            Field("Email", also: ["E-mail", "Email address"]),
            Field("Phone", also: ["Phone number", "Mobile phone", "Mobile number", "Cell phone"]),
            Field("Phone type", nil, .menu(phoneTypes, open: true), also: ["Phone device type"]),
        ]),
        Group(title: "Where you live", fields: [
            Field("Address", also: ["Street address", "Address line 1", "Home address"]),
            Field("City"),
            Field("State", nil, .menu(states, open: true)),
            Field("Zip code", also: ["Zip", "Postal code"]),
            Field("Country", nil, .menu(countries, open: true)),
            Field("Location", "City, state, country", hint: "Lakewood, NJ, USA"),
        ]),
        Group(title: "School", fields: [
            Field("School", also: ["University", "College"]),
            Field("Degree", nil, .menu(degrees, open: true)),
            Field("Major", also: ["Field of study"]),
            Field("GPA", also: ["Cumulative GPA"]),
            Field("Graduation date", hint: "May 2029", also: ["Expected graduation date", "Graduation"]),
        ]),
        Group(title: "Résumé and links", fields: [
            Field("Resume", "Résumé", .file),
            Field("LinkedIn", also: ["LinkedIn profile", "LinkedIn URL"]),
            Field("GitHub", also: ["GitHub profile", "GitHub URL"]),
            Field("Website", also: ["Portfolio", "Personal website"]),
        ]),
        Group(title: "Work", fields: [
            Field("Legally authorized to work", "Allowed to work in the U.S.", .yesNo, also: ["Are you legally authorized to work in the United States?", "Authorized to work"]),
            Field("Need sponsorship", "Need visa sponsorship", .yesNo),
            Field("Are you 18 years of age or older?", "18 or older", .yesNo, also: ["Over 18", "Are you at least 18 years of age?"]),
            Field("Previously worked here", "Worked at the company before", .yesNo),
            Field("How did you hear about us", nil, .menu(howHeard, open: true), also: ["How did you hear about us?", "How did you hear about this job?"]),
            Field("Preferred work location", hint: "New York"),
            Field("Tick every office in", hint: "New York, New Jersey"),
            Field("Desired salary", also: ["Salary", "Expected salary"]),
            Field("Start date", also: ["Earliest start date", "Available start date"]),
        ]),
        Group(title: "Voluntary questions", fields: [
            Field("Gender", nil, .menu(genders, open: true)),
            Field("Are you Hispanic or Latino?", "Hispanic or Latino", .menu(hispanic, open: false)),
            Field("Race", nil, .menu(races, open: true), also: ["Race/Ethnicity"]),
            Field("Veteran status", nil, .menu(veteran, open: false)),
            Field("Disability status", nil, .menu(disability, open: false)),
        ]),
    ]
    /// The last button of a form: pressed only with a Yes here.
    public static let sends = Field("Send the application when everything is filled in", nil, .yesNo)
    static let known: [Field] = groups.flatMap(\.fields) + [sends]

    /// A line that has no box of its own above.
    public struct Other: Identifiable, Equatable, Sendable {
        public let question: String
        public let answer: String
        public var id: String { question }
        /// "Resume for film, video": the answer is a file.
        public var isFile: Bool { ApplyDetails.plain(question).hasPrefix("resume for ") }
        /// Answered with Yes or No: a menu, too.
        public var isYesNo: Bool { ApplyDetails.yesNo.contains { $0.fits(answer) } && !answer.contains(" | ") }
    }

    public private(set) var lines: [String]
    public init(_ text: String = "") {
        lines = text.components(separatedBy: .newlines)
        if lines.last == "" { lines.removeLast() }
    }
    public var text: String { lines.isEmpty ? "" : lines.joined(separator: "\n") + "\n" }

    static func plain(_ s: String) -> String {
        s.split(whereSeparator: \.isWhitespace).joined(separator: " ").trimmingCharacters(in: CharacterSet(charactersIn: " :.-*")).lowercased()
    }

    public static func oneLine(_ s: String) -> String { s.split(whereSeparator: \.isWhitespace).joined(separator: " ") }

    /// Question and answer of a line, cut where the brain cuts it: after "?:", else at the first colon.
    static func parts(_ line: String) -> (question: String, answer: String)? {
        let t = line.trimmingCharacters(in: .whitespaces)
        guard !t.isEmpty, !t.hasPrefix("#") else { return nil }
        guard let colon = t.range(of: "?:").map({ t.index(before: $0.upperBound) }) ?? t.firstIndex(of: ":"), colon > t.startIndex else { return nil }
        let q = t[..<colon].trimmingCharacters(in: .whitespaces)
        return q.isEmpty ? nil : (q, t[t.index(after: colon)...].trimmingCharacters(in: .whitespaces))
    }

    private func place(_ names: Set<String>) -> Int? {
        let at = lines.indices.filter { Self.parts(lines[$0]).map { names.contains(Self.plain($0.question)) } ?? false }
        return at.first { Self.parts(lines[$0])?.answer != "" } ?? at.first  // the brain passes over an empty line
    }

    public subscript(field: Field) -> String { place(field.names).flatMap { Self.parts(lines[$0])?.answer } ?? "" }

    public var others: [Other] {
        let taken = Self.known.reduce(into: Set<String>()) { $0.formUnion($1.names) }
        var seen = Set<String>()
        return lines.compactMap(Self.parts).filter { !taken.contains(Self.plain($0.question)) && seen.insert(Self.plain($0.question)).inserted }
            .map { Other(question: $0.question, answer: $0.answer) }
    }

    /// Whether every word of `search` is in what the row says: "resume" finds "Résumé", "worked before" finds
    /// "Worked at the company before", "lakewood" the city.
    static func says(_ texts: [String], _ search: String) -> Bool {
        let fold = { (s: String) in s.folding(options: [.caseInsensitive, .diacriticInsensitive], locale: nil).replacingOccurrences(of: "\u{2019}", with: "'") }
        let all = fold(texts.joined(separator: " \n "))
        return fold(search).split { !$0.isLetter && !$0.isNumber && !"'@.+$%".contains($0) }.allSatisfy { all.contains($0) }
    }

    /// The rows that a search leaves on the page, by the name of the question; nil when nothing is searched for.
    public func found(_ search: String) -> Set<String>? {
        guard search.contains(where: { $0.isLetter || $0.isNumber }) else { return nil }
        let fields = Self.known.filter { f in
            let answer = self[f]
            var says = [f.title, f.key, answer] + f.also
            if case .menu(let choices, _) = f.kind { says += choices.filter { $0.fits(answer) }.map(\.title) }
            return Self.says(says, search)
        }.map(\.key)
        return Set(fields + others.filter { Self.says([$0.question, $0.answer], search) }.map(\.question))
    }

    /// Writes one answer into its line; every other line stays as it is.
    public mutating func set(_ question: String, to answer: String) {
        var q = Self.oneLine(question)
        while q.hasPrefix("#") { q = String(q.dropFirst()).trimmingCharacters(in: .whitespaces) }
        let answer = Self.oneLine(answer), field = Self.known.first { $0.names.contains(Self.plain(q)) }
        guard !Self.plain(q).isEmpty else { return }
        if let i = place(field?.names ?? [Self.plain(q)]), let old = Self.parts(lines[i]) {
            if old.answer != answer { lines[i] = Self.line(old.question, answer) }
            return
        }
        guard !answer.isEmpty else { return }
        let new = Self.line(Self.safe(field?.key ?? q), answer)
        // Beside its neighbours: under the nearest one before it, else over the nearest one after it.
        if let field, let group = Self.groups.first(where: { $0.fields.contains(field) }), let n = group.fields.firstIndex(of: field) {
            if let i = group.fields[..<n].reversed().compactMap({ self.place($0.names) }).first { return lines.insert(new, at: i + 1) }
            if let i = group.fields[(n + 1)...].compactMap({ self.place($0.names) }).first { return lines.insert(new, at: i) }
        }
        lines.append(new)
    }

    public mutating func remove(_ question: String) {
        let q = Self.plain(question)
        lines.removeAll { Self.parts($0).map { Self.plain($0.question) == q } ?? false }
    }

    private static func line(_ question: String, _ answer: String) -> String { answer.isEmpty ? "\(question):" : "\(question): \(answer)" }

    /// A colon in the middle of a question would end it: "Shift: day or night?".
    private static func safe(_ question: String) -> String {
        var q = question
        while q.hasSuffix(":") { q = String(q.dropLast()).trimmingCharacters(in: .whitespaces) }
        return q.replacingOccurrences(of: ":", with: " -")
    }

    static let head = """
    # Your answers for job applications, one a line. QwenFall reads this file and adds what you tell it.
    # "LinkedIn | Other" means: the first one, or the second when a form does not have the first.
    # This file stays on this Mac. No passwords in here.


    """

    public enum Trouble: Error, Equatable { case unreadable, unwritable }

    /// nil when there is no file yet. A file that is there and cannot be read is an error: it must never be written over.
    public static func load(_ directory: URL) throws -> ApplyDetails? {
        let file = directory.appendingPathComponent(fileName)
        guard FileManager.default.fileExists(atPath: file.path) else { return nil }
        guard let text = try? String(contentsOf: file, encoding: .utf8) else { throw Trouble.unreadable }
        return ApplyDetails(text)
    }

    /// Reads the file as it is now, changes it, and puts it back in one step: the brain may have added an answer meanwhile.
    @discardableResult
    public static func change(_ directory: URL, _ edit: (inout ApplyDetails) -> Void) throws -> ApplyDetails {
        let old = try load(directory)
        var now = old ?? ApplyDetails(head)
        edit(&now)
        if let old, old == now { return now }
        let fm = FileManager.default
        let file = directory.appendingPathComponent(fileName).resolvingSymlinksInPath()
        let new = file.deletingLastPathComponent().appendingPathComponent(".\(fileName).\(UUID().uuidString)")
        do {
            if !fm.fileExists(atPath: directory.path) {
                try fm.createDirectory(at: directory, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
            }
            guard fm.createFile(atPath: new.path, contents: Data(now.text.utf8), attributes: [.posixPermissions: 0o600]) else { throw Trouble.unwritable }
            guard rename(new.path, file.path) == 0 else { throw Trouble.unwritable }
        } catch {
            try? fm.removeItem(at: new)
            throw Trouble.unwritable
        }
        return now
    }
}
