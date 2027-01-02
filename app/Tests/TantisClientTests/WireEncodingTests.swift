import ApplicationServices
import Foundation
import Testing
@testable import TantisClient
@testable import TantisCore

/// What goes over the wire and what a field says of itself. No app is read.
@Suite struct WireEncodingTests {
    @Test func aPayloadWrittenAtOnceReadsAsBefore() throws {
        let result = AXResult(queryID: "ax_1", app: "Browser",
                              elements: [AXElementInfo(role: "AXTextField", title: "Name / \"nick\"", value: "é\n2", x: -3, y: 4000, w: 5, h: 6, required: true),
                                         AXElementInfo(role: "AXLink", x: 1, y: 2, w: 3, h: 4, url: "https://example.com/a?b=1")],
                              windows: [[0, 0, 10, 10]], frame: [1568, 1014])
        func check<T: Encodable>(_ payload: T, session: String?, ts: Double) throws {
            let old = try Envelope(type: "t", id: "evt_1", session: session, ts: ts, data: JSONValue.from(payload)).encoded()
            #expect(try Envelope.encoded("t", id: "evt_1", session: session, ts: ts, payload: payload) == old)
        }
        try check(result, session: "s_1", ts: 12.345678)
        try check(FrameMeta(seq: 7, width: 1568, height: 1014, display: 1, scale: 2, changedRect: [], captured: 3.0), session: nil, ts: 3)
        try check(["b": "2", "a": "1"], session: "s", ts: 0)
    }

    @Test func aFieldIsRequiredAndWrongOnlyWhenItSaysSo() {
        func state(_ parts: [Any]) -> (value: String?, required: Bool, invalid: Bool) { AXNode.fieldState(parts.map { $0 as AnyObject }) }
        let filled = state(["Nora", true, "true"])
        #expect(filled.value == "Nora" && filled.required && filled.invalid)
        let number = state([NSNumber(value: 4), false, "false"])
        #expect(number.value == "4" && !number.required && !number.invalid)
        let none = state([NSNull(), NSNull(), NSNull()])
        #expect(none.value == nil && !none.required && !none.invalid)
    }

    /// An app that is gone answers none of the three: the field is read one by one, and is empty.
    @Test func aFieldThatDoesNotAnswerIsEmpty() {
        let state = AXNode(AXUIElementCreateApplication(-1)).fieldState
        #expect(state.value == nil && !state.required && !state.invalid)
    }
}
