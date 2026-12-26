import Foundation
/// Whether a session still sees the screen. A capture belongs to the display it
/// started on: unplug that one and no more pictures come, without an error, and
/// the model would go on working from the last one.
public struct ScreenSight {
    /// Pictures come at least once a second, also of a still screen.
    public static let patience = 10.0

    public let displays: [DisplayGeometry]
    /// Only when the whole screen is shared: a private app without a window sends none.
    let needsFrames: Bool
    public var lastFrame: Double?
    private var before: [DisplayGeometry]
    private var told = false

    public init(displays: [DisplayGeometry], needsFrames: Bool) {
        self.displays = displays
        self.needsFrames = needsFrames
        before = displays
    }

    /// True once, when the displays have changed and settled (the same at two
    /// checks in a row) or the pictures stopped. A session that never got a
    /// picture is not lost, so a locked screen does not open one after another.
    public mutating func lost(now: Double, displays current: [DisplayGeometry]) -> Bool {
        defer { before = current }
        guard !told, !current.isEmpty else { return false }
        let moved = current != displays && current == before
        let silent = needsFrames && lastFrame.map { now - $0 > Self.patience } == true
        told = moved || silent
        return told
    }
}

/// Whether a capture that was started really works. It hands over something at
/// least once a second, also of a still screen, so silence means it is dead.
public struct CaptureWatch {
    /// How long the first picture may take; twice that after each failure in a row, at most `slowest`.
    public static let first = 1.0, slowest = 10.0
    /// Pictures came and then stopped.
    public static let gap = 3.0
    public private(set) var failures = 0

    public init() {}

    /// Right away; after that only at the pace of `silent`.
    public var mayRetry: Bool { failures < 3 }

    public func silent(now: Double, began: Double, last: Double?) -> Bool {
        let patience = min(Self.slowest, Self.first * pow(2, Double(min(failures, 10))))
        guard let last, last >= began else { return now - began >= patience }
        return now - last >= max(Self.gap, patience)
    }

    public mutating func failed() { failures += 1 }
    public mutating func worked() { failures = 0 }
}

/// When the screen is looked at at all: from the press of the talk keys, the
/// first key in the box or the start of a task, until a little after the last
/// of them. In between no picture is taken (the owner's wish, 20 December).
public struct ScreenWish {
    /// The follow-up to an answer often comes right after it.
    public static let lingers = 10.0
    private var last = -Double.infinity

    public init() {}

    /// Something was pressed, typed or said just now.
    public mutating func asked(now: Double) { last = max(last, now) }

    /// `active`: a task runs, words are coming in, or Live is on.
    public mutating func wanted(now: Double, active: Bool) -> Bool {
        if active { asked(now: now) }
        return now - last < Self.lingers
    }
}

/// Which of any number of displays to look at: the one the work is on. The last
/// thing to happen says so: another app or window came to the front, or (between
/// tasks) the pointer went to another display. While a task runs the pointer may be QwenFall's
/// own, so only the window counts.
public struct DisplayFollower {
    /// The front app, and the display of its front window (nil: it has none).
    public struct Front: Equatable {
        let pid: Int32, display: UInt32?
        public init(pid: Int32, display: UInt32?) {
            self.pid = pid
            self.display = display
        }
    }

    private var pointer: UInt32?, front: Front?
    private var passing: UInt32?

    /// How things are when the capture starts, on the pointer's display.
    public init(pointer: UInt32?, front: Front?) {
        self.pointer = pointer
        self.front = front
    }

    /// The display to go to, or nil to stay. `pointer`: nil when it was not
    /// looked at. `asking`: QwenFall itself is in front (its command box), so
    /// what counts is the app behind it, not where its icon was clicked.
    public mutating func next(pointer now: UInt32?, front app: Front?, working: Bool, asking: Bool) -> UInt32? {
        var go: UInt32?
        if let now {
            // Two checks in a row: crossing a display on the way to another does not count.
            if now != pointer, now == passing {
                pointer = now
                if !working { go = now }
            }
            passing = now
        }
        if asking { return front?.display ?? go }
        // An app without a window for a moment has not gone anywhere.
        if let app, app != front, app.display != nil || app.pid != front?.pid {
            front = app
            go = app.display ?? go
        }
        return go
    }
}
