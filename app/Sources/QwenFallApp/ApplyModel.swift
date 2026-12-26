import Foundation
import QwenFallCore

/// Settings > Apply with Simplify: the lines of the user's own text file as
/// boxes. A change is written a moment after the last letter, into its own
/// line. No answer is logged or sent from here.
final class ApplyModel: ObservableObject {
    @Published private(set) var details = ApplyDetails()
    @Published private(set) var trouble: String?
    @Published private(set) var fileThere = false
    @Published private(set) var sentThere = false
    @Published private(set) var jobs = ApplyJobs()
    /// What stands in the boxes, as typed ("New " on its way to "New Jersey").
    @Published private var typed: [String: String] = [:]
    private var waiting: [String: String] = [:]
    private var pending: DispatchWorkItem?
    private var read: Date?
    private(set) var directory = MemoryStore.defaultDirectory
    let delay: TimeInterval

    init(delay: TimeInterval = 0.7) { self.delay = delay }

    var file: URL { directory.appendingPathComponent(ApplyDetails.fileName) }
    var sentFile: URL { directory.appendingPathComponent(ApplyDetails.sentFileName) }

    func open(_ directory: URL) {
        self.directory = directory
        read = nil
        refresh()
    }

    /// Reads the file when it is another one than before: the brain adds answers, and the user may edit it by hand.
    func refresh() {
        set(\.jobs, ApplyJobs.load(directory))
        guard waiting.isEmpty else { return }
        let changed = stamp
        set(\.sentThere, FileManager.default.fileExists(atPath: sentFile.path))
        set(\.fileThere, changed != nil)
        guard changed == nil || changed != read else { return }
        read = changed
        do {
            set(\.details, try ApplyDetails.load(directory) ?? ApplyDetails())
            set(\.trouble, nil)
        } catch { set(\.trouble, Self.unreadable) }
        if !typed.isEmpty { typed = [:] }
    }

    func value(_ field: ApplyDetails.Field) -> String { typed[field.key] ?? details[field] }
    func value(_ other: ApplyDetails.Other) -> String { typed[other.question] ?? other.answer }

    func edit(_ question: String, _ answer: String) {
        typed[question] = answer
        waiting[question] = answer
        pending?.cancel()
        let work = DispatchWorkItem { [weak self] in self?.flush() }
        pending = work
        DispatchQueue.main.asyncAfter(deadline: .now() + delay, execute: work)
    }

    /// Writes what is waiting, now: also when the page goes away.
    func flush() {
        pending?.cancel()
        pending = nil
        guard !waiting.isEmpty else { return }
        let these = waiting
        write { d in these.sorted { $0.key < $1.key }.forEach { d.set($0.key, to: $0.value) } }
        if trouble == nil { waiting = [:] }
    }

    func remove(_ question: String) {
        flush()
        write { $0.remove(question) }
        typed[question] = nil
    }

    private func write(_ edit: (inout ApplyDetails) -> Void) {
        do {
            details = try ApplyDetails.change(directory, edit)
            set(\.trouble, nil)
        } catch ApplyDetails.Trouble.unreadable {
            set(\.trouble, Self.unreadable)
        } catch { set(\.trouble, "This could not be saved: QwenFall may not write to \(directory.path).") }
        read = stamp
        set(\.fileThere, read != nil)
    }

    private static let unreadable = "The text file with your answers cannot be read as text, so nothing is changed in it. Open it and save it as plain text (UTF-8)."

    private var stamp: Date? {
        (try? FileManager.default.attributesOfItem(atPath: file.resolvingSymlinksInPath().path))?[.modificationDate] as? Date
    }

    private func set<V: Equatable>(_ path: ReferenceWritableKeyPath<ApplyModel, V>, _ new: V) {
        if self[keyPath: path] != new { self[keyPath: path] = new }
    }
}
