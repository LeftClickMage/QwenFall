import Foundation
import Testing
@testable import TantisApp

/// "Ask before using Hidden Lookup": on unless turned off, kept, and locked while a task runs.
@MainActor
@Test func askingBeforeALookupIsOnUnlessTurnedOff() {
    let s = testState()
    #expect(s.askBeforeLookup)
    s.askBeforeLookup = false
    #expect(!AppState(store: s.defaults).askBeforeLookup)
}

@MainActor
@Test func askingBeforeALookupDoesNotChangeWhileATaskRuns() {
    let r = Running()
    r.start()
    r.session.askBeforeLookup = true
    r.state.askBeforeLookup = false
    #expect(r.state.askBeforeLookup && r.session.askBeforeLookup)
    r.label("Listening")
    r.state.askBeforeLookup = false
    #expect(!r.state.askBeforeLookup && !r.session.askBeforeLookup)
}
