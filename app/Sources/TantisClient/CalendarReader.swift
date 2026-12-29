import EventKit
import Foundation
import TantisCore

/// "What's on my calendar today" (28 December): the events of a stretch of time, read and nothing else. macOS asks the
/// user's permission at the first question; a refusal goes back as "denied".
public enum CalendarReader {
    static let most = 200

    public static func read(_ q: CalendarQuery, done: @escaping @Sendable (CalendarResult) -> Void) {
        let store = EKEventStore()
        let answer: @Sendable (Bool) -> Void = { granted in
            guard granted else { return done(CalendarResult(queryID: q.query_id, status: "denied")) }
            // Not on the main queue, where this was asked: a large calendar takes a moment.
            DispatchQueue.global(qos: .userInitiated).async {
                let window = store.predicateForEvents(withStart: Date(timeIntervalSince1970: q.start),
                                                      end: Date(timeIntervalSince1970: q.end), calendars: nil)
                let found = store.events(matching: window).filter { $0.status != .canceled }
                    .sorted { $0.startDate < $1.startDate }.prefix(most)
                done(CalendarResult(queryID: q.query_id, status: "ok", events: found.map {
                    CalendarEvent(title: String(($0.title ?? "").prefix(200)), start: $0.startDate.timeIntervalSince1970,
                                  end: $0.endDate.timeIntervalSince1970, allDay: $0.isAllDay)
                }))
            }
        }
        switch EKEventStore.authorizationStatus(for: .event) {
        case .fullAccess: answer(true)
        case .notDetermined: store.requestFullAccessToEvents { granted, _ in answer(granted) }
        default: answer(false)
        }
    }
}
