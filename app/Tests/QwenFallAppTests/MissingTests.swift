import Foundation
import QwenFallClient
import QwenFallCore
import Testing
@testable import QwenFallApp

/// There is no setup: what is missing has a warning sign next to it.

@Test func everythingThereShowsNothing() {
    #expect(Missing.list(grants: .init(), sendsTo: [], model: nil, speech: false, shortcut: nil).isEmpty)
}

@Test func everyMissingThingHasItsOwnLineAndPage() {
    let none = Missing.Grants(screen: false, accessibility: false, input: false, microphone: false)
    let all = Missing.list(grants: none, sendsTo: ["OpenAI"], model: "No model.", speech: true, shortcut: "Taken.")
    #expect(all.map(\.kind) == [.screen, .accessibility, .microphone, .input, .consent, .model, .speech, .shortcut])
    #expect(all.prefix(5).allSatisfy { $0.pane == .permissions })
    #expect(all.suffix(3).map(\.pane) == [.models, .voice, .shortcuts])
    #expect(all.first { $0.kind == .consent }?.title.contains("OpenAI") == true)
    // The menu-bar icon shows it only for what nothing works without.
    #expect(all.filter(\.stops).map(\.kind) == [.screen, .accessibility, .consent, .model])
}

@Test func theLocalModelIsLookedForInTheServersList() {
    let list = Data(#"{"data":[{"id":"qwen3-vl:8b-instruct"},{"id":"llava:latest"}]}"#.utf8)
    #expect(AppState.localModelProblem("qwen3-vl:8b-instruct", list: list) == nil)
    #expect(AppState.localModelProblem("llava", list: list) == nil)
    #expect(AppState.localModelProblem("qwen3-vl:30b", list: list)?.contains("ollama pull qwen3-vl:30b") == true)
    #expect(AppState.localModelProblem("x", list: Data("no".utf8)) == nil)  // unreadable: no false alarm
}

/// A permission given in System Settings takes its sign away at the next look.
@MainActor
@Test func theSignGoesWhenThePermissionIsGiven() {
    let s = testState()
    s.grants = { Missing.Grants(accessibility: false) }
    s.refreshMissing()
    #expect(s.missing.contains { $0.kind == .accessibility })
    s.grants = { Missing.Grants() }
    s.refreshMissing()
    #expect(!s.missing.contains { $0.kind == .accessibility })
}

/// At launch nothing connects to a company the user did not allow, and no
/// window opens by itself: only a request shows why nothing happens.
@MainActor
@Test func nothingIsSentBeforeItIsAllowedAndLaunchOpensNoWindow() {
    let s = testState()
    s.consent = Disclosure.Consent()
    var shown = 0, starts = 0
    s.showDisclosure = { shown += 1 }
    s.ensureBrain = { _, done in starts += 1; done(.failed("not in tests")) }
    s.connect()
    #expect(shown == 0 && starts == 0 && s.session == nil && s.needsDisclosure)
    #expect(s.missing.contains { $0.kind == .consent })
    s.ask("what is this?")
    #expect(shown == 1 && starts == 0 && s.session == nil)
    s.acceptDisclosure()
    #expect(starts == 1)
    #expect(!s.missing.contains { $0.kind == .consent })
}

/// With a model on this Mac there is nobody to ask about.
@MainActor
@Test func aModelOnThisMacNeedsNoConsent() {
    let s = testState()
    s.consent = Disclosure.Consent()
    s.useDemoModel()
    #expect(s.shownRecipients.isEmpty && s.disclosureAccepted)
}
