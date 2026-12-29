import Testing
@testable import TantisApp

/// "Ask before using Autopilot": on unless turned off, whatever else Tantis asks; it waits as long as a confirmation does.
@MainActor
@Test func autopilotWaitsUnlessThatIsTurnedOff() {
    let s = testState()
    s.countdown = 4
    #expect(s.confirmRisky && s.waitBeforeAutopilot && s.autopilotDelay == 4)
    s.confirmRisky = false
    #expect(s.autopilotDelay == 4)
    s.countdown = 7
    #expect(AppState(store: s.defaults).autopilotDelay == 7)  // kept
    s.waitBeforeAutopilot = false
    #expect(s.autopilotDelay == 0 && AppState(store: s.defaults).autopilotDelay == 0)
}
