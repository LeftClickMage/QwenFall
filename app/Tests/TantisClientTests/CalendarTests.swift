import Foundation
import Testing
@testable import TantisClient
@testable import TantisCore

/// `calendar.query`: answered by the app, read only. The reader here is a fake: nothing asks macOS.
@Suite struct CalendarTests {
    @MainActor @Test func theQuestionIsAnsweredWithWhatTheReaderFinds() async throws {
        let s = ClientSession(config: SessionConfig(), overlay: OverlayController())
        var sent: [Envelope] = []
        var asked: [CalendarQuery] = []
        s.connection.sentTap = { if $0.type == EventType.calendarResult { sent.append($0) } }
        s.readCalendar = { q, done in
            asked.append(q)
            done(CalendarResult(queryID: q.query_id, status: "ok", events: [CalendarEvent(title: "Lab", start: 10, end: 20, allDay: false)]))
        }
        s.handle(Envelope(type: EventType.calendarQuery, ts: 0, data: ["query_id": "cal_1", "start": 0, "end": 100]))
        for _ in 0..<50 where sent.isEmpty { try await Task.sleep(nanoseconds: 20_000_000) }
        #expect(asked.first?.end == 100)
        let reply = try #require(sent.first).payload(CalendarResult.self)
        #expect(reply.status == "ok" && reply.events.first?.title == "Lab")
    }

    @MainActor @Test func onlyAClientThatCanAskTheUserSaysItReadsTheCalendar() {
        #expect(ClientSession(config: SessionConfig(), overlay: OverlayController()).capabilities.contains("calendar"))
        #expect(!ClientSession(config: SessionConfig()).capabilities.contains("calendar"))
    }
}
