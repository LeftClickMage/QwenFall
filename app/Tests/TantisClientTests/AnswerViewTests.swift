import AppKit
import SwiftUI
import Testing
import TantisCore
@testable import TantisClient

@Suite @MainActor struct AnswerViewTests {
    private func size(_ text: String, sources: [SayEvent.Source] = [], shown: Int? = nil) -> CGSize {
        NSHostingView(rootView: ChatBox(content: ChatBoxContent(reply: text, written: true, sources: sources, shown: shown))).fittingSize
    }

    @Test func sourcesAreANoteUnderTheAnswer() {
        #expect(AnswerView.note([]) == nil)
        #expect(AnswerView.note([.init(name: "www.scoutlife.org")]) == "Source: scoutlife.org")
        #expect(AnswerView.note([.init(name: "a.com"), .init(name: "A.com"), .init(name: "", url: "https://b.org/x")]) == "Sources: a.com, b.org")
    }

    @Test func theNoteComesAfterTheLastWord() {
        let with = [SayEvent.Source(name: "nasa.gov")], text = "The next one is on 2 August 2027."
        #expect(size(text, sources: with).height > size(text).height + 20)
        #expect(size(AnswerSamples.fire, sources: with, shown: 20).height == size(AnswerSamples.fire, shown: 20).height)
    }

    @Test func theBoxKeepsItsBounds() {
        let long = size(AnswerSamples.bullets(15) + "\n" + AnswerSamples.fire, sources: [.init(name: "a.org")])
        #expect(long.width <= 380.5 && long.height <= 440.5 && long.height > 400)
        for s in AnswerSamples.all() {
            let fits = size(s.text, sources: s.sources)
            #expect(fits.width <= 380.5 && fits.height <= 440.5, "\(s.name): \(fits)")
        }
    }

    @Test func partsAndWordsByWords() {
        let blocks = AnswerBlock.parse(AnswerSamples.camera)
        let parts = AnswerBody.parts(blocks)
        #expect(parts.count == 7)
        if case .lead = parts[0].piece {} else { Issue.record("no lead") }
        #expect(AnswerBody.parts(blocks, count: 3).count == 1)
        let row = AnswerBody.parts(AnswerBlock.parse("![a](x)\n![b](y)\n![c](z)\n![d](w)"))
        #expect(row.count == 2)  // three to a row
    }

    @Test func aModelsPictureAddressIsNeverAskedFor() {
        #expect(!ChatBoxContent().pictures)
        #expect(AnswerImages.refusal("https://example.org/a.png", allowed: false) != nil)
        let images = AnswerImages()
        images.load("https://example.org/a.png?d=words", allowed: false)
        #expect(images.states.isEmpty)
        // An answer from a lookup is still written by a model: sources alone allow nothing.
        var c = ChatBoxContent(reply: "![x](https://example.org/a.png)", written: true, sources: [.init(name: "a.org")])
        #expect(!c.pictures)
        c.pictures = true
        #expect(c != ChatBoxContent(reply: c.reply, written: true, sources: c.sources))
    }

    @Test func whichPicturesMayBeLoaded() throws {
        let temp = FileManager.default.temporaryDirectory
        for ok in ["https://example.org/a.png", "data:image/png;base64,AAAA", temp.appendingPathComponent("a.png").path,
                   temp.appendingPathComponent("a.png").absoluteString] {
            #expect(AnswerImages.refusal(ok, allowed: true) == nil, "\(ok)")
        }
        for no in ["http://example.org/a.png", "https://127.0.0.1/a.png", "https://localhost/a.png", "https://192.168.1.1/a.png", "https://[::1]/a.png",
                   "https://user:x@example.org/a.png", "data:text/html,hi", "/etc/hosts", "file:///Users/Shared/a.png", temp.path + "/../../etc/hosts",
                   "a.png", "ftp://example.org/a.png"] {
            #expect(AnswerImages.refusal(no, allowed: true) != nil, "\(no)")
        }
        // A link out of the folder counts by where it leads.
        let link = temp.appendingPathComponent("tantis-test-link-\(UUID()).png")
        try FileManager.default.createSymbolicLink(at: link, withDestinationURL: URL(fileURLWithPath: "/etc/hosts"))
        defer { try? FileManager.default.removeItem(at: link) }
        #expect(AnswerImages.refusal(link.path, allowed: true) != nil)
        #expect(AnswerImages.leadsHome("localhost"))
    }

    @Test func picturesLoadOrFail() async throws {
        let path = AnswerSamples.picture("test", 40, 20, hue: 0.5), missing = FileManager.default.temporaryDirectory.appendingPathComponent("tantis-none.png").path
        let images = AnswerImages()
        images.load(path, allowed: true)
        images.load(missing, allowed: true)
        images.load("http://example.org/a.png", allowed: true)
        func loading() -> Bool { images.states.values.contains { if case .loading = $0 { true } else { false } } }
        for _ in 0..<200 where loading() { try await Task.sleep(for: .milliseconds(10)) }
        if case .ready(let i) = images.states[path] { #expect(i.width == 40 && i.height == 20) } else { Issue.record("not loaded") }
        if case .failed = images.states[missing] {} else { Issue.record("a missing file") }
        if case .failed = images.states["http://example.org/a.png"] {} else { Issue.record("http") }
        #expect(AnswerImages.decode(Data("no picture".utf8)) == nil)
    }

    @Test func aClickOnAPhotoOpensItsPage() {
        let text = "Seal\n![One](https://example.com/1.jpg)\n![Two](https://example.com/2.jpg)"
        let blocks = AnswerBlock.parse(text)
        let pages = AnswerView.pages(blocks, [.init(name: "a.org", url: "https://a.org/x"), .init(name: "b.org", url: "file:///etc/hosts")])
        #expect(pages == ["https://example.com/1.jpg": URL(string: "https://a.org/x")!])  // only a public https page
        #expect(AnswerView.pages(blocks, [.init(name: "a.org", url: "https://a.org/x")]).isEmpty)  // not one for each
        #expect(AnswerBlock.withoutPictures(text) == "Seal")
        #expect(ChatBoxContent(reply: text, written: true, sources: [.init(name: "a.org", url: "https://a.org/x")], pictures: true).copyText == "Seal\nhttps://a.org/x")
    }

    @Test func picturesFitAndAreNeverStretched() {
        let room = AnswerView.width
        for natural in [[CGSize(width: 1600, height: 500)], [CGSize(width: 500, height: 900)], [CGSize(width: 48, height: 48)],
                        [CGSize(width: 1600, height: 500), CGSize(width: 500, height: 900), CGSize(width: 800, height: 800)]] {
            let got = PictureRow.sizes(natural, width: room)
            #expect(got.reduce(0) { $0 + $1.width } + PictureRow.gap * CGFloat(got.count - 1) <= room + 2)
            for (g, n) in zip(got, natural) {
                #expect(g.height <= (natural.count == 1 ? PictureRow.alone : PictureRow.height) && g.height <= n.height && g.width <= n.width)
                #expect(abs(g.width / g.height - n.width / n.height) < 0.05 * n.width / n.height)
            }
        }
    }

    /// What is drawn, with S, B, I and C for struck out, bold, italic and code.
    private func drawn(_ text: String) -> String {
        let a = AnswerCard.attributed(text)
        return a.runs.map { run in
            let i = run.inlinePresentationIntent ?? [], words = String(a[run.range].characters)
            let marks = [(InlinePresentationIntent.strikethrough, "S"), (.stronglyEmphasized, "B"), (.emphasized, "I"), (.code, "C")].filter { i.contains($0.0) }.map(\.1).joined()
            return marks.isEmpty ? words : "\(marks)[\(words)]"
        }.joined()
    }

    @Test(arguments: [
        "Other approved options are pricier: Sony FX3 (~$4,000) and Canon EOS C80 (~$3,300).",  // 28 December: a line through it
        "~5 and ~6 km, ~a~", "5~10 and 20~30 people", "1 ~ 2 ~ 3", "H~2~O", "~", "~~~", "~~5 and ~~6",
        "Save it in ~/Documents (~5 MB) or ~/Desktop~", "See https://example.com/~jo/a (~3 pages).",
        "5*3*2 = 30", "2*3 and 4*5", "2*x + 3*y", "x*2 + y*3", "a*b + c*d", "2**3 and 4**2", "5 * 3 * 2 = 30", "$99* and $149*",
        "__init__ and __main__.py", "file_names_like_this and that_one", "a < b and c > d", "List<String>, <Enter>", "see [1] and [2]",
    ])
    func aSignIsDrawnAsItIs(_ text: String) {
        #expect(drawn(text) == text)
    }

    @Test(arguments: [
        ("~~$999~~ $799", "S[$999] $799"), ("~~$999~~ (~$799) or ~$800", "S[$999] (~$799) or ~$800"), ("~~about ~5 km~~ ~6 km", "S[about ~5 km] ~6 km"),
        ("**Sony (~$4,000)** and *Canon (~$3)*", "B[Sony (~$4,000)] and I[Canon (~$3)]"), ("~**$4,000** or **~$3,000**", "~B[$4,000] or B[~$3,000]"),
        ("`~/a` and `~/b`, ~5", "C[~/a] and C[~/b], ~5"), ("~5 `x~y` ~6", "~5 C[x~y] ~6"), ("`5*3*2` and `\\~5` and `__init__`", "C[5*3*2] and C[\\~5] and C[__init__]"),
        ("\\~5 and \\~6", "~5 and ~6"), ("**5*3 = 15** and 2*3*4", "B[5*3 = 15] and 2*3*4"),
        ("**N**ational **A**eronautics", "B[N]ational B[A]eronautics"), ("**bold** *italic* _too_ `code` __Bold too__", "B[bold] I[italic] I[too] C[code] B[Bold too]"),
    ])
    func markdownStaysMarkdown(_ text: String, _ want: String) {
        #expect(drawn(text) == want)
    }

    @Test func aSignIsAlsoKeptInThePartsOfAnAnswer() {
        // The label is measured by itself: with one of the two signs it was one letter longer than in the whole.
        let point = "Used (~$3,000): the C80 too (~$3,300)"
        #expect(String(AnswerCard.attributed(point).characters).hasPrefix(String(AnswerCard.attributed(AnswerRepair.label(point) ?? "none").characters)))
        #expect(AnswerCard.words(AnswerCard.attributed("(~$4,000) and (~$3,300)")).map { String($0.characters) } == ["(~$4,000)", "and", "(~$3,300)"])
        // And no address opens because a sign was put back.
        for text in ["[~5 pages](https://evil.example/~x)", "https://evil.example/~x (~5)"] { #expect(AnswerCard.attributed(text).runs.allSatisfy { $0.link == nil }) }
    }

    @Test func aLongAddressCanBreak() {
        let word = AnswerBody.breakable(AttributedString("https://www.example.org/a/long/way?b=c&d=e"))
        #expect(String(word.characters).contains("\u{200B}"))
        #expect(String(word.characters).replacingOccurrences(of: "\u{200B}", with: "") == "https://www.example.org/a/long/way?b=c&d=e")
        #expect(AnswerBody.breakable(AttributedString("short")) == AttributedString("short"))
    }
}
