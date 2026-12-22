import Foundation

/// An app, plain folder, web link or mail draft.
///
/// Pure: the file system is injected, so tests need no real apps. Paths
/// resolve only to existing plain folders (never a file, a package or a
/// program); names resolve to a well-known home folder ("downloads",
/// "desktop") or to `<name>.app` in the usual application folders,
/// case-insensitively. The client opens folders in Finder and apps with
/// NSWorkspace; nothing here launches anything.
public enum OpenTarget: Equatable, Sendable {
    case folder(path: String)
    case app(path: String)
    case link(url: URL, browser: URL?)

    public enum LinkError: String, Error {
        case scheme = "open_scheme_refused"
        case invalid = "open_invalid_url"
    }

    /// A refused scheme never falls through to an application lookup.
    public static func linkURL(_ name: String) throws -> URL? {
        let text = name.trimmingCharacters(in: .whitespaces)
        guard text.range(of: #"^[a-zA-Z][a-zA-Z0-9+.-]*:"#, options: .regularExpression) != nil else { return nil }
        let scheme = text.prefix { $0 != ":" }.lowercased()
        guard ["http", "https", "mailto"].contains(scheme) else { throw LinkError.scheme }
        guard text.count <= 200, !text.contains("\\"),
              let decoded = text.removingPercentEncoding,
              decoded.rangeOfCharacter(from: .controlCharacters) == nil,
              let url = URL(string: text, encodingInvalidCharacters: false),
              let parts = URLComponents(url: url, resolvingAgainstBaseURL: false),
              parts.user == nil, parts.password == nil else { throw LinkError.invalid }
        if scheme == "mailto" {
            guard parts.host == nil, parts.fragment == nil,
                  parts.percentEncodedPath.range(of: #"^[^@/:,;?&%]+@[\w.-]+$"#, options: .regularExpression) != nil,
                  (parts.queryItems ?? []).allSatisfy({ ["subject", "body"].contains($0.name.lowercased()) && $0.value != nil })
            else { throw LinkError.invalid }
        } else {
            guard let host = parts.percentEncodedHost, !host.isEmpty, !host.contains("%"),
                  parts.port.map({ (1...65535).contains($0) }) ?? true else { throw LinkError.invalid }
        }
        return url
    }

    /// Everyday names for apps whose own name is longer: the full name, and
    /// the bundle id, which finds the app wherever it is (VS Code is often
    /// left in Downloads). 17 December: "Open VS Code" and "Open Teams" found nothing.
    public static let nicknames: [String: (name: String, bundle: String)] = [
        "vs code": ("Visual Studio Code", "com.microsoft.VSCode"),
        "vscode": ("Visual Studio Code", "com.microsoft.VSCode"),
        "visual studio code": ("Visual Studio Code", "com.microsoft.VSCode"),
        "teams": ("Microsoft Teams", "com.microsoft.teams2"),
        "microsoft teams": ("Microsoft Teams", "com.microsoft.teams2"),
        "word": ("Microsoft Word", "com.microsoft.Word"),
        "excel": ("Microsoft Excel", "com.microsoft.Excel"),
        "powerpoint": ("Microsoft PowerPoint", "com.microsoft.Powerpoint"),
        "outlook": ("Microsoft Outlook", "com.microsoft.Outlook"),
        "onenote": ("Microsoft OneNote", "com.microsoft.onenote.mac"),
        "chrome": ("Google Chrome", "com.google.Chrome"),
        "orion browser": ("Orion", "com.kagi.kagimacOS"),
        "orion rc": ("Orion RC", "com.kagi.kagimacOS.RC"),
        "zen browser": ("Zen", "app.zen-browser.zen"),
        "settings": ("System Settings", "com.apple.systempreferences"),
        "system preferences": ("System Settings", "com.apple.systempreferences"),
        "zoom": ("zoom.us", "us.zoom.xos"),
    ]

    /// "youtube.com", "en.wikipedia.org/wiki/Mars": a web address without
    /// https://. Never "Name.app", which is an app (and a top-level domain).
    public static func webAddress(_ name: String) -> URL? {
        let n = name.trimmingCharacters(in: .whitespaces)
        let tlds = "com|org|net|edu|gov|io|co|ai|dev|tv|me|uk|us|ca|de|fr|jp|au|in|info|gg|ly|so|xyz"
        let pattern = #"^(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:"# + tlds + #")(?:/[^\s]*)?$"#
        guard n.count <= 200, n.range(of: pattern, options: [.regularExpression, .caseInsensitive]) != nil else { return nil }
        return try? linkURL("https://" + n)
    }

    /// Spoken folder names -> path under the home folder ("" = home itself),
    /// or an absolute path.
    public static let folders: [String: String] = [
        "home": "", "home folder": "", "desktop": "Desktop", "documents": "Documents", "downloads": "Downloads",
        "pictures": "Pictures", "music": "Music", "movies": "Movies", "public": "Public",
        "applications": "/Applications",
    ]

    public static func appDirectories(home: String) -> [String] {
        ["/Applications", "/Applications/Utilities", "/System/Applications", "/System/Applications/Utilities",
         home + "/Applications"]
    }

    /// - Parameters:
    ///   - isFolder: true when `path` is an existing plain folder (not a package).
    ///   - list: the entry names of a directory.
    public static func resolve(_ name: String, home: String, isFolder: (String) -> Bool,
                               list: (String) -> [String]) -> OpenTarget? {
        let n = name.trimmingCharacters(in: .whitespaces)
        guard !n.isEmpty, !n.contains("\0") else { return nil }
        if n.hasPrefix("/") || n == "~" || n.hasPrefix("~/") {
            let raw = n.hasPrefix("~") ? home + n.dropFirst() : n
            let path = (raw as NSString).standardizingPath
            return isFolder(path) ? .folder(path: path) : nil
        }
        let low = n.lowercased()
        if let sub = folders[low] {
            let path = sub.hasPrefix("/") ? sub : sub.isEmpty ? home : home + "/" + sub
            if isFolder(path) { return .folder(path: path) }
        }
        guard !n.contains("/") else { return nil }
        let want = low.hasSuffix(".app") ? low : low + ".app"
        for dir in appDirectories(home: home) {
            if let hit = list(dir).first(where: { $0.lowercased() == want }) { return .app(path: dir + "/" + hit) }
        }
        // "Ray Cast", "one drive": speech puts spaces where the name has none.
        let spoken = plain(want)
        for dir in appDirectories(home: home) where spoken.count > 3 {
            if let hit = list(dir).first(where: { $0.hasSuffix(".app") && plain($0) == spoken }) { return .app(path: dir + "/" + hit) }
        }
        return nil
    }

    /// Letters and digits only, without ".app": "Ray Cast" and "Raycast" are the same.
    public static func plain(_ name: String) -> String {
        var n = name.lowercased()
        if n.hasSuffix(".app") { n.removeLast(4) }
        return String(String.UnicodeScalarView(n.unicodeScalars.filter(CharacterSet.alphanumerics.contains)))
    }

    /// The one open app that `heard` most likely names: the same without
    /// spaces ("one drive"), with an s ("message"), or a letter or two off
    /// ("recast" for Raycast). Only to quit, which shows the name and asks.
    public static func closest(_ heard: String, in names: [String]) -> String? {
        let h = plain(heard)
        guard h.count > 3 else { return nil }
        if let same = names.first(where: { plain($0) == h || plain($0) == h + "s" || plain($0) + "s" == h }) { return same }
        let near = names.filter { name in
            let n = plain(name)
            guard n.count > 4, n.first == h.first, n.last == h.last else { return false }
            return edits(n, h) <= (n.count >= 7 ? 2 : 1)
        }
        return Set(near).count == 1 ? near.first : nil
    }

    static func edits(_ a: String, _ b: String) -> Int {
        let a = Array(a), b = Array(b)
        var row = Array(0...b.count)
        for i in 0..<a.count {
            var last = row[0]
            row[0] = i + 1
            for j in 0..<b.count {
                let next = min(row[j + 1] + 1, row[j] + 1, last + (a[i] == b[j] ? 0 : 1))
                last = row[j + 1]
                row[j + 1] = next
            }
        }
        return row[b.count]
    }
}
