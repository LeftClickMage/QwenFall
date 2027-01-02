import Foundation
import TantisClient
import TantisCore
import Testing
@testable import TantisApp

/// There is no setup: what is missing has a warning sign next to it.

@Test func everythingThereShowsNothing() {
    #expect(Missing.list(grants: .init(), sendsTo: [], model: nil, speech: false, shortcut: nil).isEmpty)
}

@Test func everyMissingThingHasItsOwnLineAndPage() {
    let none = Missing.Grants(screen: false, accessibility: false, input: false, microphone: false)
    let all = Missing.list(grants: none, sendsTo: ["the brain at studio.lan"], model: "No model.", speech: true, shortcut: "Taken.")
    #expect(all.map(\.kind) == [.screen, .accessibility, .microphone, .input, .consent, .model, .speech, .shortcut])
    #expect(all.prefix(5).allSatisfy { $0.pane == .permissions })
    #expect(all.suffix(3).map(\.pane) == [.models, .voice, .shortcuts])
    #expect(all.first { $0.kind == .consent }?.title.contains("studio.lan") == true)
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

/// At launch nothing connects to another computer the user did not allow, and no
/// window opens by itself: only a request shows why nothing happens.
@MainActor
@Test func nothingIsSentBeforeItIsAllowedAndLaunchOpensNoWindow() {
    let s = testState()
    s.brainURL = "ws://0.0.0.0:9/v1/session"  // no loopback address, and nothing leaves this Mac
    var shown = 0
    s.showDisclosure = { shown += 1 }
    s.ensureBrain = { _, _ in Issue.record("the brain of another computer is not started here") }
    s.connect()
    #expect(shown == 0 && s.session == nil && s.needsDisclosure)
    #expect(s.missing.contains { $0.kind == .consent })
    s.ask("what is this?")
    #expect(shown == 1 && s.session == nil)
    s.acceptDisclosure()
    #expect(s.session != nil && !s.needsDisclosure)
    #expect(!s.missing.contains { $0.kind == .consent })
    s.session?.close()
    s.session = nil
}

/// With the brain on this Mac there is nobody to ask about.
@MainActor
@Test func aBrainOnThisMacNeedsNoConsent() {
    let s = testState()
    #expect(s.shownRecipients.isEmpty && s.disclosureAccepted)
}
