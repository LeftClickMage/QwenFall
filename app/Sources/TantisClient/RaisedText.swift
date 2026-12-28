import ApplicationServices
import Foundation

/// Powers and indices in Safari. It gives "x2" for x with a raised 2 (23 December); the other engines list the 2 by
/// itself. WebKit marks the raised characters in the text's attributes, which are asked for only where a power can be.
struct RaisedText {
    static let most = 60  // texts of one page
    static let misses = 12  // tabs and toolbars come before the page, and cannot say it in Safari either
    private var left = most
    private var missed = 0
    private var works = false  // it has answered once: this is WebKit

    init() {}

    /// `said`, the text or the name of `n`, with x^2 and a_1 where characters are raised or lowered.
    mutating func written(_ said: String, of n: AXNode) -> String {
        written(said) {
            var range: CFTypeRef?, text: CFTypeRef?
            guard AXUIElementCopyParameterizedAttributeValue(n.element, "AXTextMarkerRangeForUIElement" as CFString, n.element, &range) == .success, let range,
                  AXUIElementCopyParameterizedAttributeValue(n.element, "AXAttributedStringForTextMarkerRange" as CFString, range, &text) == .success
            else { return nil }
            return text as? NSAttributedString
        }
    }

    mutating func written(_ said: String, ask: () -> NSAttributedString?) -> String {
        guard works || missed < Self.misses, left > 0, said.count <= 600, Self.mayHoldPower(said) else { return said }
        guard let marked = ask() else {
            missed += 1
            return said
        }
        works = true
        left -= 1
        return Self.marked(marked, plain: said)
    }

    static func mayHoldPower(_ s: String) -> Bool {
        s.count > 1 && s.contains { $0.isNumber || "=+−√∫^".contains($0) }
    }

    /// Only when it is the same text: a button's name may be another than what stands in it.
    static func marked(_ text: NSAttributedString, plain: String) -> String {
        func bare(_ s: String) -> String { s.filter { !$0.isWhitespace && $0 != "\u{FFFC}" } }
        guard bare(text.string) == bare(plain) else { return plain }
        var out = "", raised = false
        text.enumerateAttribute(NSAttributedString.Key("AXSuperscript"), in: NSRange(location: 0, length: text.length)) { value, range, _ in
            let part = (text.string as NSString).substring(with: range)
            let level = (value as? NSNumber)?.intValue ?? 0, core = part.trimmingCharacters(in: .whitespacesAndNewlines)
            if level == 0 || core.isEmpty || ["st", "nd", "rd", "th"].contains(core) || out.isEmpty {
                out += part
            } else {
                raised = true
                out += (level > 0 ? "^" : "_") + (core.count == 1 || core.allSatisfy(\.isNumber) ? core : "(\(core))")
            }
        }
        return raised ? out : plain
    }
}
