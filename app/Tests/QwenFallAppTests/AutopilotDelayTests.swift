import Testing
@testable import QwenFallApp

/// Autopilot starts at once, unless QwenFall asks nothing else and the user
/// turned the delay on: then it waits as long as a confirmation does.
@MainActor
@Test func autopilotWaitsOnlyWhenAskingIsOffAndTheDelayIsOn() {
    let s = testState()
    s.countdown = 4
    #expect(s.confirmRisky && !s.waitBeforeAutopilot && s.autopilotDelay == 0)
    s.waitBeforeAutopilot = true
    #expect(s.autopilotDelay == 0)  // asking is on, so the option is not offered
    s.confirmRisky = false
    #expect(s.autopilotDelay == 4)
    s.countdown = 7
    #expect(s.autopilotDelay == 7)
    #expect(AppState(store: s.defaults).autopilotDelay == 7)  // kept
    s.waitBeforeAutopilot = false
    #expect(s.autopilotDelay == 0)
}
