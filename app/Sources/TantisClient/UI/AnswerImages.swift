import AppKit
import ImageIO
import SwiftUI
import TantisCore

// Pictures in a written answer (28 December 2026). The rule: nothing is asked for unless the
// caller says code put the addresses there (`allowed`). An address a model wrote would send
// words out with the request, so then only its alt text is shown.

@MainActor
final class AnswerImages: ObservableObject {
    static let shared = AnswerImages()

    enum State { case loading, ready(CGImage), failed }
    @Published private(set) var states: [String: State] = [:]

    nonisolated static let maxBytes = 8_000_000
    nonisolated static let maxPixels = 40_000_000

    /// Why a picture is not loaded; nil when it may be.
    nonisolated static func refusal(_ address: String, allowed: Bool,
                                    folders: [URL] = AnswerImages.folders) -> String? {
        guard allowed else { return "not from a source that may load pictures" }
        if address.lowercased().hasPrefix("data:") {
            guard address.lowercased().hasPrefix("data:image/") else { return "not a picture" }
            return address.utf8.count > maxBytes * 4 / 3 + 100 ? "too big" : nil
        }
        if address.hasPrefix("/") || address.lowercased().hasPrefix("file:") {
            guard let url = address.hasPrefix("/") ? URL(fileURLWithPath: address) : URL(string: address), url.isFileURL,
                  (url.host() ?? "").isEmpty else { return "not a file" }
            // Where a link leads, not what it is called.
            let real = url.standardizedFileURL.resolvingSymlinksInPath().path
            return folders.contains { real.hasPrefix($0.standardizedFileURL.resolvingSymlinksInPath().path + "/") } ? nil : "a file outside Tantis"
        }
        guard let url = URL(string: address) else { return "not an address" }
        return PageReader.refusal(url)
    }

    nonisolated static var folders: [URL] {
        [FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].appendingPathComponent("Tantis"),
         FileManager.default.temporaryDirectory]
    }

    /// A public name can stand for an address of this Mac or its network.
    nonisolated static func leadsHome(_ host: String) -> Bool {
        var list: UnsafeMutablePointer<addrinfo>?
        var hints = addrinfo()
        hints.ai_socktype = SOCK_STREAM
        guard getaddrinfo(host, nil, &hints, &list) == 0 else { return false }  // then the request fails by itself
        defer { freeaddrinfo(list) }
        var at = list
        while let a = at {
            var name = [CChar](repeating: 0, count: Int(NI_MAXHOST))
            if getnameinfo(a.pointee.ai_addr, a.pointee.ai_addrlen, &name, socklen_t(name.count), nil, 0, NI_NUMERICHOST) == 0 {
                let ip = String(decoding: name.prefix { $0 != 0 }.map { UInt8(bitPattern: $0) }, as: UTF8.self)
                let spelled = ip.contains(":") ? "[\(ip.split(separator: "%").first ?? "")]" : ip
                if let url = URL(string: "https://\(spelled)/"), PageReader.refusal(url) != nil { return true }
            }
            at = a.pointee.ai_next
        }
        return false
    }

    func load(_ address: String, allowed: Bool) {
        guard states[address] == nil, allowed else { return }
        if states.count >= 40 { states = [:] }
        guard Self.refusal(address, allowed: allowed) == nil else { states[address] = .failed; return }
        states[address] = .loading
        Task.detached {
            let data = await Self.data(address)
            let image = data.flatMap { Self.decode($0) }
            await MainActor.run { self.states[address] = image.map { .ready($0) } ?? .failed }
        }
    }

    /// For the tests' and the shot command's pictures.
    func put(_ address: String, _ state: State) { states[address] = state }

    nonisolated static func data(_ address: String) async -> Data? {
        if address.lowercased().hasPrefix("data:") {
            guard let comma = address.firstIndex(of: ",") else { return nil }
            let body = String(address[address.index(after: comma)...])
            return address[..<comma].hasSuffix(";base64") ? Data(base64Encoded: body, options: .ignoreUnknownCharacters) : body.removingPercentEncoding.map { Data($0.utf8) }
        }
        if address.hasPrefix("/") || address.lowercased().hasPrefix("file:") {
            guard let url = address.hasPrefix("/") ? URL(fileURLWithPath: address) : URL(string: address),
                  let v = try? url.resourceValues(forKeys: [.fileSizeKey, .isRegularFileKey]),
                  v.isRegularFile == true, (v.fileSize ?? maxBytes + 1) <= maxBytes else { return nil }
            return try? Data(contentsOf: url)
        }
        guard let url = URL(string: address), let host = url.host(), !leadsHome(host) else { return nil }
        let config = URLSessionConfiguration.ephemeral  // no cookies, no cache, nothing kept
        config.httpShouldSetCookies = false
        config.httpCookieAcceptPolicy = .never
        config.httpCookieStorage = nil
        config.urlCache = nil
        config.urlCredentialStorage = nil
        config.timeoutIntervalForRequest = 10
        config.timeoutIntervalForResource = 20
        let session = URLSession(configuration: config, delegate: Redirects(), delegateQueue: nil)
        defer { session.finishTasksAndInvalidate() }
        do {
            let (bytes, response) = try await session.bytes(from: url)
            guard (response as? HTTPURLResponse)?.statusCode == 200, response.expectedContentLength <= Int64(maxBytes) else {
                bytes.task.cancel()
                return nil
            }
            var out = Data()
            out.reserveCapacity(max(0, Int(response.expectedContentLength)))
            for try await byte in bytes {
                out.append(byte)
                if out.count > maxBytes { bytes.task.cancel(); return nil }
            }
            return out
        } catch {
            return nil
        }
    }

    /// Small enough for the box, however big it came.
    nonisolated static func decode(_ data: Data) -> CGImage? {
        guard let src = CGImageSourceCreateWithData(data as CFData, nil),
              let p = CGImageSourceCopyPropertiesAtIndex(src, 0, nil) as? [CFString: Any],
              let w = p[kCGImagePropertyPixelWidth] as? Int, let h = p[kCGImagePropertyPixelHeight] as? Int,
              w > 0, h > 0, w <= maxPixels / h else { return nil }
        return CGImageSourceCreateThumbnailAtIndex(src, 0, [kCGImageSourceCreateThumbnailFromImageAlways: true,
                                                            kCGImageSourceCreateThumbnailWithTransform: true,
                                                            kCGImageSourceThumbnailMaxPixelSize: 1040] as CFDictionary)
    }

    /// A redirect is held to the same rules as the address itself.
    private final class Redirects: NSObject, URLSessionTaskDelegate {
        func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                        newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) {
            guard let url = request.url, PageReader.refusal(url) == nil, let host = url.host(), !AnswerImages.leadsHome(host) else { return completionHandler(nil) }
            completionHandler(request)
        }
    }
}

/// Up to three pictures side by side, all as high.
struct PictureRow: Layout {
    /// Each picture's size in points at its own scale: it is never made bigger.
    let natural: [CGSize]
    static let gap: CGFloat = 8, height: CGFloat = 180
    /// One alone is what was asked for.
    static let alone: CGFloat = 260

    static func sizes(_ natural: [CGSize], width: CGFloat) -> [CGSize] {
        let aspects = natural.map { $0.width / max(1, $0.height) }
        let room = width - gap * CGFloat(natural.count - 1)
        var h = min(natural.count == 1 ? alone : height, room / max(0.01, aspects.reduce(0, +)))
        if natural.count == 1 { h = min(h, natural[0].height) }
        return zip(natural, aspects).map { n, a in
            let each = min(h, n.height)  // a small one stays small
            return CGSize(width: (each * a).rounded(), height: each.rounded())
        }
    }

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let s = Self.sizes(natural, width: min(proposal.width ?? AnswerView.width, AnswerView.width))
        return CGSize(width: s.reduce(0) { $0 + $1.width } + Self.gap * CGFloat(s.count - 1), height: s.map(\.height).max() ?? 0)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        var x = bounds.minX
        for (view, s) in zip(subviews, Self.sizes(natural, width: bounds.width)) {
            view.place(at: CGPoint(x: x, y: bounds.minY), proposal: ProposedViewSize(s))
            x += s.width + Self.gap
        }
    }
}

/// The photos of the last answer, for the card in the menu: 29 December, a photo asked for by typing was only its name there.
public struct AnswerPhotos: View {
    let row: [(alt: String, address: String)]
    let pages: [String: URL]

    init?(_ bubble: BuddyModel.Bubble?) {
        guard let bubble, bubble.written, bubble.pictures else { return nil }
        let blocks = AnswerBlock.parse(bubble.text)
        row = blocks.compactMap { if case .image(let alt, let address) = $0 { (alt, address) } else { nil } }.prefix(3).map { $0 }
        guard !row.isEmpty else { return nil }
        pages = AnswerView.pages(blocks, bubble.sources)
    }

    public var body: some View { AnswerPictures(row: row, allowed: true, pages: pages) }
}

extension BuddyModel {
    public var photos: AnswerPhotos? { AnswerPhotos(bubble) }
}

struct AnswerPictures: View {
    let row: [(alt: String, address: String)]
    let allowed: Bool
    var pages: [String: URL] = [:]
    @ObservedObject private var images = AnswerImages.shared

    var body: some View {
        // What cannot be shown is a line of words; the rest share a row.
        let shown = row.filter { p in if !allowed { false } else if case .failed = images.states[p.address] { false } else { true } }
        let missing = row.filter { p in !shown.contains { $0.address == p.address } }
        VStack(alignment: .leading, spacing: 8) {
            if !shown.isEmpty {
                PictureRow(natural: shown.map { natural($0.address) }) {
                    ForEach(Array(shown.enumerated()), id: \.offset) { _, p in picture(p) }
                }
            }
            ForEach(Array(missing.enumerated()), id: \.offset) { _, p in
                Text(Self.words(p.alt, failed: allowed))
                    .font(.system(size: 12))
                    .foregroundStyle(Theme.Palette.ink.opacity(0.68))
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    static func words(_ alt: String, failed: Bool) -> String {
        let alt = alt.trimmingCharacters(in: .whitespaces)
        return (failed ? "Picture not loaded" : "Picture") + (alt.isEmpty ? "" : ": " + alt)
    }

    private func natural(_ address: String) -> CGSize {
        if case .ready(let i) = images.states[address] { return CGSize(width: i.width, height: i.height) }
        return CGSize(width: 240, height: 150)
    }

    @ViewBuilder private func picture(_ p: (alt: String, address: String)) -> some View {
        if let page = pages[p.address] {
            drawn(p).contentShape(Rectangle())
                .onTapGesture { NSWorkspace.shared.open(page) }  // before the box's own, which copies
                .accessibilityAddTraits(.isLink)
                .accessibilityAction { NSWorkspace.shared.open(page) }
        } else {
            drawn(p)
        }
    }

    @ViewBuilder private func drawn(_ p: (alt: String, address: String)) -> some View {
        let shape = RoundedRectangle(cornerRadius: 10, style: .continuous)
        Group {
            if case .ready(let image) = images.states[p.address] {
                Image(decorative: image, scale: 1).resizable().interpolation(.high)
                    .clipShape(shape)
                    .transition(.opacity)
            } else {
                shape.fill(Theme.Palette.ink.opacity(0.07))
            }
        }
        .onAppear { images.load(p.address, allowed: allowed) }
        .accessibilityElement()
        .accessibilityLabel(p.alt.isEmpty ? "Picture" : p.alt)
        .accessibilityAddTraits(.isImage)
    }
}
