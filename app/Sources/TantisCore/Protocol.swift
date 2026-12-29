import Foundation

/// Client <-> brain wire contract (protocol v1).
public enum EventType {
    // client -> brain
    public static let sessionCreate = "session.create"
    public static let inputTextAppend = "input.text.append"
    public static let inputAudioEnd = "input.audio.end"
    public static let commandResults = "computer.command.results"
    public static let inputNack = "computer.input.nack"
    public static let taskActivate = "task.activate"
    public static let taskDismiss = "task.dismiss"
    public static let taskFinish = "task.finish"
    public static let confirmReply = "confirm.reply"
    public static let clientState = "client.state"
    public static let mediaFrameMeta = "media.frame.meta"
    public static let liveStart = "live.start"
    public static let liveStop = "live.stop"
    public static let axResult = "ax.result"
    public static let axElements = "ax.elements"
    public static let pageResult = "page.result"
    public static let calendarResult = "calendar.result"
    /// The user's local memory as short planner context ("" = none).
    public static let memorySet = "memory.set"
    public static let routinesSet = "routines.set"
    /// Type an answer into the focused field (safety gate and mode apply).
    public static let answerInsert = "answer.insert"
    /// The user cleared, dismissed or paused drawings, or one moved (docs/draw.md).
    public static let drawEvent = "draw.event"
    /// What a look found, and a click while marks show (PointProtocol.swift).
    public static let pointResult = "point.result"
    public static let pointEvent = "point.event"
    // brain -> client
    public static let liveState = "live.state"
    public static let liveTranscript = "live.transcript"
    public static let liveActivity = "live.activity"
    public static let axQuery = "ax.query"
    public static let pointQuery = "point.query"
    public static let pointShow = "point.show"
    public static let pageRead = "page.read"
    public static let calendarQuery = "calendar.query"
    public static let sessionCreated = "session.created"
    public static let labelUpdated = "computer.label.updated"
    public static let commands = "computer.commands"
    public static let safetyStarted = "computer.safety.started"
    public static let safetyFinished = "computer.safety.finished"
    public static let confirmRequest = "confirm.request"
    public static let inkDraw = "ink.draw"
    public static let say = "say"
    public static let taskUpdated = "task.updated"
    public static let clockReport = "clock.report"
    public static let error = "error"
}

/// `{"type", "id", "session", "ts", "data"}`.
public struct Envelope: Codable, Equatable, Sendable {
    public var type: String
    public var id: String
    public var session: String?
    public var ts: Double
    public var data: JSONValue

    public init(type: String, id: String = Envelope.newID(), session: String? = nil, ts: Double, data: JSONValue = [:]) {
        self.type = type
        self.id = id
        self.session = session
        self.ts = ts
        self.data = data
    }

    public static func newID() -> String {
        "evt_" + UUID().uuidString.replacingOccurrences(of: "-", with: "").prefix(20).lowercased()
    }

    public func encoded() throws -> String {
        let enc = JSONEncoder()
        enc.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
        return String(decoding: try enc.encode(self), as: UTF8.self)
    }

    /// The text `encoded()` gives for an envelope that holds `payload`, written from the payload itself. Through
    /// `JSONValue.from` a page's 1500 controls were encoded, parsed and encoded again: 22 ms instead of 2.
    public static func encoded<T: Encodable>(_ type: String, id: String = Envelope.newID(), session: String?, ts: Double, payload: T) throws -> String {
        let enc = JSONEncoder()
        enc.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
        return String(decoding: try enc.encode(Outgoing(type: type, id: id, session: session, ts: ts, data: payload)), as: UTF8.self)
    }

    private struct Outgoing<T: Encodable>: Encodable {
        var type: String, id: String, session: String?, ts: Double, data: T
    }

    public static func decode(_ text: String) throws -> Envelope {
        try JSONDecoder().decode(Envelope.self, from: Data(text.utf8))
    }

    /// Decode `data` into a typed payload.
    public func payload<T: Decodable>(_ type: T.Type) throws -> T { try data.decode(type) }
}

// MARK: - Typed payloads (client -> brain)

public struct DisplayInfo: Codable, Equatable, Sendable {
    public var id: UInt32
    public var width_pt: Double
    public var height_pt: Double
    public var scale: Double
    public var origin: [Double]  // [x, y] in Quartz global points (top-left origin)

    public init(id: UInt32, widthPt: Double, heightPt: Double, scale: Double, originX: Double, originY: Double) {
        self.id = id
        self.width_pt = widthPt
        self.height_pt = heightPt
        self.scale = scale
        self.origin = [originX, originY]
    }
}

public enum InputMode: String, Codable, CaseIterable, Sendable {
    case dryRun = "dry-run"
    case background
    case drive
    /// Explain, point and draw; never act. The executor refuses every acting
    /// command in this mode (Command.isGuideSafe) and posts no OS event.
    case guide
}

public struct SessionCreate: Codable, Equatable, Sendable {
    public var client: String
    public var displays: [DisplayInfo]
    public var modes: [String]
    public var mode: String
    public var input_backend: String
    public var target_app: String?
    /// "screen" (whole display) or "app" (Private mode: only target_app's windows).
    public var capture: String?
    /// false: the user turned confirmations off; the brain never asks.
    public var confirmations: Bool?
    /// Optional features this client implements: "ax.query", "live", "voice.out", "page.read",
    /// "draw" (shapes, ink and the answer card), "draw.visible" (drawings are in the frames).
    public var capabilities: [String]?
    /// How long the brain waits for the screen between steps. Absent: normal.
    public var pace: String?

    public init(client: String = Tantis.clientName, displays: [DisplayInfo], mode: InputMode, inputBackend: String, targetApp: String? = nil,
                capture: CaptureMode = .defaultMode, confirmations: Bool = true,
                capabilities: [String]? = Tantis.capabilities, pace: Pace = .normal) {
        self.client = client
        self.displays = displays
        self.modes = mode == .dryRun ? ["dry-run"] : ["dry-run", mode.rawValue]
        self.mode = mode.rawValue
        self.input_backend = inputBackend
        self.target_app = targetApp
        self.capture = capture.rawValue
        self.confirmations = confirmations ? nil : false
        self.capabilities = capabilities
        self.pace = pace == .normal ? nil : pace.rawValue
    }
}

/// Settings > General > Speed.
public enum Pace: String, Sendable {
    /// Waits after every line until the screen has reacted and gone quiet.
    case careful
    case normal
    /// Gives up sooner on a screen that does not react.
    case fast

    /// From the slider: 0, 0.5 or 1.
    public init(speed: Double) { self = speed < 0.25 ? .careful : speed > 0.75 ? .fast : .normal }
}

// MARK: - Live mode (docs/REFERENCE.md: Live on this Mac)

/// Live backends the app may start. Untested ones (the Qwen Omni stub) and
/// the offline fake stay reachable from `tantis-client` for development only.
public enum LiveProviders {
    public static let appDefault = "gemini-live:gemini-4-live"
    public static let appVendors: Set<String> = ["gemini-live", "gemini", "openai-realtime", "realtime", "openai"]

    /// Live without a company: the brain hears the microphone with its own
    /// speech model and the chosen model does the work (live/local.py).
    public static let onThisMac = "local"

    /// `spec` when the app may use it, else the default. With the voice kept
    /// on this Mac it is always `onThisMac`: the microphone is never streamed.
    public static func forApp(_ spec: String?, voiceLocal: Bool = false) -> String {
        if voiceLocal { return onThisMac }
        guard let s = spec, let vendor = s.split(separator: ":").first.map(String.init),
              appVendors.contains(vendor.lowercased()) else { return appDefault }
        return s
    }
}

/// A speech model the brain can run on this Mac (src/tantis/audio/local_speech.py).
public struct LocalSpeechModel: Equatable, Sendable, Identifiable {
    public let id: String  // the brain's --stt spec
    public let name: String
    public let size: String
    public let note: String

    public static let all: [LocalSpeechModel] = [
        .init(id: "parakeet:v3", name: "Parakeet v3", size: "670 MB",
              note: "Recommended. Accurate and quick, 25 European languages."),
        .init(id: "canary:180m-flash", name: "Canary 180M Flash", size: "580 MB",
              note: "Fastest, but misses more words. English, French, German or Spanish. Uses your Mac's language by default."),
        .init(id: "whisper:small", name: "Whisper Small", size: "250 MB",
              note: "Smallest, 99 languages. About 2 s a sentence on an Intel Mac; weak on single words."),
        .init(id: "whisper:turbo", name: "Whisper Turbo", size: "1.1 GB",
              note: "Accurate, 99 languages. Slow without a recent Mac: about 10 s a sentence on Intel. Uses up to 4 GB of memory."),
    ]

    /// The saved choice, or nil (cloud) when it names no model here.
    public static func named(_ id: String?) -> LocalSpeechModel? { all.first { $0.id == id } }

    /// `speech-model status` lines: "<spec> ready" or "<spec> missing".
    public static func status(line: String) -> (id: String, state: SpeechModelState)? {
        let parts = line.split(separator: " ").map(String.init)
        guard parts.count == 2, named(parts[0]) != nil, let s = SpeechModelState(line: parts[1]) else { return nil }
        return (parts[0], s)
    }
}

/// One line of `tantis speech-model install` output.
public enum SpeechModelState: Equatable, Sendable {
    case checking, unavailable, missing, ready
    case downloading(Double)
    case failed(String)

    public init?(line: String) {
        let parts = line.split(separator: " ", maxSplits: 1).map(String.init)
        switch parts.first {
        case "unavailable": self = .unavailable
        case "missing": self = .missing
        case "ready": self = .ready
        case "progress":
            guard parts.count == 2, let p = Double(parts[1]) else { return nil }
            self = .downloading(min(1, max(0, p)))
        case "error": self = .failed(parts.count == 2 ? parts[1] : "The speech model could not be installed.")
        default: return nil
        }
    }

    /// Why `tantis speech-model remove` failed, or nil when it removed the
    /// model (exit status 0). The tool prints `error <reason>` and exits 1
    /// when files stay behind; without such a line the reason is a general one.
    public static func removalError(succeeded: Bool, output: [String]) -> String? {
        if succeeded { return nil }
        for line in output.reversed() where line.hasPrefix("error ") {
            if case .failed(let why)? = SpeechModelState(line: line), !why.isEmpty { return why }
        }
        return "The speech model could not be removed."
    }
}

public struct LiveStart: Codable, Equatable, Sendable {
    public var provider: String?
    /// Play the live model's voice. Spoken replies are opt-in: the brain sends
    /// no voice unless this is true.
    public var speak: Bool?
    public init(provider: String? = nil, speak: Bool? = nil) {
        self.provider = provider
        self.speak = speak
    }
}

public struct LiveState: Codable, Equatable, Sendable {
    public var on: Bool
    public var provider: String?
    public var fps: Double?
    public var error: String?
}

public struct LiveTranscript: Codable, Equatable, Sendable {
    public var role: String  // user | agent
    public var text: String
    public var final: Bool?
}

public struct LiveActivity: Codable, Equatable, Sendable {
    public var who: String  // user | agent
    public var active: Bool
    public var interrupted: Bool?
}

public struct AXQuery: Codable, Equatable, Sendable {
    public var query_id: String
    public var app: String?
    /// true: all text of the window instead of its elements.
    public var text: Bool?
    /// true: only the address of the page in the front window.
    public var page: Bool?
    /// true: the elements of the whole page, also those scrolled away (their `y` lies outside the frame), and of a
    /// window that asks for a file all but the files.
    public var form: Bool?
    /// true: the words that the newest frame shows of the page in the front window, read from its pixels. For a form that
    /// its site hides from accessibility.
    public var seen: Bool?
}

/// One actionable element, frame in screenshot pixels of the latest frame.
public struct AXElementInfo: Codable, Equatable, Sendable {
    public var role: String
    public var title: String?
    public var label: String?
    public var placeholder: String?
    public var id: String?
    public var value: String?
    public var x: Int
    public var y: Int
    public var w: Int
    public var h: Int
    /// Element-table id (`ax.elements` only).
    public var n: Int?
    /// false when the element is disabled (`ax.elements`, and `ax.query` with `form`; omitted when enabled).
    public var enabled: Bool?
    /// AX help text (tooltip): the name of many icon buttons.
    public var help: String?
    /// For an element with no name: its nearest named ancestor (not a window).
    public var ancestor: String?
    /// The title and text of the sheet, dialog or alert it sits in.
    public var dialog: String?
    /// The open menu, popover, sheet or dialog it sits in (`ElementContext.layer`), on top of the app.
    public var layer: String?
    /// true when it is the selected row, cell or tab, or sits in it (omitted otherwise).
    public var selected: Bool?
    /// Of a link: where it leads (http and https only).
    public var url: String?
    /// Of a field: the page says that it has to be filled in, or that what is in it is wrong (omitted otherwise).
    public var required: Bool?
    public var invalid: Bool?
    /// Of a check box or radio button: the name of the group that it is in, which is the question it belongs to.
    public var group: String?
    /// true in a page that is laid over the page it is in, such as an application over the page of the job (omitted otherwise).
    public var over: Bool?
    /// Of a long text, with `form` only: all of it, where `value` is its beginning (`ElementContext.whole`).
    public var full: String?
    public init(role: String, title: String? = nil, label: String? = nil, placeholder: String? = nil, id: String? = nil, value: String? = nil,
                x: Int, y: Int, w: Int, h: Int, n: Int? = nil, enabled: Bool? = nil,
                help: String? = nil, ancestor: String? = nil, dialog: String? = nil, layer: String? = nil,
                selected: Bool? = nil, url: String? = nil, required: Bool? = nil, invalid: Bool? = nil, group: String? = nil, over: Bool? = nil,
                full: String? = nil) {
        self.full = full
        self.n = n
        self.over = over
        self.required = required
        self.invalid = invalid
        self.group = group
        self.url = url
        self.selected = selected
        self.layer = layer
        self.enabled = enabled
        self.help = help
        self.ancestor = ancestor
        self.dialog = dialog
        self.role = role
        self.title = title
        self.label = label
        self.placeholder = placeholder
        self.id = id
        self.value = value
        self.x = x
        self.y = y
        self.w = w
        self.h = h
    }
}

public struct AXResult: Codable, Equatable, Sendable {
    public var query_id: String
    public var app: String?
    public var elements: [AXElementInfo]
    /// The app's window rectangles [x, y, w, h] in frame pixels.
    public var windows: [[Int]]?
    /// [width, height] of the frame these pixel coordinates belong to.
    public var frame: [Int]?
    /// For a query with `text`: the static texts in reading order, also those scrolled away.
    public var text: [String]?
    /// The same for the names of the buttons.
    public var buttons: [String]?
    /// The text of the document that is open in an editor (TextEdit, Notes), which is not in `text`. Never a field of a web page.
    public var document: String?
    /// For a query with `page`: the address of the page in the front window.
    public var url: String?
    /// The title of the app's front window, with its elements.
    public var title: String?
    public init(queryID: String, app: String?, elements: [AXElementInfo], windows: [[Int]]? = nil, frame: [Int]? = nil,
                text: [String]? = nil, buttons: [String]? = nil, document: String? = nil, url: String? = nil, title: String? = nil) {
        self.text = text
        self.document = document
        self.title = title
        self.url = url
        self.buttons = buttons
        query_id = queryID
        self.app = app
        self.elements = elements
        self.windows = windows
        self.frame = frame
    }
}

/// `ax.elements`: the target app's numbered element table, pushed after the
/// frame it was read for. `unchanged: true` (no `elements`) says table
/// `table` still holds for frame `frame_seq`.
public struct AXElements: Codable, Equatable, Sendable {
    public var table: String
    public var frame_seq: UInt32
    public var frame: [Int]  // [w, h] of the frame the rects are in
    public var elements: [AXElementInfo]?
    public var truncated: Bool?
    public var unchanged: Bool?
    public init(table: String, frameSeq: UInt32, frame: [Int], elements: [AXElementInfo]?, truncated: Bool? = nil, unchanged: Bool? = nil) {
        self.table = table
        frame_seq = frameSeq
        self.frame = frame
        self.elements = elements
        self.truncated = truncated
        self.unchanged = unchanged
    }
}

public struct CommandResult: Codable, Equatable, Sendable {
    public var cmd_id: String
    public var ok: Bool
    public var at: Double
    public var error: String?
    public var observed: JSONValue?

    public init(cmdID: String, ok: Bool, at: Double, error: String? = nil, observed: JSONValue? = nil) {
        self.cmd_id = cmdID
        self.ok = ok
        self.at = at
        self.error = error
        self.observed = observed
    }
}

public struct CommandResults: Codable, Equatable, Sendable {
    public var results: [CommandResult]
    public init(results: [CommandResult]) { self.results = results }
}

public enum NackScope: String, Codable, Sendable {
    case userInput = "user-input"
    case escape
    case permission
}

public struct InputNack: Codable, Equatable, Sendable {
    public var scope: NackScope
    public var cmd_ids: [String]
    public var released: [String]
    public init(scope: NackScope, cmdIDs: [String], released: [String]) {
        self.scope = scope
        self.cmd_ids = cmdIDs
        self.released = released
    }
}

/// A typed request. `replay: true` (History's "Replay in Dry-run") starts it
/// as a model task (origin "model"): a replayed title may be model text, so
/// it never becomes a remembered task or preference. Absent = typed by the user.
public struct InputTextAppend: Codable, Equatable, Sendable {
    public var text: String
    public var replay: Bool?
    public var routine_only: Bool? = nil
    /// Picked under the questions of a form (`TaskUpdated.asks`), by question.
    public var answers: [String: String]? = nil
    /// With `answers`: write them down, start nothing.
    public var later: Bool? = nil
    public init(text: String, replay: Bool? = nil) {
        self.text = text
        self.replay = replay
    }
}

/// The user (or the client) changed the model's drawings: cleared, dismissed,
/// moved with a window, paused or resumed. One feedback line for the planner.
public struct DrawEvent: Codable, Equatable, Sendable {
    public enum Kind: String, Codable, Sendable { case cleared, dismissed, moved, paused, resumed }
    public var kind: String
    public var ids: [String]?
    public var by: String?
    public init(kind: Kind, ids: [String] = [], byUser: Bool = true) {
        self.kind = kind.rawValue
        self.ids = ids.isEmpty ? nil : Array(ids.prefix(32))
        self.by = byUser ? "user" : "client"
    }
}

public struct ConfirmReply: Codable, Equatable, Sendable {
    public var confirm_id: String
    public var approved: Bool
    public init(confirmID: String, approved: Bool) {
        self.confirm_id = confirmID
        self.approved = approved
    }
}

public struct ClientState: Codable, Equatable, Sendable {
    public struct Point: Codable, Equatable, Sendable {
        public var x: Double
        public var y: Double
        public init(x: Double, y: Double) { self.x = x; self.y = y }
    }
    /// The element with keyboard focus in the target app (the frontmost app
    /// without a target): what Space or Return would press. `context` is the
    /// title and text of the dialog around it. Never a field's value.
    public struct Focus: Codable, Equatable, Sendable {
        public var role: String
        public var title: String
        public var context: String?
        /// cmd_id of the last command the client had run when it read this focus.
        public var after_cmd: String?
    }
    public var held: [String]
    public var frontmost_app: String?
    public var pointer: Point
    public var ax_focus: Focus?
    /// False: no pictures are taken until something is asked, and the brain
    /// drops those it has. nil from a client that always takes them.
    public var watching: Bool?
    public init(held: [String], frontmostApp: String?, pointerX: Double, pointerY: Double, axFocus: (role: String, title: String)? = nil,
                focusContext: String? = nil, focusAfterCmd: String? = nil, watching: Bool? = nil) {
        self.watching = watching
        self.held = held
        self.frontmost_app = frontmostApp
        self.pointer = Point(x: pointerX, y: pointerY)
        let context = focusContext.flatMap { $0.trimmingCharacters(in: .whitespaces).isEmpty ? nil : $0 }
        self.ax_focus = axFocus.map { Focus(role: $0.role, title: $0.title, context: context, after_cmd: focusAfterCmd) }
    }
}

public struct FrameMeta: Codable, Equatable, Sendable {
    public var seq: UInt32
    public var width: Int
    public var height: Int
    public var display: UInt32
    public var scale: Double
    public var changed_rect: [Int]?  // [x, y, w, h] in frame pixels; [] = unchanged (heartbeat)
    /// Screen area the frame shows, `[x, y, w, h]` in global points, when it is
    /// a crop (the target app's windows) rather than the whole display.
    public var region: [Double]?
    /// Target-app capture: the number of the app's windows in the frame. A
    /// change (a dialog or sheet opened) always matters, however small.
    public var windows: Int?
    /// When the pixels were captured (session clock, never after the frame's
    /// ts). The brain counts a frame captured after a command's `at` as
    /// showing it, even when the frame arrives before the acknowledgement.
    public var captured: Double?
    public init(seq: UInt32, width: Int, height: Int, display: UInt32, scale: Double, changedRect: [Int]?, region: [Double]? = nil,
                windows: Int? = nil, captured: Double? = nil) {
        self.seq = seq
        self.width = width
        self.height = height
        self.display = display
        self.scale = scale
        self.changed_rect = changedRect
        self.region = region
        self.windows = windows
        self.captured = captured
    }
}

// MARK: - Typed payloads (brain -> client)

public struct SessionCreated: Codable, Equatable, Sendable {
    public var routines: Bool? = nil
    public var session: String
    public var brain: String?
    public var provider: String?
    public var decider: String?
    /// The brain's speech-to-text runs on this Mac (whisper-local). Absent from older brains.
    public var voice_local: Bool?
}

public enum AgentLabel: String, Codable, CaseIterable, Sendable {
    case listening = "Listening"
    case thinking = "Thinking"
    case working = "Working"
    case paused = "Paused"
    case waiting = "Waiting for you"
    case idle = "Idle"
}

public struct LabelUpdated: Codable, Equatable, Sendable {
    public var label: String
    public var detail: String?
    /// The task goes on, but it uses the mouse and keyboard no more.
    public var hands_free: Bool?
    /// A Hidden Lookup began (true) or is over (false).
    public var lookup: Bool?
    public init(label: String, detail: String? = nil, handsFree: Bool? = nil, lookup: Bool? = nil) {
        self.label = label
        self.detail = detail
        self.hands_free = handsFree
        self.lookup = lookup
    }
    public var known: AgentLabel { AgentLabel(rawValue: label) ?? .working }
}

public struct WireCommand: Codable, Equatable, Sendable {
    public struct Target: Codable, Equatable, Sendable {
        public var x: Double
        public var y: Double
        public var display: UInt32?
    }
    /// Element commands: the table the id was taken from.
    public struct ElementRef: Codable, Equatable, Sendable {
        public var table: String
        public var n: Int
        public init(table: String, n: Int) {
            self.table = table
            self.n = n
        }
    }
    /// `copy X Y W H`: the picture the brain cut from the frame, as a base64 PNG.
    public struct Picture: Codable, Equatable, Sendable {
        public var png: String
        public var width: Int?
        public var height: Int?
        public init(png: String, width: Int? = nil, height: Int? = nil) {
            self.png = png
            self.width = width
            self.height = height
        }
    }
    public var cmd_id: String
    public var line: String
    public var target: Target?
    public var mode: String?
    public var image: Picture?
    /// Newest frame seq the model had seen when it wrote this line.
    public var frame_seq: UInt32?
    public var element: ElementRef?
    /// The line took the brain's fast safety path: act through AX only, and
    /// refuse with `ax_focus_failed` rather than click or type at the
    /// element's centre when AX focus fails.
    public var ax_only: Bool?
    /// The model picked this spot again on a newer picture after it was found
    /// stale: it is the target, only it keeps changing (a playing video).
    public var checked: Bool?
    /// An `open` line of a web address: the browser the user named ("on Zen").
    public var browser: String?
    public init(cmdID: String, line: String, frameSeq: UInt32? = nil, mode: String? = nil, element: ElementRef? = nil,
                axOnly: Bool? = nil) {
        self.cmd_id = cmdID
        self.line = line
        self.frame_seq = frameSeq
        self.mode = mode
        self.element = element
        self.ax_only = axOnly
    }
}

public struct CommandsEvent: Codable, Equatable, Sendable {
    public var cmds: [WireCommand]
    public var turn: String?
    public var frame_seq: UInt32?
    public init(cmds: [WireCommand], turn: String? = nil, frameSeq: UInt32? = nil) {
        self.cmds = cmds
        self.turn = turn
        self.frame_seq = frameSeq
    }
}

public struct SafetyEvent: Codable, Equatable, Sendable {
    public var cmd_id: String
    public var risk: Double?
    public var outcome: String?
    public var reason: String?
    /// `computer.safety.started` for a line that acts at a point: where, in
    /// pixels of frame `frame_seq`. Feedback only (the overlay flies there).
    public var target: WireCommand.Target?
    public var frame_seq: UInt32?
    /// A second `computer.safety.finished` for a line that showed a target
    /// but was not sent after all (stale target, repeat guard, declined).
    public var withdrawn: Bool?
}

public struct ConfirmRequest: Codable, Equatable, Sendable {
    public var confirm_id: String
    public var cmd_id: String?
    public var summary: String
    public var countdown_s: Double
    /// A yes hands the pointer to the task until it ends.
    public var autopilot: Bool?
    /// A yes lets the question go to a search engine, in a private page that nobody sees.
    public var lookup: Bool?
    public init(confirmID: String, cmdID: String?, summary: String, countdown: Double, autopilot: Bool? = nil, lookup: Bool? = nil) {
        self.confirm_id = confirmID
        self.cmd_id = cmdID
        self.summary = summary
        self.countdown_s = countdown
        self.autopilot = autopilot
        self.lookup = lookup
    }
}

public struct InkDraw: Codable, Equatable, Sendable {
    public var shape: String  // circle | rect | arrow | line | text | clear
    public var params: JSONValue
    public var color: String?
    public var ttl_ms: Int?
    public init(shape: String, params: JSONValue, color: String? = nil, ttlMs: Int? = nil) {
        self.shape = shape
        self.params = params
        self.color = color
        self.ttl_ms = ttlMs
    }
}

public struct SayEvent: Codable, Equatable, Sendable {
    /// Where a looked-up answer was read.
    public struct Source: Codable, Equatable, Hashable, Sendable {
        public var name: String
        public var url: String?
        public init(name: String, url: String? = nil) { (self.name, self.url) = (name, url) }
    }
    public var text: String
    /// An answer with paragraphs or lists in it.
    public var written: Bool?
    public var sources: [Source]?
    /// Code put the pictures' addresses there, so they may be loaded. One source for each: the page it is from.
    public var pictures: Bool?
}

public struct RoutineStep: Codable, Equatable, Sendable {
    public var action: String
    public var role: String?
    public var label: String?
    public var word: Int?
}

public struct RoutinePlan: Codable, Equatable, Sendable {
    public var request: String
    public var target: String
    public var steps: [RoutineStep]
}

public struct NamedRoutine: Codable, Equatable, Sendable {
    public var name: String
    public var plan: RoutinePlan

    public init(name: String, plan: RoutinePlan) {
        self.name = name
        self.plan = plan
    }
}

/// A question of a form that Tantis has no answer for, and what the form offers.
public struct FormQuestion: Codable, Equatable, Sendable {
    public var question: String
    public var choices: [String]
    public var note: String?
    public init(question: String, choices: [String] = [], note: String? = nil) {
        self.question = question
        self.choices = choices
        self.note = note
    }
}

public struct TaskUpdated: Codable, Equatable, Sendable {
    public var routine: RoutinePlan? = nil
    public var task_id: String
    public var state: String
    public var title: String
    public var notes: [String]?
    /// "user" when the user started it (typed, spoken, re-activated); "model"
    /// for a task the model added. Memory keeps only "user" tasks.
    public var origin: String?
    /// What was done, to show for a moment; only with a finished task that acted.
    public var summary: String?
    /// True when the task ended with a question to the user: its last spoken
    /// line stays up until they answer (21 December: "The page asks you
    /// something" was gone before it was read).
    public var waits: Bool?
    /// What the form asks: each with its choices as buttons.
    public var asks: [FormQuestion]?
    public init(taskID: String, state: String, title: String, notes: [String]? = nil, origin: String? = nil) {
        self.task_id = taskID
        self.state = state
        self.title = title
        self.notes = notes
        self.origin = origin
    }

    public var startedByUser: Bool { origin == "user" }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        // Task ids may arrive as numbers (the Python task store uses ints).
        if let s = try? c.decode(String.self, forKey: .task_id) {
            task_id = s
        } else {
            task_id = String(try c.decode(Int.self, forKey: .task_id))
        }
        state = try c.decode(String.self, forKey: .state)
        title = (try? c.decode(String.self, forKey: .title)) ?? ""
        if let list = try? c.decode([String].self, forKey: .notes) {
            notes = list
        } else if let one = try? c.decode(String.self, forKey: .notes) {
            notes = [one]
        } else {
            notes = nil
        }
        origin = try? c.decode(String.self, forKey: .origin)
        summary = try c.decodeIfPresent(String.self, forKey: .summary)
        waits = try? c.decode(Bool.self, forKey: .waits)
        asks = try? c.decode([FormQuestion].self, forKey: .asks)
        routine = try? c.decode(RoutinePlan.self, forKey: .routine)
    }
}

public struct ClockReport: Codable, Equatable, Sendable {
    public var cmd_id: String
    public var obs: Double?
    public var net: Double?
    public var inf: Double?
    public var line: Double?
    public var disp: Double?
    public var app: Double?
    public var fb: Double?
}

/// Pointing at things on the screen (28 December): "where is the render button?". The brain asks for a look at one app
/// (`point.query`), answers with marks (`point.show`), and hears of the user's clicks (`point.event`).
/// All places are global points (top-left of the main display, Y down), so that they hold on every display.
public struct PointQuery: Codable, Equatable, Sendable {
    public var query_id: String
    /// The app to look at, by name or bundle id, tried in this order; absent: the app in front.
    public var names: [String]?
    /// true: the words that the app's windows show, read from a picture of them on this computer.
    public var words: Bool?
    /// true: also a picture of the front window.
    public var picture: Bool?
    /// true: only the windows and a stamp of how they look, to see whether anything changed.
    public var light: Bool?

    public init(query_id: String, names: [String]? = nil, words: Bool? = nil, picture: Bool? = nil, light: Bool? = nil) {
        self.query_id = query_id
        self.names = names
        self.words = words
        self.picture = picture
        self.light = light
    }
}

public struct PointResult: Codable, Equatable, Sendable {
    public var query_id: String
    /// The app looked at, as it calls itself; absent when none by these names runs.
    public var app: String?
    public var front: Bool
    /// Controls of its windows, in global points. `over`: under a window of another app.
    public var elements: [AXElementInfo]
    /// Items of its menu bar; `group` is the path ("Edit > Preferences"), the place that of the title in the menu bar.
    public var menus: [AXElementInfo]?
    public var words: [AXElementInfo]?
    /// Its windows on screen, front first.
    public var windows: [[Int]]?
    /// JPEG of the front window, base64, and where that stands.
    public var picture: String?
    public var picture_rect: [Int]?
    /// Changes when what the front window shows changes.
    public var stamp: String?
    /// The words were asked for and are not read yet: macOS is getting text recognition ready.
    public var warming: Bool?

    public init(queryID: String, app: String?, front: Bool, elements: [AXElementInfo], menus: [AXElementInfo]? = nil,
                words: [AXElementInfo]? = nil, windows: [[Int]]? = nil, picture: String? = nil, pictureRect: [Int]? = nil,
                stamp: String? = nil) {
        query_id = queryID
        self.app = app
        self.front = front
        self.elements = elements
        self.menus = menus
        self.words = words
        self.windows = windows
        self.picture = picture
        picture_rect = pictureRect
        self.stamp = stamp
    }
}

public struct PointMark: Codable, Equatable, Sendable {
    public var x: Int
    public var y: Int
    public var w: Int
    public var h: Int
    public var label: String?
    public init(x: Int, y: Int, w: Int, h: Int, label: String? = nil) {
        self.x = x
        self.y = y
        self.w = w
        self.h = h
        self.label = label
    }
}

public struct PointShow: Codable, Equatable, Sendable {
    public var id: String
    /// Empty: the marks go.
    public var marks: [PointMark]
    /// How long they stay; a click takes them away before that.
    public var seconds: Double?
    /// true: clicks are reported until another show without it, for showing one step after the other.
    public var watch: Bool?

    public init(id: String, marks: [PointMark], seconds: Double? = nil, watch: Bool? = nil) {
        self.id = id
        self.marks = marks
        self.seconds = seconds
        self.watch = watch
    }
}

public struct PointEvent: Codable, Equatable, Sendable {
    public var id: String
    /// "click", or "dismiss" (Esc: no further step)
    public var kind: String
    public var x: Int
    public var y: Int
    public init(id: String, kind: String, x: Int, y: Int) {
        self.id = id
        self.kind = kind
        self.x = x
        self.y = y
    }
}

/// `page.read`: load a public web page out of sight and send back its DOM (27 Dec 2026).
public struct PageRead: Codable, Equatable, Sendable {
    public var query_id: String
    public var url: String
    public init(queryID: String, url: String) {
        query_id = queryID
        self.url = url
    }
}

/// `page.result`: the final address and the trimmed HTML, or why not.
public struct PageResult: Codable, Equatable, Sendable {
    public var query_id: String
    public var url: String?
    public var html: String?
    public var error: String?
    public init(queryID: String, url: String? = nil, html: String? = nil, error: String? = nil) {
        query_id = queryID
        self.url = url
        self.html = html
        self.error = error
    }
}

/// `calendar.query`: the user's events between two moments (seconds since 1970), to say them (28 Dec 2026).
public struct CalendarQuery: Codable, Equatable, Sendable {
    public var query_id: String
    public var start: Double
    public var end: Double
    public init(queryID: String, start: Double, end: Double) {
        query_id = queryID
        self.start = start
        self.end = end
    }
}

public struct CalendarEvent: Codable, Equatable, Sendable {
    public var title: String
    public var start: Double
    public var end: Double
    public var all_day: Bool
    public init(title: String, start: Double, end: Double, allDay: Bool) {
        self.title = title
        self.start = start
        self.end = end
        all_day = allDay
    }
}

/// `calendar.result`: status "ok", "denied" (macOS does not let us) or "error".
public struct CalendarResult: Codable, Equatable, Sendable {
    public var query_id: String
    public var status: String
    public var events: [CalendarEvent]
    public init(queryID: String, status: String, events: [CalendarEvent] = []) {
        query_id = queryID
        self.status = status
        self.events = events
    }
}

public struct ErrorEvent: Codable, Equatable, Sendable {
    public var code: String
    public var message: String

    public init(code: String, message: String) {
        self.code = code
        self.message = message
    }
}

public enum Tantis {
    public static let version = "0.14.0"
    public static let clientName = "Tantis.app/\(version)"
    /// Value put in kCGEventSourceUserData on every event Tantis posts, so the
    /// listen-only tap can tell agent input from user input. Same as the Python core.
    public static let eventTag: Int64 = 0x05C7_D1FE
    public static let defaultBrainURL = "ws://127.0.0.1:8765/v1/session"
    public static let capabilities = ["ax.query", "ax.form", "ax.seen", "ax.elements", "live", "voice.out", "page.read"]
    /// Instant commands that need no model or key (src/tantis/instant.py).
    public static let instantExamples = ["scroll down", "next tab", "zoom in", "open Safari", "again"]
}
