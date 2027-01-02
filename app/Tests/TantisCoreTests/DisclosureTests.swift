import Foundation
import Testing
@testable import TantisCore

@Suite struct DisclosureTests {
    static let here = ["ws://127.0.0.1:8765/v1/session", "ws://localhost:8765/v1/session", "ws://[::1]:8765/v1/session"]
    static let studio = Disclosure.recipients(brainURL: "ws://studio.lan:8765/v1/session")

    /// Every model runs where the brain runs, so the address of the brain says it all.
    @Test func onlyABrainOnAnotherComputerGetsData() {
        for url in Self.here { #expect(Disclosure.recipients(brainURL: url).isEmpty, "\(url)") }
        #expect(Self.studio == ["the brain at studio.lan"])
        #expect(Disclosure.recipients(brainURL: "wss://192.168.1.20/v1/session") == ["the brain at 192.168.1.20"])
        // A name that only looks like this Mac is another computer; no address is nobody.
        #expect(Disclosure.recipients(brainURL: "ws://127.example.com:8765/v1/session") == ["the brain at 127.example.com"])
        #expect(Disclosure.recipients(brainURL: "not a url").isEmpty)
        #expect(!Disclosure.isLoopback(host: "127.example.com") && Disclosure.isLoopback(host: "127.0.0.2"))
    }

    @Test func firstRunTextNamesWhoGetsIt() {
        #expect(Disclosure.firstRun(recipients: []).contains("on this Mac only"))
        #expect(Disclosure.firstRun(recipients: Self.studio)
            == "Tantis sends your screen, your voice and the text of the app you are using to the brain at studio.lan, while it is running.")
        #expect(!Disclosure.firstRun(recipients: Self.studio).contains("this Mac"))
        #expect(Disclosure.list(["A", "B"]) == "A and B" && Disclosure.list(["A", "B", "C"]) == "A, B and C")
    }

    @Test func firstRunMentionsMemoryOnlyWhenOn() {
        let off = Disclosure.firstRun(recipients: Self.studio, memoryOn: false)
        let on = Disclosure.firstRun(recipients: Self.studio, memoryOn: true)
        #expect(off == Disclosure.firstRun(recipients: Self.studio))  // unchanged when off
        #expect(!off.contains("Memory"))
        #expect(on == off + " " + Disclosure.memorySent)
        #expect(on.contains("recent tasks and stated preferences") && on.contains("~/.tantis"))
        // The brain on this Mac: memory stays there too.
        let local = Disclosure.firstRun(recipients: [], memoryOn: true)
        #expect(local.hasSuffix(Disclosure.memoryLocal))
        #expect(local.contains("stay on this Mac"))
    }

    /// The address of a brain on another computer is asked about once; going
    /// back to this Mac, or to an address already allowed, is not.
    @Test func anotherComputerAsksAndOneAlreadyAllowedDoesNot() {
        var consent = Disclosure.Consent()
        #expect(consent.covers([]))  // nobody gets anything: nothing to ask
        consent.accept([])
        #expect(!consent.covers(Self.studio) && consent.unaccepted(Self.studio) == ["the brain at studio.lan"])
        #expect(Disclosure.newRecipientsLine(consent.unaccepted(Self.studio)) == "New since you last agreed: the brain at studio.lan.")
        consent.accept(Self.studio)
        #expect(consent.covers(Self.studio) && consent.covers([]))
        #expect(Disclosure.newRecipientsLine([]) == nil)
        #expect(!consent.covers(Disclosure.recipients(brainURL: "ws://other.lan:8765/v1/session")))
        #expect(consent.stored == ["the brain at studio.lan"])
    }

    /// A company allowed before 0.15 allows no other computer.
    @Test func consentLoadsTheStoredSet() {
        #expect(Disclosure.Consent.load(stored: nil).accepted == nil)
        #expect(Disclosure.Consent.load(stored: []).covers([]))
        let old = Disclosure.Consent.load(stored: ["OpenRouter (Google model)"])
        #expect(old.covers([]) && !old.covers(Self.studio))
        #expect(Disclosure.Consent.load(stored: Self.studio).covers(Self.studio))
    }

    /// Where the brain reads Ollama's address: the variable first, then the config file.
    @Test func ollamasAddressIsReadLikeTheBrainDoes() {
        let toml = "provider = \"ollama:x\"\n[base_urls]\nollama = \"http://127.0.0.1:11500/v1\" # a tunnel\n"
        #expect(Disclosure.ollamaBaseURL(env: [:], configText: toml) == "http://127.0.0.1:11500/v1")
        #expect(Disclosure.ollamaBaseURL(env: ["TANTIS_OLLAMA_BASE_URL": "http://127.0.0.1:9/v1"], configText: toml)
            == "http://127.0.0.1:9/v1")
        #expect(Disclosure.ollamaBaseURL(env: [:], configText: "base_urls.ollama = 'http://h/v1'\n") == "http://h/v1")
        #expect(Disclosure.ollamaBaseURL(env: [:], configText: "[base_urls]\nlmstudio = \"x\"\n") == nil)
        #expect(Disclosure.ollamaBaseURL(env: [:], configText: nil) == nil)
    }

    /// Idle: frames stay with the brain on this Mac until you ask.
    @Test func idleIndicatorSaysSharedWhenYouAsk() {
        #expect(Disclosure.menuBarTitle(capture: .screen, targetApp: nil, recipients: ["the brain at studio.lan"], active: false)
            == "Shared with the brain at studio.lan when you ask")
        #expect(Disclosure.menuBarTitle(capture: .app, targetApp: "Safari", recipients: ["the brain at studio.lan", "B"], active: false)
            == "Shared with the brain at studio.lan and B when you ask")
        #expect(Disclosure.indicator(capture: .screen, targetApp: nil, recipients: ["the brain at studio.lan"], active: false)
            .hasPrefix("Shared with the brain at studio.lan when you ask"))
        #expect(!Disclosure.indicator(capture: .screen, targetApp: nil, recipients: ["the brain at studio.lan"], active: false).contains("Sending"))
        #expect(Disclosure.menuBarTitle(capture: .app, targetApp: nil, recipients: ["the brain at studio.lan"]) == "Private: no app picked")
        #expect(Disclosure.menuBarTitle(capture: .screen, targetApp: nil, recipients: []) == "")
    }

    @Test func indicatorSaysWhatAndToWhom() {
        #expect(Disclosure.indicator(capture: .screen, targetApp: nil, recipients: ["the brain at studio.lan"])
            == "Sending your screen, voice and app text to the brain at studio.lan")
        #expect(Disclosure.indicator(capture: .app, targetApp: "Safari", recipients: ["the brain at studio.lan", "B"])
            == "Private: sending only Safari to the brain at studio.lan and B")
        #expect(Disclosure.indicator(capture: .app, targetApp: nil, recipients: ["the brain at studio.lan"]).contains("pick an app"))
        #expect(Disclosure.indicator(capture: .screen, targetApp: nil, recipients: []) == "Your screen, voice and app text stay on this Mac")
        #expect(Disclosure.menuBarTitle(capture: .screen, targetApp: nil, recipients: ["the brain at studio.lan", "B"]) == "Screen → the brain at studio.lan, B")
        #expect(Disclosure.menuBarTitle(capture: .app, targetApp: "Safari", recipients: ["the brain at studio.lan"]) == "Safari → the brain at studio.lan")
    }

    @Test func sessionCreateCarriesCaptureAndConfirmations() throws {
        let d = DisplayInfo(id: 1, widthPt: 100, heightPt: 100, scale: 2, originX: 0, originY: 0)
        let screen = try JSONSerialization.jsonObject(with: JSONEncoder().encode(
            SessionCreate(displays: [d], mode: .background, inputBackend: "ax+pid"))) as? [String: Any]
        #expect(screen?["capture"] as? String == "screen")
        #expect(screen?["confirmations"] == nil)  // default on: not sent
        let priv = try JSONSerialization.jsonObject(with: JSONEncoder().encode(
            SessionCreate(displays: [d], mode: .background, inputBackend: "ax+pid", targetApp: "FixtureApp",
                          capture: .app, confirmations: false))) as? [String: Any]
        #expect(priv?["capture"] as? String == "app")
        #expect(priv?["confirmations"] as? Bool == false)
    }
}
