import Foundation

// What models write, set right before it is drawn (28 December 2026).

public enum AnswerRepair {
    /// A dash with room on both sides, after the end of a sentence or a colon, and before something a
    /// point could start with. A hyphen, a range ("2 - 3"), a minus sign and a dash in prose are none of these.
    static let dash = #"(?<=[.!?:;][ \t]|[.!?:;]["”'’)\]*][ \t]|[.!?:;]\*\*[ \t])[-–•][ \t]+(?=\*\*\p{L}|["“(]?[\p{Lu}\p{Lo}\p{N}$€£])"#

    /// "…nearby. - Clear a pit. - Keep water." on one line is a list: two such dashes or more,
    /// a line's own leading marker counting as one. A single one is left alone.
    public static func runTogether(_ line: String) -> [String] {
        guard let re = try? NSRegularExpression(pattern: dash) else { return [line] }
        let text = line as NSString
        // Not inside `code`.
        let found = re.matches(in: line, range: NSRange(location: 0, length: text.length))
            .filter { text.substring(to: $0.range.location).filter { $0 == "`" }.count % 2 == 0 }
        let marked = line.range(of: #"^\s*[-*•]\s"#, options: .regularExpression) != nil
        guard !found.isEmpty, found.count + (marked ? 1 : 0) >= 2 else { return [line] }
        var out: [String] = [], from = 0
        for (i, m) in found.enumerated() {
            let part = text.substring(with: NSRange(location: from, length: m.range.location - from)).trimmingCharacters(in: .whitespaces)
            // What stands before the first dash is the sentence that leads in, or the first point.
            if !part.isEmpty { out.append(i == 0 || part.hasPrefix("- ") ? part : "- " + part) }
            from = m.range.location + m.range.length
        }
        let last = text.substring(from: from).trimmingCharacters(in: .whitespaces)
        if !last.isEmpty { out.append("- " + last) }
        return out
    }

    /// Words a full stop belongs to, so it ends no sentence.
    private static let short: Set<String> = ["e.g", "i.e", "vs", "etc", "mr", "mrs", "ms", "dr", "prof", "st", "approx", "no", "fig", "u.s", "u.k", "a.m", "p.m", "jr", "sr", "inc", "mt"]

    /// The first sentence and what follows it, nil where there is only one.
    public static func lead(_ text: String) -> (lead: String, rest: String)? {
        guard let re = try? NSRegularExpression(pattern: #"[.!?]["”')\]]?(\*\*)?[ \t]+(?=["“(*]*[\p{Lu}\p{N}])|[。！？]"#) else { return nil }
        let all = text as NSString
        for m in re.matches(in: text, range: NSRange(location: 0, length: all.length)) {
            let head = all.substring(to: m.range.location + m.range.length).trimmingCharacters(in: .whitespaces)
            let word = all.substring(to: m.range.location).split(separator: " ").last.map { $0.lowercased() } ?? ""
            // "1." and "J." start something, they do not end it.
            if short.contains(word) || word.count == 1 && word.first!.isLetter && word.first!.isASCII || head.count < 12 { continue }
            if head.components(separatedBy: "**").count % 2 == 0 || head.filter({ $0 == "`" }).count % 2 == 1 { continue }
            let rest = all.substring(from: m.range.location + m.range.length).trimmingCharacters(in: .whitespaces)
            return rest.isEmpty ? nil : (head, rest)
        }
        return nil
    }

    // MARK: Signs that are no markdown

    /// "FX3 (~$4,000) and C80 (~$3,300)" was drawn with a line through all between the two signs (28 December): to Apple's
    /// reader one ~ strikes out as ~~ does. In "2*3 and 4*5" it takes the stars away, in __init__ the underscores. Such a
    /// sign is kept from the reader as a stand-in and put back after it (`putBack`), also in `code`, where a backslash would
    /// show. What is meant stays: ~~$999~~ $799 is struck out, **N**ational is bold.
    private static let signs: [NSRegularExpression] = [
        #"(?<![~\\])~(?!~)"#,  // "about", 5~10, ~/Documents, H~2~O
        #"(?<=\p{N})\*(?=[\p{L}\p{N}])|(?<=[\p{L}\p{N}])\*(?=\p{N})|(?<=\b\p{L})\*(?=\p{L}\b)|(?<=\p{N})\*\*(?=\p{N})"#,  // 5*3, 2*x, a*b, 2**8
        #"(?<!\w)__[a-z0-9]+(?:_[a-z0-9]+)*__(?!\w)"#,  // __init__
    ].map { try! NSRegularExpression(pattern: $0) }
    /// Punctuation like the signs themselves, so that ~**$5** is still bold, and of a script that no answer is written in.
    private static let standIns: [(sign: String, standIn: String)] = [("~", "\u{12470}"), ("*", "\u{12471}"), ("_", "\u{12472}")]

    public static func keepSigns(_ text: String) -> String {
        guard text.contains(where: { "~*_".contains($0) }) else { return text }
        let out = NSMutableString(string: text)
        for (re, (sign, standIn)) in zip(signs, standIns) {
            for m in re.matches(in: out as String, range: NSRange(location: 0, length: out.length)).reversed() {
                out.replaceOccurrences(of: sign, with: standIn, range: m.range)
            }
        }
        return out as String
    }

    public static func putBack(_ text: String) -> String {
        standIns.reduce(text) { $0.replacingOccurrences(of: $1.standIn, with: $1.sign) }
    }

    /// The "Label:" a point starts with, with its colon; nil when it starts with none.
    public static func label(_ point: String) -> String? {
        guard let colon = point.range(of: #"[:：](?=\s+\S)"#, options: .regularExpression) else { return nil }
        let head = String(point[..<colon.lowerBound])
        guard head.count >= 2, head.count <= 44, head.split(separator: " ").count <= 7, let first = head.first, !first.isLowercase,
              !head.contains("*"), !head.contains("`"), !head.contains("["), !head.lowercased().hasPrefix("http"),
              head.range(of: #"[.!?;:]\s|[!?;]$"#, options: .regularExpression) == nil else { return nil }
        return String(point[..<colon.upperBound])
    }
}
