import AppKit
import Foundation
import WebKit

/// Reads a public web page that is an empty shell until its scripts have run,
/// for `page.read` (27 Dec 2026: the camera tables of a studio page sit in
/// folded sections, which the accessibility walk does not see, but the DOM
/// holds them). The page runs in a web view that is in no window, keeps no
/// cookies, makes no sound, opens nothing and is released afterwards. One page
/// at a time: a new read cancels the old one.
@MainActor
public final class PageReader: NSObject {
    public struct Page: Equatable, Sendable {
        /// The address after redirects.
        public var url: String
        /// A trimmed copy of the DOM (`trimming`).
        public var html: String
    }

    public struct Failure: Error, Equatable, CustomStringConvertible, Sendable {
        public var description: String
        public init(_ description: String) { self.description = description }
    }

    public typealias Answer = (Result<Page, Failure>) -> Void

    /// How long the text has to stand still after the load.
    var settle: TimeInterval = 1.5
    /// After this long the page is taken as it is.
    var limit: TimeInterval = 15
    /// Less text than this is still the empty shell.
    var minimumText = 500
    /// How often the length of the text is looked at.
    var tick: TimeInterval = 0.25
    /// Google's page of results is whole when it has loaded: in eight reads the text stood from the load on (28 December).
    /// So long without any change is enough there; once it has changed, `settle`.
    var resultsSettle: TimeInterval = 0.75

    /// The largest HTML, in bytes of UTF-8.
    nonisolated static let maxBytes = 5_000_000
    /// The largest once it is a JSON string: the brain refuses a message over
    /// 8 MiB, and every quote and line end takes two bytes there.
    nonisolated static let maxEscapedBytes = 7_500_000

    private var view: WKWebView?
    private var answer: Answer?
    private var timer: Timer?
    private var sleepWatch: NSObjectProtocol?
    private var started = Date()
    private var committed = false
    private var loaded = false
    private var length = -1
    private var stillSince = Date()
    private var grew = false
    private var looking = false
    private var extracting = false
    /// Tells a late callback of an earlier read from the current one.
    private var round = 0

    public override init() { super.init() }

    var isReading: Bool { answer != nil }

    /// Load `address` and answer once with its HTML or why not.
    public func read(_ address: String, then: @escaping Answer) {
        cancel()
        guard let url = URL(string: address), Self.refusal(url) == nil else {
            then(.failure(Failure("address refused: \(URL(string: address).flatMap(Self.refusal) ?? "not an address")")))
            return
        }
        prepare(then)
        view?.load(URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: limit))
    }

    /// Tests: the same waiting and trimming for a page given as text, as if it came from `base`.
    func read(html: String, base: String = "https://page.invalid/", then: @escaping Answer) {
        cancel()
        prepare(then)
        view?.loadHTMLString(html, baseURL: URL(string: base))
    }

    /// Drop the page that is loading. `answering: false`: nobody listens any more.
    public func cancel(answering: Bool = true) {
        guard answer != nil else { return }
        if !answering { answer = nil }
        finish(.failure(Failure("cancelled")))
    }

    private func prepare(_ then: @escaping Answer) {
        round += 1
        answer = then
        started = Date()
        committed = false
        loaded = false
        length = -1
        grew = false
        looking = false
        extracting = false

        let conf = WKWebViewConfiguration()
        conf.websiteDataStore = .nonPersistent()
        conf.mediaTypesRequiringUserActionForPlayback = .all
        conf.allowsAirPlayForMediaPlayback = false
        conf.preferences.javaScriptCanOpenWindowsAutomatically = false
        conf.preferences.isElementFullscreenEnabled = false
        // A view in no window would otherwise be suspended.
        conf.preferences.inactiveSchedulingPolicy = .none
        conf.userContentController.addUserScript(
            WKUserScript(source: Self.quieting, injectionTime: .atDocumentStart, forMainFrameOnly: false))
        let v = WKWebView(frame: NSRect(x: 0, y: 0, width: 1300, height: 3000), configuration: conf)
        v.navigationDelegate = self
        v.uiDelegate = self
        view = v

        let t = Timer(timeInterval: tick, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.look() }
        }
        RunLoop.main.add(t, forMode: .common)
        timer = t
        sleepWatch = NSWorkspace.shared.notificationCenter.addObserver(
            forName: NSWorkspace.willSleepNotification, object: nil, queue: .main
        ) { [weak self] _ in
            MainActor.assumeIsolated { self?.finish(.failure(Failure("the Mac went to sleep"))) }
        }
    }

    private func finish(_ result: Result<Page, Failure>) {
        round += 1
        timer?.invalidate()
        timer = nil
        if let w = sleepWatch { NSWorkspace.shared.notificationCenter.removeObserver(w) }
        sleepWatch = nil
        view?.navigationDelegate = nil
        view?.uiDelegate = nil
        view?.stopLoading()
        view = nil
        let then = answer
        answer = nil
        then?(result)
    }

    private func look() {
        guard let view, answer != nil else { return }
        let age = Date().timeIntervalSince(started)
        // A page whose script never returns answers nothing at all.
        if age > limit + 5 { return finish(.failure(Failure("timed out"))) }
        if extracting { return }
        if age >= limit {
            guard committed else { return finish(.failure(Failure("timed out"))) }
            return extract()
        }
        guard loaded || committed && view.url.map(Self.isPictures) == true, !looking else { return }
        looking = true
        let mine = round
        if view.url.map(Self.isPictures) == true {  // enough to choose from: the page goes on adding more
            view.evaluateJavaScript("document.querySelectorAll('figure img').length", in: nil, in: .defaultClient) { [weak self] r in
                guard let self, mine == self.round else { return }
                self.looking = false
                if ((try? r.get()) as? Int ?? 0) >= Self.enoughPictures, !self.extracting { self.extract() }
            }
            if age < Self.picturesWait { return }
        }
        view.evaluateJavaScript("document.body ? document.body.textContent.length : 0", in: nil, in: .defaultClient) { [weak self] r in
            guard let self, mine == self.round else { return }
            self.looking = false
            let now = (try? r.get()) as? Int ?? 0
            if now != self.length {
                if self.length >= 0 { self.grew = true }
                self.length = now
                self.stillSince = Date()
            } else if now > self.minimumText, Date().timeIntervalSince(self.stillSince) >= self.wait(for: view.url), self.loaded, !self.extracting {
                self.extract()
            }
        }
    }

    private func wait(for url: URL?) -> TimeInterval {
        !grew && url.map(Self.isResults) == true ? resultsSettle : settle
    }

    private func extract() {
        guard let view else { return }
        extracting = true
        let mine = round
        view.evaluateJavaScript(Self.trimming, in: nil, in: .defaultClient) { [weak self] r in
            guard let self, mine == self.round, let view = self.view else { return }
            switch r {
            case .success(let value):
                guard let html = value as? String else { return self.finish(.failure(Failure("the page could not be read"))) }
                let url = view.url?.absoluteString ?? ""
                self.finish(.success(Page(url: url, html: Self.cut(html))))
            case .failure(let e):
                self.finish(.failure(Failure("the page could not be read: \(e.localizedDescription)")))
            }
        }
    }

    // MARK: - Rules

    /// Google's page of results, as the brain's lookup asks for it. DuckDuckGo builds its own in the page and went on
    /// adding to it after the load.
    nonisolated static func isResults(_ url: URL) -> Bool {
        url.host()?.lowercased() == "www.google.com" && url.path == "/search"
    }

    /// DuckDuckGo's page of pictures, for a photo in the bubble (brain/pictures.py). With this many on it, it is read at
    /// once; with fewer after `picturesWait` seconds, like any other page.
    nonisolated static let enoughPictures = 12
    nonisolated static let picturesWait: TimeInterval = 4
    nonisolated static func isPictures(_ url: URL) -> Bool {
        url.host()?.lowercased() == "duckduckgo.com" && url.query()?.contains("ia=images") == true
    }

    /// Why this address is not read; nil = it may be. Only https to a public
    /// host name or address, without a user name, on port 443.
    nonisolated static func refusal(_ url: URL) -> String? {
        guard url.scheme?.lowercased() == "https" else { return "not https" }
        guard url.user == nil, url.password == nil else { return "a user name in the address" }
        guard url.port == nil || url.port == 443 else { return "port \(url.port ?? 0)" }
        var host = (url.host(percentEncoded: false) ?? "").lowercased()
        while host.hasSuffix(".") { host.removeLast() }
        guard !host.isEmpty else { return "no host" }

        var v4 = in_addr()
        // inet_aton also reads the short and hexadecimal spellings, as browsers do.
        if inet_aton(host, &v4) != 0 {
            return isLocal(v4: withUnsafeBytes(of: v4.s_addr) { Array($0) }) ? "a local address" : nil
        }
        var v6 = in6_addr()
        if host.contains(":") {
            let bare = String(host.split(separator: "%").first ?? "")
            guard inet_pton(AF_INET6, bare, &v6) == 1 else { return "not an address" }
            return isLocal(v6: withUnsafeBytes(of: &v6) { Array($0) }) ? "a local address" : nil
        }
        // A name of one word is a machine of the local network.
        if !host.contains(".") || host.hasSuffix(".local") || host.hasSuffix(".localhost") { return "a local name" }
        return nil
    }

    private nonisolated static func isLocal(v4 b: [UInt8]) -> Bool {
        switch (b[0], b[1]) {
        case (0, _), (10, _), (127, _), (169, 254), (192, 168): return true
        case (172, 16...31), (100, 64...127): return true  // private, carrier NAT
        default: return b[0] >= 224  // multicast, reserved, broadcast
        }
    }

    private nonisolated static func isLocal(v6 b: [UInt8]) -> Bool {
        if b[0] == 0xff || b[0] & 0xfe == 0xfc || (b[0] == 0xfe && b[1] & 0x80 != 0) { return true }  // multicast, unique and link local
        let head = Array(b[0..<12])
        // ::, ::1 and the IPv4 addresses written as IPv6.
        if head == [UInt8](repeating: 0, count: 12) || head == [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0xff, 0xff]
            || head == [0, 0x64, 0xff, 0x9b, 0, 0, 0, 0, 0, 0, 0, 0] {
            return isLocal(v4: Array(b[12..<16]))
        }
        return false
    }

    /// A site that refuses is left alone.
    nonisolated static func refusal(status: Int) -> String? {
        status >= 400 ? "status \(status)" : nil
    }

    /// `html` within both size limits, cut at the end.
    nonisolated static func cut(_ html: String, bytes: Int = maxBytes, escaped: Int = maxEscapedBytes) -> String {
        var used = 0, wire = 0
        var end = html.unicodeScalars.startIndex
        for s in html.unicodeScalars {
            let n = s.utf8.count
            used += n
            wire += s == "\"" || s == "\\" || s == "\n" || s == "\t" || s == "\r" ? 2 : s.value < 0x20 ? 6 : n
            if used > bytes || wire > escaped { break }
            html.unicodeScalars.formIndex(after: &end)
        }
        return String(html.unicodeScalars[..<end])
    }

    // MARK: - Scripts

    /// Runs before the page's own scripts: no speech, no questions to the user.
    private static let quieting = """
    (() => {
      const no = (o, k, v) => { try { Object.defineProperty(o, k, { value: v, configurable: false }); } catch (e) {} };
      if (window.speechSynthesis) no(window.speechSynthesis, 'speak', () => {});
      if (navigator.geolocation) {
        no(navigator.geolocation, 'getCurrentPosition', (ok, fail) => { if (fail) fail({ code: 1, message: 'denied' }); });
        no(navigator.geolocation, 'watchPosition', (ok, fail) => { if (fail) fail({ code: 1, message: 'denied' }); return 0; });
      }
      if (window.Notification) no(window.Notification, 'requestPermission', () => Promise.resolve('denied'));
      no(window, 'print', () => {});
    })();
    """

    /// The DOM as small HTML: the words, the links, the pictures' addresses and
    /// the data that the page carries as JSON; also what is folded away, and
    /// what sits in open shadow roots. It reads the page and changes nothing.
    static let trimming = """
    (() => {
      const limit = \(maxBytes);
      const drop = new Set(['script','style','svg','noscript','iframe','frame','video','audio','template','link','object','embed','canvas','source','track']);
      const bare = new Set(['img','br','hr','meta','input','wbr','area','base','col','param']);
      const keep = ['href','src','alt','title','id','name','content','property','type'];
      const out = [];
      let size = 0;
      const put = s => { out.push(s); size += s.length; };
      const clean = s => s.replace(/[\\u0000-\\u0008\\u000b-\\u001f]/g, ' ');
      const text = s => clean(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
      const attr = s => text(s).replace(/"/g, '&quot;');
      const absolute = v => {
        if (!v) return '';
        try {
          const u = new URL(v.trim(), document.baseURI);
          return u.protocol === 'data:' || u.protocol === 'javascript:' || u.protocol === 'blob:' ? '' : u.href;
        } catch (e) { return ''; }
      };
      const firstOf = set => (set || '').trim().split(/\\s+/)[0].replace(/,$/, '');
      const picture = img => {
        const near = img.parentElement && img.parentElement.localName === 'picture'
          ? img.parentElement.querySelector('source') : null;
        const tries = [img.currentSrc, img.getAttribute('src'), img.getAttribute('data-src'),
          img.getAttribute('data-lazy-src'), img.getAttribute('data-original'),
          firstOf(img.getAttribute('srcset')), firstOf(img.getAttribute('data-srcset')),
          near && firstOf(near.getAttribute('srcset') || near.getAttribute('data-srcset'))];
        for (const t of tries) { const u = absolute(t); if (u) return u; }
        return '';
      };
      const walk = (node, pre) => {
        if (size > limit) return;
        if (node.nodeType === Node.TEXT_NODE) {
          put(text(pre ? node.data : node.data.replace(/\\s+/g, ' ')));
          return;
        }
        if (node.nodeType !== Node.ELEMENT_NODE) return;
        const tag = node.localName;
        if (tag === 'script') {
          const type = (node.getAttribute('type') || '').trim().toLowerCase();
          if (type === 'application/json' || type === 'application/ld+json') {
            const id = node.id ? ' id="' + attr(node.id) + '"' : '';
            put('<script type="' + type + '"' + id + '>' + clean(node.textContent).replace(/<\\//g, '<\\\\/') + '</script>');
          }
          return;
        }
        if (drop.has(tag) || !/^[a-z][a-z0-9._-]*$/.test(tag)) return;
        let open = '<' + tag;
        for (const k of keep) {
          let v = node.getAttribute(k);
          if (k === 'src' && tag === 'img') v = picture(node) || null;
          else if ((k === 'src' || k === 'href') && v !== null) v = absolute(v) || null;
          if (v !== null) open += ' ' + k + '="' + attr(v) + '"';
        }
        put(open + '>');
        if (bare.has(tag)) return;
        const asIs = pre || tag === 'pre' || tag === 'textarea';
        if (node.shadowRoot) for (const c of node.shadowRoot.childNodes) walk(c, asIs);
        for (const c of node.childNodes) walk(c, asIs);
        put('</' + tag + '>');
      };
      walk(document.documentElement, false);
      return '<!DOCTYPE html>' + out.join('');
    })()
    """
}

// MARK: - What the page may do

extension PageReader: WKNavigationDelegate {
    public func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                        decisionHandler: @escaping @MainActor (WKNavigationActionPolicy) -> Void) {
        guard webView === view else { return decisionHandler(.cancel) }
        if action.shouldPerformDownload {
            decisionHandler(.cancel)
            if !committed { finish(.failure(Failure("a download, not a page"))) }
            return
        }
        guard let frame = action.targetFrame else { return decisionHandler(.cancel) }  // a new window
        guard frame.isMainFrame, let url = action.request.url else { return decisionHandler(.allow) }
        guard let why = Self.refusal(url) else { return decisionHandler(.allow) }
        decisionHandler(.cancel)
        // A page that is up may try a mail address or the like; that one is just not followed.
        if !committed || ["http", "https"].contains(url.scheme?.lowercased() ?? "") {
            finish(.failure(Failure("address refused: \(why)")))
        }
    }

    public func webView(_ webView: WKWebView, decidePolicyFor response: WKNavigationResponse,
                        decisionHandler: @escaping @MainActor (WKNavigationResponsePolicy) -> Void) {
        guard webView === view else { return decisionHandler(.cancel) }
        let http = response.response as? HTTPURLResponse
        if response.isForMainFrame, let why = http.flatMap({ Self.refusal(status: $0.statusCode) }) {
            decisionHandler(.cancel)
            return finish(.failure(Failure(why)))
        }
        let attachment = http?.value(forHTTPHeaderField: "Content-Disposition")?.lowercased().hasPrefix("attachment") == true
        if !response.canShowMIMEType || attachment {
            decisionHandler(.cancel)
            if response.isForMainFrame { finish(.failure(Failure("a download, not a page"))) }
            return
        }
        decisionHandler(.allow)
    }

    public func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
        guard webView === view else { return }
        loaded = false
    }

    public func webView(_ webView: WKWebView, didCommit navigation: WKNavigation!) {
        guard webView === view else { return }
        committed = true
        length = -1
        grew = false
    }

    public func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        guard webView === view else { return }
        loaded = true
        stillSince = Date()
    }

    public func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        guard webView === view else { return }
        loaded = true  // what arrived is read
    }

    public func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        guard webView === view else { return }
        let e = error as NSError
        // Cancelled by a newer navigation, or by a policy above.
        if e.code == NSURLErrorCancelled || (e.domain == "WebKitErrorDomain" && e.code == 102) || committed {
            loaded = committed
            return
        }
        finish(.failure(Failure(e.localizedDescription)))
    }

    public func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        guard webView === view else { return }
        finish(.failure(Failure("the page crashed")))
    }

    public func webView(_ webView: WKWebView, didReceive challenge: URLAuthenticationChallenge,
                        completionHandler: @escaping @MainActor (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        // Certificates are checked as usual; no password or client certificate is ever given.
        let trust = challenge.protectionSpace.authenticationMethod == NSURLAuthenticationMethodServerTrust
        completionHandler(trust ? .performDefaultHandling : .rejectProtectionSpace, nil)
    }
}

extension PageReader: WKUIDelegate {
    public func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
                        initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping @MainActor () -> Void) {
        completionHandler()
    }

    public func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                        initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping @MainActor (Bool) -> Void) {
        completionHandler(false)
    }

    public func webView(_ webView: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String, defaultText: String?,
                        initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping @MainActor (String?) -> Void) {
        completionHandler(nil)
    }

    public func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                        initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping @MainActor ([URL]?) -> Void) {
        completionHandler(nil)
    }

    public func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
                        initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
                        decisionHandler: @escaping @MainActor (WKPermissionDecision) -> Void) {
        decisionHandler(.deny)
    }
}
