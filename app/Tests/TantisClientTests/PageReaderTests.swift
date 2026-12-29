import Foundation
import TantisCore
import Testing
@testable import TantisClient

/// `page.read`: which addresses are read, and what is kept of a page. No test
/// loads anything from a network: pages are given as text, under a name that
/// cannot resolve (`.invalid`).
@MainActor @Suite(.serialized) struct PageReaderTests {
    /// More than `PageReader.minimumText`, so that the page counts as filled.
    static let filler = "<p>" + String(repeating: "camera words ", count: 60) + "</p>"

    func read(_ html: String, _ given: PageReader? = nil) async -> Result<PageReader.Page, PageReader.Failure> {
        let reader = given ?? PageReader()
        return await withCheckedContinuation { done in
            reader.read(html: html, base: "https://page.invalid/dir/page") { done.resume(returning: $0) }
        }
    }

    @Test func onlyPublicHttpsAddressesAreRead() {
        for good in ["https://example.com/a?b=1#c", "https://example.com:443/", "https://8.8.8.8/", "https://[2606:4700::1111]/",
                     "https://172.32.0.1/", "https://local.example.com/"] {
            #expect(PageReader.refusal(URL(string: good)!) == nil, "\(good)")
        }
        for bad in ["http://example.com/", "file:///etc/hosts", "https:///nohost", "https://user@example.com/",
                    "https://user:pw@example.com/", "https://example.com:8765/", "https://localhost/", "https://LOCALHOST./",
                    "https://a.localhost/", "https://printer.local/", "https://router/", "https://127.0.0.1/", "https://127.1/",
                    "https://2130706433/", "https://0x7f.0.0.1/", "https://0.0.0.0/", "https://10.1.2.3/", "https://172.16.0.1/",
                    "https://192.168.1.1/", "https://169.254.169.254/", "https://100.64.0.1/", "https://[::1]/",
                    "https://[fe80::1]/", "https://[fd00::1]/", "https://[::ffff:192.168.1.1]/"] {
            #expect(URL(string: bad).map(PageReader.refusal) != .some(nil), "\(bad)")
        }
    }

    @Test func aRefusedAddressIsAnsweredAtOnce() {
        var got: Result<PageReader.Page, PageReader.Failure>?
        let reader = PageReader()
        reader.read("http://example.com/") { got = $0 }
        #expect(got == .failure(.init("address refused: not https")))
        #expect(!reader.isReading)
    }

    @Test func onlyASearchResultPageIsTakenSooner() {
        #expect(PageReader.isResults(URL(string: "https://www.google.com/search?hl=en&q=kettle")!))
        for url in ["https://www.google.com/maps", "https://duckduckgo.com/?kl=us-en&q=kettle", "https://example.com/search?q=kettle", "https://www.google.com.example.com/search?q=1"] {
            #expect(!PageReader.isResults(URL(string: url)!), "\(url)")
        }
        #expect(PageReader().resultsSettle < PageReader().settle)
    }

    @Test func aRefusingSiteIsAnError() {
        #expect(PageReader.refusal(status: 403) == "status 403")
        #expect(PageReader.refusal(status: 503) == "status 503")
        #expect(PageReader.refusal(status: 200) == nil)
        #expect(PageReader.refusal(status: 304) == nil)
    }

    @Test func foldedAndLateContentIsReadAndTheRestDropped() async throws {
        let html = """
        <html><head><title>Cameras &amp; lenses</title><meta name="description" content="all of them">
        <style>p { color: red }</style></head><body onload="x()">
        \(Self.filler)
        <details><summary>More</summary><div style="display:none" class="row" data-x="1">Folded Camera 9</div></details>
        <!-- a comment -->
        <a href="../other?a=1&amp;b=2" onclick="y()">link</a> <a href="javascript:alert(1)">no</a>
        <img src="data:image/gif;base64,R0lGODlhAQABAAAAACw=" data-src="/i/lazy.jpg" alt="lazy one">
        <img srcset="/i/small.jpg 1x, /i/big.jpg 2x" alt="set">
        <img src="data:image/gif;base64,R0lGODlhAQABAAAAACw=" alt="nothing">
        <div id="host"></div><div id="late"></div>
        <svg><title>icon</title></svg><noscript>no scripts</noscript><iframe srcdoc="inner"></iframe>
        <script type="application/json" id="data">{"a":"</p>"}</script>
        <script type="application/ld+json">{"@type":"Product"}</script>
        <script>
          document.getElementById('host').attachShadow({mode: 'open'}).innerHTML = '<b>Shadow Camera</b>';
          setTimeout(() => { document.getElementById('late').textContent = 'Late ' + 'Camera'; }, 700);
          alert('hello'); window.open('https://page.invalid/popup');
        </script>
        </body></html>
        """
        let page = try await read(html).get()
        let out = page.html
        #expect(page.url == "https://page.invalid/dir/page")
        #expect(out.hasPrefix("<!DOCTYPE html><html>"))
        #expect(out.contains("<title>Cameras &amp; lenses</title>"))
        #expect(out.contains(#"<meta name="description" content="all of them">"#))
        #expect(out.contains("Folded Camera 9") && out.contains("Late Camera") && out.contains("<b>Shadow Camera</b>"))
        #expect(out.contains(#"href="https://page.invalid/other?a=1&amp;b=2""#))
        #expect(out.contains(#"<img src="https://page.invalid/i/lazy.jpg" alt="lazy one">"#))
        // The one the view chose for its own screen.
        #expect(["small", "big"].contains { out.contains(#"<img src="https://page.invalid/i/\#($0).jpg" alt="set">"#) })
        #expect(out.contains(#"<img alt="nothing">"#))
        #expect(out.contains(#"<script type="application/json" id="data">{"a":"<\/p>"}</script>"#))
        #expect(out.contains(#"{"@type":"Product"}"#))
        for gone in ["color: red", "a comment", "onclick", "onload", "class=", "data-x", "style=", "javascript:", "data:image",
                     "icon", "no scripts", "iframe", "attachShadow", "<svg"] {
            #expect(!out.contains(gone), "\(gone)")
        }
    }

    @Test func aPageThatStaysShortIsTakenAtTheLimit() async throws {
        let reader = PageReader()
        reader.limit = 2
        let t0 = Date()
        let page = try await read("<p>little</p>", reader).get()
        #expect(page.html.contains("<p>little</p>"))
        #expect(Date().timeIntervalSince(t0) >= 2)
        #expect(!reader.isReading)
    }

    @Test func aNewReadCancelsTheOldOne() async {
        let reader = PageReader()
        var first: Result<PageReader.Page, PageReader.Failure>?
        reader.read(html: Self.filler) { first = $0 }
        let second = await read(Self.filler + "<p>second</p>", reader)
        #expect(first == .failure(.init("cancelled")))
        #expect((try? second.get())?.html.contains("second") == true)
    }

    @Test func aCancelNobodyHearsStaysSilent() {
        let reader = PageReader()
        var answered = false
        reader.read(html: Self.filler) { _ in answered = true }
        reader.cancel(answering: false)
        #expect(!answered && !reader.isReading)
    }

    @Test func theSessionSaysSoAndAnswersARead() throws {
        let session = ClientSession(config: SessionConfig())
        var sent: [Envelope] = []
        session.connection.sentTap = { sent.append($0) }
        #expect(session.capabilities.contains("page.read"))
        session.handle(Envelope(type: EventType.pageRead, ts: 1,
                                data: try JSONValue.from(PageRead(queryID: "pg_1", url: "https://192.168.0.1/"))))
        let answer = try #require(sent.last { $0.type == EventType.pageResult })
        #expect(try answer.payload(PageResult.self) == PageResult(queryID: "pg_1", error: "address refused: a local address"))
    }

    @Test func htmlIsCutToBothLimits() {
        #expect(PageReader.cut("abcdef", bytes: 4, escaped: 100) == "abcd")
        #expect(PageReader.cut("aé€", bytes: 4, escaped: 100) == "aé")  // never inside a character
        #expect(PageReader.cut(#"a""b"#, bytes: 100, escaped: 4) == #"a""#)
        #expect(PageReader.cut("abc") == "abc")
    }
}
