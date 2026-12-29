import AppKit
import Combine
import TantisCore
import QuartzCore
import SwiftUI

/// State of the companion and everything around it (label pill, bubble,
/// confirmation pill, ink). Positions are Quartz global points. Advanced at
/// 60 Hz by `OverlayController`; views read `pose` and the published fields.
public final class BuddyModel: ObservableObject {
    public struct Pose: Equatable {
        public var tip: CGPoint = .zero
        public var tilt: Double = 0
        public var scale: Double = 1
        public var breath: Double = 0  // 0...1
        public var trail: [TrailDot] = []
        public var shake: CGFloat = 0
        public var time: Double = 0
    }

    public struct TrailDot: Equatable, Identifiable {
        public var id: Int
        public var point: CGPoint
        public var size: CGFloat
        public var alpha: Double
    }

    public struct Bubble: Equatable {
        public enum Style: Equatable { case transcript, say }
        public var text: String
        public var style: Style
        public var start: Double
        /// A written answer: it stays long enough to read.
        public var written = false
        /// Where a looked-up answer was read: small under it.
        public var sources: [SayEvent.Source] = []
        /// Its pictures may be loaded: only for an answer that code put together, never for a model's words.
        public var pictures = false
        /// A question to the user at the end of a task: it stays until they
        /// answer, start something else or swipe it away.
        public var waits = false
        /// How many of its words the chat box had out when the text grew (Live).
        var already = 0
        /// Characters visible at `time` (type-on 22 ms per char, capped 0.9 s).
        public func visible(at time: Double) -> Int {
            guard style == .say else { return text.count }
            let per = min(0.022, 0.9 / Double(max(1, text.count)))
            return min(text.count, max(0, Int((time - start) / per)))
        }
        public func expired(at time: Double) -> Bool {
            guard style == .say, !waits else { return false }
            if written { return time > start + min(150, max(8, 4 + 0.175 * Double(text.split(whereSeparator: \.isWhitespace).count))) }
            let typed = min(0.9, 0.022 * Double(text.count))
            let words = Double(text.split(separator: " ").count)
            return time > start + typed + 3 + 0.04 * words + Theme.Duration.slow
        }
        public func opacity(at time: Double) -> Double {
            guard style == .say, !waits else { return 1 }
            let typed = min(0.9, 0.022 * Double(text.count))
            let words = Double(text.split(separator: " ").count)
            let fadeStart = start + typed + 3 + 0.04 * words
            return time < fadeStart ? 1 : max(0, 1 - (time - fadeStart) / Theme.Duration.slow)
        }
    }

    /// Tantis's words in the chat box: one after the other, as the user's
    /// own words come in. Long answers come faster, all within `longest`.
    struct Speech {
        static let longest = 4.0
        let count: Int, pace: Double
        init(_ text: String, already: Int = 0) {
            count = text.split(whereSeparator: \.isWhitespace).count
            pace = Theme.Motion.reduce ? 0 : min(0.12, Self.longest / Double(max(1, count - already)))
            self.already = already
        }
        private let already: Int
        /// Until the last word is out.
        var seconds: Double { pace * Double(max(0, count - already - 1)) }
        /// The words out `age` seconds in; nil once that is all of them.
        func shown(after age: Double) -> Int? {
            guard pace > 0 else { return nil }
            // At most 15 steps a second: a long answer brings several words in each.
            let step = max(pace, 1 / 15)
            let n = already + Int((max(0, age) / step).rounded(.down) * step / pace + 0.001) + 1
            return n < count ? n : nil
        }
    }

    public struct Confirm: Equatable {
        public var id: String
        public var summary: String
        public var total: Double
        public var start: Double
        public var pausedFor: Double = 0
        public var hoverStart: Double?
        /// Autopilot starts when the time is up; every other question ends with no.
        public var autopilot = false
        /// May it go to a search engine? The task goes on either way.
        public var lookup = false
        public func remaining(at time: Double) -> Double {
            let paused = pausedFor + (hoverStart.map { time - $0 } ?? 0)
            return max(0, total - (time - start - paused))
        }
        /// What no answer means. Not yes long after the time was up: the Mac
        /// slept, and nobody saw the countdown.
        func answerWhenUp(at time: Double) -> Bool { autopilot && time - start - pausedFor - total < 1 }
    }

    /// A drawing on the overlay. Shapes: circle, rect (inspect), highlight,
    /// arrow (from `rect.origin` to `end`), label (a bubble next to `rect`),
    /// text. Fades out over its last `fade` seconds.
    public struct Ink: Identifiable, Equatable {
        public var id = UUID()
        public var shape: String
        public var rect: CGRect  // global points
        public var color: Color
        public var until: Double
        public var text: String?
        /// Arrow head, global points.
        public var end: CGPoint?
        /// Draw only inside these rects (the target app's windows, global
        /// points); nil draws anywhere.
        public var clip: [CGRect]?
        public var fade: Double = 0.8

        public func opacity(at t: Double) -> Double {
            guard fade > 0 else { return t < until ? 1 : 0 }
            return max(0, min(1, (until - t) / fade))
        }
    }

    /// How long Guide ink and points stay up (seconds), fading at the end.
    public static let guideInkSeconds = 6.0

    @Published public var state: BuddyState = .idle
    @Published public var labelText: String = ""
    /// Not @Published: it is set up to 60 times a second, and mostly nothing on screen reads what changed, so `advance`
    /// says it by hand (`redraws`). 28 December: the app drew its windows anew 60 times a second with nothing to show,
    /// 1.8% of a processor core, day and night.
    public private(set) var pose = Pose()
    /// The pose the views were last told about, and since when nothing has been moving.
    private var drawn = Pose()
    private var movedAt = -Double.infinity
    /// How long every step still shows after the last movement: what leaves, leaves.
    static let settles = 1.5
    @Published public var bubble: Bubble?
    @Published public var confirm: Confirm?
    /// The running task has the mouse and keyboard. The session ends it.
    @Published public var autopilot = false
    /// A Hidden Lookup runs: the task reads pages that nobody sees. The mouse and keyboard stay the user's.
    @Published public private(set) var lookup = false
    /// How often a liquid has poured into the corner box and drained out of it (ChatBoxCorner): tests count them.
    var pours = 0, drains = 0
    /// The dots on the way to a target: behind the companion, or on their own
    /// while Tantis has the mouse. Never before, when nothing may move yet.
    var showsTrail: Bool { visible || autopilot }
    /// What the brain last said a running task is doing. An error in the
    /// middle of a task gives way to it again; the brain does not repeat it.
    var running: BuddyState?
    /// What the running task is doing, in a few words ("Writing the abstract").
    /// Each time it changes the box shows these words (`tell`), which go back
    /// into the dots after `tells` seconds. A box that is already up bounces
    /// into them (`taps`), never before they are there to see. Under the pointer
    /// (`onDots`) they stay. Words just spoken stay until there is a first one.
    @Published private(set) var activity: String?
    @Published private(set) var taps = 0
    @Published private(set) var onDots = false
    /// For the demo, whose pointer is elsewhere.
    public var showsActivity = false
    private var newest: String?, activityAt = -Double.infinity
    /// The task has done something: not only said that it is working out what to do.
    private var acted = false
    /// Said before anything is done: the first at the start of every task (`BEGIN` in activity.py), the others while a
    /// video is looked for (loop.py, steps.py). They show under the pointer alone. The owner, 26 December: the box
    /// bounced twice over the spoken words, once for each of two of these.
    static let begin = "Working out what to do"
    static let notYet: Set<String> = [begin, "Working out which video it is", "Working out what to search for"]
    /// One bounce is over before the next: steps can follow each other faster than that.
    static let betweenTaps = 0.7
    /// The newest activity, since when, and since when its words are up: they wait for what the user said or was asked,
    /// but never longer than they would be up.
    private var tell: (since: Double, shown: Double?)?
    static let tells = 2.0
    /// What a finished task did. Once all its words are out the box waits,
    /// turns from navy to clear if Tantis had the mouse, and stays a little.
    @Published private(set) var finished: (text: String, start: Double, navy: Bool)?
    static let finishedWait = 0.5, finishedRest = 1.5
    static var finishedSeconds: Double { finishedWait + Water.seconds + finishedRest }
    @Published public var micLevel: Double = 0
    @Published public var ink: [Ink] = []
    /// The companion next to the pointer. When off, `ChatBox` shows the same
    /// things in the top right corner of the main screen.
    @Published public var visible = true
    /// What the user said, or has said so far while they still speak.
    @Published public private(set) var heard = ""
    /// The words of `heard` that show in the chat box: each new one comes in
    /// on its own, also when speech recognition delivers several at once.
    @Published private(set) var shownWords: [String] = []
    /// The microphone is open (talk shortcut held, or Live). The brain also
    /// says "Listening" between tasks, when nothing is being heard.
    @Published public var microphoneOpen = false {
        didSet { if oldValue, !microphoneOpen { released = true } }
    }
    /// The talk keys are down and the microphone is not open yet, since when. It never says "Listening" before it hears.
    public var microphoneOpeningSince: Double?
    /// The talk keys were let go, so the next words to come are what was asked.
    private var released = false
    /// What the user just asked, under the dots long enough to read it.
    @Published private(set) var sent: SentWords? {
        didSet { if oldValue?.inside == false, sent?.inside == true { sentCount += 1 } }
    }
    /// How often words went into the dots.
    private(set) var sentCount = 0
    @Published public private(set) var burstStart: Double?
    @Published public private(set) var ripple: (point: CGPoint, time: Double)? {
        didSet {}
    }

    public var followPointer = true
    /// Global frame of the visible pill (for click routing), set by the view.
    public var pillRect: CGRect?
    /// Global frame of the corner box in its place, also when clicks pass through it.
    var boxRect: CGRect?
    /// When the pointer was last on the box: it never goes from under it, and
    /// stays `afterPointer` seconds longer.
    var pointerOnBox: Double?
    static let afterPointer = 2.0
    /// Two fingers push the box off the screen to the right (`BoxSwipe`).
    /// Not published: only `edge` is watched.
    private(set) var swipe: BoxSwipe? {
        didSet { if edge.x != (swipe?.offset ?? 0) { edge.x = swipe?.offset ?? 0 } }
    }
    /// The box's offset alone, for the few views that move with it. A box that
    /// was swiped away keeps its own, so it stays off the screen while it is
    /// removed, and the next box gets a new one.
    private(set) var edge = EdgeOffset()
    /// The status went with the box that was swiped away. Until the next one.
    private var statusSwiped = false
    private var gesture: BoxGesture?
    /// How far the swipe has been stepped, and when the display last did it (`FrameLink`).
    private var swipeAt = 0.0, linkAt = 0.0
    /// The reply that was swiped away. Live may still be adding words to it.
    private var swiped: (text: String, at: Double)?
    public var onStop: (() -> Void)?
    public var onConfirm: ((String, Bool) -> Void)?
    /// Puts a clicked reply on the clipboard.
    var copy: (String) -> Void = { text in
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(text, forType: .string)
    }

    var flight: Flight?
    var landing: [(Double, () -> Void)] = []
    var velocity = CGPoint.zero
    var lastAdvance: Double = 0
    var lastStateChange: Double = 0
    var heardAt: Double = 0
    var heardFinal = false
    var nextWordAt: Double = 0
    var copiedAt: Double?
    var errorStart: Double?
    var stateReset: Double?
    var rawLevel: Double = 0

    public init() {
        let p = Displays.pointer
        pose.tip = CGPoint(x: p.x + Theme.Buddy.restOffset.width, y: p.y + Theme.Buddy.restOffset.height)
    }

    public static var now: Double { CACurrentMediaTime() }

    // MARK: - Commands from the session

    public func setLabel(_ label: String, detail: String? = nil) {
        let s = BuddyState(label: label)
        running = [.thinking, .working, .waiting].contains(s) ? s : nil
        if running != nil || s == .paused { finished = nil }  // the next task, or a stop
        // A label of its own ("Writing section 3 of 8") says what it does. The companion's pill stays a word.
        let own = s == .working && label != "Working" ? label : nil
        newest = running == nil ? nil : [detail, own].lazy.compactMap { $0?.trimmingCharacters(in: .whitespacesAndNewlines) }.first { !$0.isEmpty }
        stepActivity(at: Self.now)
        if s == .listening || s == .paused { endLookup() }
        set(state: s, text: s == .working ? (label.hasPrefix("Copying ") ? String(label.prefix(28)) : "Working") : (s == .idle ? "" : label))
    }

    func stepActivity(at t: Double) {
        guard newest != activity else { return }
        guard let now = newest, now != Self.begin, acted || !Self.notYet.contains(now) else {  // over, or nothing done yet
            (activity, tell, acted) = (newest, nil, false)
            return
        }
        guard !acted || t - activityAt >= Self.betweenTaps else { return }
        (activity, activityAt, acted) = (now, t, true)
        tell = visible ? nil : (t, nil)
    }

    /// The dots are there, and nothing else to read: the words can take their place.
    private func canTell(_ c: ChatBoxContent?) -> Bool {
        !visible && activity != nil && c?.busy == true && c?.reply == nil && c?.status == nil
    }

    /// `entering`: the dots have just taken the place of the spoken words, in a box that comes in with the activity in it.
    /// That is its one motion, so no bounce is added.
    private func stepTell(at t: Double, entering: Bool) {
        guard let now = tell else { return }
        if let shown = now.shown {
            // While it reads out of sight the words stay: dots after them, then the answer, was one change too many.
            if t - shown >= Self.tells, !lookup { tell = nil }
        } else if sent == nil, t - now.since >= Self.tells {  // behind a reply or a question for too long
            tell = nil
        } else if canTell(box(at: t)) {
            tell?.shown = t
            if !entering { taps += 1 }
        }
    }

    /// The user's pointer is on the box. Tantis's own passes there by chance.
    func stepHover(_ pointer: CGPoint, ours: Bool) {
        let on = showsActivity || !ours && boxRect?.insetBy(dx: -4, dy: -4).contains(pointer) == true
        if on != onDots { onDots = on }
    }

    public func set(state s: BuddyState, text: String? = nil) {
        let changed = s != state
        state = s
        statusSwiped = false
        labelText = text ?? s.word
        if changed {
            lastStateChange = Self.now
            Announcer.shared.announce("Tantis is \(labelText.isEmpty ? "idle" : labelText)")
        }
        errorStart = s == .error ? Self.now : nil
        if s == .done { burstStart = Self.now }
        if s == .paused || s == .error && labelText == Self.nothingHeard { sent = nil }
        if s == .thinking { showSent(final: heardFinal) }
        stateReset = (s == .error || s == .done) ? Self.now + 4 + chatBoxExtra : nil
        if s != .waiting, let c = confirm {
            // Never drop a pending confirmation silently: the brain is blocked
            // on the reply. Leaving the waiting state answers no.
            confirm = nil
            cancelPreview()  // the previewed line will not run
            onConfirm?(c.id, false)
        }
    }

    /// A few plain words on the pill: 40 characters at most, never cut mid-word.
    public func showError(_ text: String) { set(state: .error, text: CompanionNotice.fit(text)) }

    /// A written answer in the corner box. It goes when it has had time to be
    /// read, at the next request or with Esc, but not under the pointer.
    public func answer(_ text: String, sources: [SayEvent.Source] = [], pictures: Bool = false) {
        copiedAt = nil
        swipe = nil
        pointerOnBox = nil
        bubble = Bubble(text: text, style: .say, start: Self.now, written: true, sources: sources, pictures: pictures)
        Announcer.shared.announce(AnswerBlock.withoutPictures(text))
    }

    /// The task ended with a question to the user: its last line stays up.
    public func keepUp() {
        if bubble?.style == .say { bubble?.waits = true }
    }

    /// A task that acted on screen is done. A reply that is up says it already.
    public func finish(_ text: String) {
        guard !visible || autopilot, bubble?.style != .say else { return }
        finished = (text, Self.now, autopilot)
        Announcer.shared.announce(text)
    }

    func summary(at t: Double) -> ChatBoxContent? {
        guard let f = finished else { return nil }
        let speech = Speech(f.text), still = t - f.start - speech.seconds
        guard still < Self.finishedSeconds else { return nil }
        return ChatBoxContent(summary: f.text, shown: speech.shown(after: t - f.start), autopilot: autopilot || (f.navy && still < Self.finishedWait))
    }

    // MARK: Questions of a form

    /// Questions of a form that only the user can answer, one after the other in the corner box.
    struct Asking: Equatable {
        var questions: [FormQuestion]
        var at = 0
        var answers: [String: String] = [:]
        var now: FormQuestion { questions[at] }
    }

    /// In the corner also with the companion on: a box beside the pointer would run away from the click.
    @Published private(set) var asking: Asking? { didSet { if asking?.at != oldValue?.at || asking?.questions != oldValue?.questions { askDraft = "" } } }
    /// Typed so far, and not sent: still there when the box comes back.
    var askDraft = ""
    /// What was picked; true: only to be written down.
    var onAnswers: (([String: String], Bool) -> Void)?

    public func ask(_ questions: [FormQuestion]) {
        guard !questions.isEmpty else { return }
        bubble = nil  // the same questions, in one long text
        finished = nil
        swipe = nil
        asking = Asking(questions: questions)
        announceQuestion()
    }

    /// The answer to the question that shows. After the last one all of them go out.
    public func pick(_ answer: String) {
        let answer = answer.trimmingCharacters(in: .whitespacesAndNewlines)
        guard var a = asking, !answer.isEmpty else { return }
        a.answers[a.now.question] = answer
        guard a.at + 1 < a.questions.count else {
            asking = nil
            onAnswers?(a.answers, false)
            return
        }
        a.at += 1
        asking = a
        announceQuestion()
    }

    func askAgain() {
        guard let a = asking, a.at > 0 else { return }
        asking?.at = a.at - 1
    }

    /// "Not now": what was answered is kept.
    func putOff() {
        guard let a = asking else { return }
        asking = nil
        if !a.answers.isEmpty { onAnswers?(a.answers, true) }
    }

    /// Something else was asked for.
    func stopAsking() { if asking != nil { asking = nil } }

    private func announceQuestion() {
        guard let a = asking else { return }
        Announcer.shared.announce(([a.now.question] + a.now.choices).joined(separator: ", "), high: true)
    }

    func dismissAnswer() { if bubble?.written == true { bubble = nil; copiedAt = nil; swipe = nil } }

    /// Two fingers on the box. True when the box follows them, so nothing else should.
    func scrolled(_ s: BoxScroll) -> Bool {
        switch s.phase {
        case .began:
            gesture = BoxGesture(last: s.time)
            if let now = swipe, !now.leaving {  // caught on its way back
                gesture?.dx = now.offset
                gesture?.swiping = true
                swipe?.held = true
            }
            return false
        case .moved:
            guard swipe?.leaving != true else { return true }
            guard gesture != nil, chatBox(at: s.time)?.copyText != nil else { return false }
            gesture!.move(s)
            guard let g = gesture, g.swiping == true else { return false }
            var now = swipe ?? BoxSwipe()
            (now.offset, now.velocity, now.held) = (max(0, g.dx), g.velocity, true)
            swipe = now
            return true
        case .ended:
            if var now = swipe, now.held {
                if let g = gesture, s.time - g.last > 0.08 { now.velocity = 0 }  // they rested before they lifted
                now.release(width: boxRect?.width ?? 300)
                swipeAt = min(s.time, Self.now)  // on from here, or the first step is a jump
                swipe = now
            }
            return false
        case .momentum:
            return gesture?.swiping == true
        }
    }

    /// One frame of the display. True while the box moves by itself.
    func stepSwipe(frame t: Double) -> Bool {
        linkAt = t
        stepSwipe(to: t)
        return swipe?.held == false
    }

    private func stepSwipe(to t: Double) {
        guard var now = swipe, !now.held, t > swipeAt else { return }
        let goesOn = now.step(min(0.05, t - swipeAt))
        swipeAt = t
        if now.leaving, now.offset > (boxRect?.width ?? 300) + BoxSwipe.margin || Theme.Motion.reduce {
            swiped = bubble.map { ($0.text, t) }
            bubble = nil
            sent = nil
            copiedAt = nil
            statusSwiped = true
            edge.x = now.offset
            edge = EdgeOffset()
            swipe = nil
        } else {
            swipe = goesOn ? now : nil
        }
    }

    public func say(_ text: String) {
        let t = Self.now
        if let gone = swiped {
            if t - gone.at < 3, text.count > gone.text.count, text.hasPrefix(gone.text) { swiped = (text, t); return }
            swiped = nil
        }
        copiedAt = nil
        var new = Bubble(text: text, style: .say, start: t)
        // More of the same reply: its first words stay where they are.
        if let old = bubble, old.style == .say, text.hasPrefix(old.text) {
            let speech = Speech(old.text, already: old.already)
            new.already = speech.shown(after: t - old.start) ?? speech.count
        } else {
            swipe = nil
            pointerOnBox = nil
        }
        bubble = new
    }
    /// `final` is false while the user still speaks and more words may come.
    public func transcript(_ text: String, final: Bool = true) {
        bubble = Bubble(text: text, style: .transcript, start: Self.now)
        heard = text
        heardAt = Self.now
        heardFinal = final
        showSent(final: final)
    }

    /// After the release the words stay in the box for a moment. What the AI
    /// got may differ from what was heard so far, so the final text takes
    /// their place there.
    private func showSent(final: Bool) {
        guard released, !visible, !microphoneOpen, !heard.isEmpty, sent != nil || state == .thinking && confirm == nil else { return }
        let words = heard.split(separator: " ").map(String.init)
        if sent == nil {
            sent = SentWords(words: words, start: Self.now, final: final)
        } else {
            sent?.update(words, final: final, at: Self.now)
        }
        if final { released = false }  // the next text is not from this recording
    }

    /// A new request starts: the last one's words and reply go. A question of a form stays until it is answered, put off
    /// or something else runs (`stopAsking`). 25 December: after a spoken request the words were cleared away a few seconds
    /// later, and the question went with them while the user was about to type.
    public func clearConversation() {
        finished = nil
        bubble = nil
        copiedAt = nil
        swipe = nil
        swiped = nil
        heard = ""
        heardFinal = false
        shownWords = []
        sent = nil
        released = false
        acted = false
    }

    /// How long the user's words, and "Stopped", stay up once nothing runs.
    static let restSeconds = 4.0

    /// The chat box is away from where the user looks, so it stays a little
    /// longer than the companion's bubble.
    var chatBoxExtra: Double { inCorner ? 1 : 0 }

    /// Whether what is said stands in the corner box. A written answer always does, also with the companion shown: the
    /// bubble beside the pointer has room for four lines, and none for a picture (the overnight review, 29 December).
    var inCorner: Bool { !visible || bubble?.written == true }

    /// A picture has few words under it, and is looked at for longer than they take to read.
    static let pictureSeconds = 8.0

    /// The same for a reply, whose words also take longer to come in there.
    func replyExtra(_ b: Bubble) -> Double {
        visible && !b.written ? 0 : chatBoxExtra + (b.pictures ? Self.pictureSeconds : 0) + max(0, Speech(b.text, already: b.already).seconds - min(0.9, 0.022 * Double(b.text.count)))
    }

    /// How long "Copied" shows, also when the reply was about to go.
    static let copiedSeconds = 1.5

    /// A click on the chat box: its reply goes on the clipboard.
    func copyReply(at t: Double = BuddyModel.now) {
        guard let text = chatBox(at: t)?.copyText else { return }
        copy(text)
        copiedAt = t
    }

    /// `state`, with the brain's resting "Listening" read as idle.
    var shownState: BuddyState { state == .listening && !microphoneOpen ? .idle : state }

    /// Nothing has run and nothing was heard for `restSeconds`.
    func rested(at t: Double) -> Bool {
        (shownState == .idle || shownState == .paused) && t - max(lastStateChange, heardAt) > Self.restSeconds + chatBoxExtra
    }

    /// What the corner chat box shows, nil when it is away: only with the
    /// companion hidden, and only while there is something to say.
    func chatBox(at t: Double) -> ChatBoxContent? {
        var c = box(at: t)
        if let tell, tell.shown.map({ lookup || t - $0 < Self.tells }) ?? true, canTell(c) { c?.tells = true }
        if onDots || c?.tells == true, c?.busy == true { c?.activity = activity }
        return c
    }

    private func box(at t: Double) -> ChatBoxContent? {
        let working = [.thinking, .working, .waiting].contains(shownState)  // what was said now is looked at first
        if let asking, confirm == nil, !autopilot, !microphoneOpen, !working {
            return ChatBoxContent(written: true, ask: AskContent(question: asking.now, number: asking.at + 1, of: asking.questions.count, picked: asking.answers[asking.now.question]))
        }
        // Autopilot shows for as long as Tantis has the mouse, whatever else goes on.
        guard !visible || inCorner && confirm == nil && !microphoneOpen else {
            if let done = summary(at: t) { return done }
            return autopilot || lookup ? ChatBoxContent(busy: true, autopilot: autopilot, lookup: lookup) : nil
        }
        var c = ChatBoxContent()
        c.autopilot = autopilot
        c.lookup = lookup
        if let confirm {
            c.confirm = confirm.summary
            c.startsAutopilot = confirm.autopilot
            return c
        }
        // The user's words while they speak, and a moment longer (`sent`): after that the dots stand for them.
        let busy = [.thinking, .working, .waiting].contains(shownState)
        if microphoneOpen, !shownWords.isEmpty, !heardFinal || (!busy && t - heardAt < Self.restSeconds) {
            c.words = shownWords
            return c
        }
        if let done = summary(at: t) { return done }
        if let b = bubble, b.style == .say {
            c.reply = b.text
            c.shown = Speech(b.text, already: b.already).shown(after: t - b.start)
        }
        c.written = bubble?.written == true
        c.sources = c.written ? bubble?.sources ?? [] : []
        c.pictures = c.written && bubble?.pictures == true
        if c.written { c.lookup = false }  // the answer is what it was for, and it is read on clear glass
        let opening = microphoneOpeningSince.map { t - $0 }
        switch shownState {
        case .thinking, .working, .waiting: c.busy = true
        case .idle, .listening: if let opening, opening > Self.quickOpening { c.status = Self.openingMicrophone } else if opening == nil, shownState == .listening { c.status = labelText == Self.startingUp ? labelText : "Listening" }
        case .error: if labelText != Self.nothingHeard, !statusSwiped { c.status = labelText }
        case .paused: if !rested(at: t), !statusSwiped { c.status = labelText }
        case .done: break
        }
        if autopilot || lookup { c.busy = true }
        // What the AI got, before the dots stand for it. An answer, a question or an error does not wait.
        if let sent, !sent.inside, c.reply == nil, shownState != .error { return ChatBoxContent(words: sent.words, autopilot: autopilot, lookup: lookup, sent: true) }
        // Done in no time: the words still go into the dots.
        if sent != nil, c == ChatBoxContent() { c.busy = true }
        if c.reply != nil { c.status = nil }  // the reply says it in full
        c.copied = c.copyText != nil && copiedAt != nil
        return c == ChatBoxContent() ? nil : c
    }

    /// One more word of `heard` when its turn has come. Words recognized
    /// differently by now change where they stand.
    func stepWords(at t: Double) {
        let all = heard.split(separator: " ").map(String.init)
        var words = Array(all.prefix(shownWords.count))
        let waiting = all.count - words.count
        if waiting > 0, t >= nextWordAt {
            words.append(all[words.count])
            // An even pace that still catches up before the next words arrive.
            nextWordAt = t + min(0.12, max(0.03, 0.3 / Double(waiting)))
        }
        if words != shownWords { shownWords = words }
    }

    /// The microphone hears, but the brain that writes down the words is not there yet.
    public static let startingUp = "Listening, still starting up"

    /// It opens in less than a tenth of a second; this shows only when it takes longer.
    public static let openingMicrophone = "Wait, the microphone is starting"
    static let quickOpening = 0.25

    /// The brain's line for a recording without words. The box just goes away.
    static let nothingHeard = "No speech heard"

    /// The task has pressed its last key: the navy runs out of the glass, and
    /// the box is clear while the rest is written.
    public func endAutopilot() {
        guard autopilot else { return }
        autopilot = false
        Announcer.shared.announce("Autopilot is off. You can use the mouse and keyboard.", high: false)
    }

    /// The brain reads pages out of sight from now on.
    public func beginLookup() {
        guard !lookup else { return }
        lookup = true
        Announcer.shared.announce("Looking it up in a private page. You can keep using the mouse and keyboard. Press Escape twice or the talk keys to stop it.", high: true)
    }

    public func endLookup() {
        guard lookup else { return }
        lookup = false
        Announcer.shared.announce("Hidden Lookup is over.", high: false)
    }

    /// Stopped: that says it already.
    func dropLookup() { lookup = false }

    /// The task behind the Autopilot countdown is over or gives way, so it must not start.
    public func withdrawAutopilot() {
        guard let c = confirm, c.autopilot else { return }
        confirm = nil
        cancelPreview()
        onConfirm?(c.id, false)
    }

    /// Autopilot without a countdown starts at once; every other question waits at least a second.
    public func requestConfirm(id: String, summary: String, countdown: Double, autopilot: Bool = false, lookup: Bool = false) {
        if autopilot, countdown <= 0 {
            self.autopilot = true
            onConfirm?(id, true)
            set(state: .working)
            Announcer.shared.announce("Autopilot is on. Press Escape twice or the talk keys to stop it.", high: true)
            return
        }
        confirm = Confirm(id: id, summary: summary, total: max(1, countdown), start: Self.now, autopilot: autopilot, lookup: lookup)
        set(state: .waiting, text: "Waiting for you")
        if autopilot {
            Announcer.shared.announce("Autopilot starts in \(Int(max(1, countdown))) seconds. Press Delete to stop it.", high: true)
            return
        }
        Announcer.shared.announce("Tantis wants to \(summary.lowercased()) in \(Int(countdown)) seconds", high: true)
    }

    public func answerConfirm(_ approved: Bool) {
        guard let c = confirm else { return }
        confirm = nil
        if approved, c.autopilot { autopilot = true }
        if !approved { cancelPreview() }  // declined or timed out: the previewed line will not run
        onConfirm?(c.id, approved)
        set(state: approved || c.lookup ? .working : .idle)  // a task goes on without its lookup
    }

    /// A question a spoken yes or no can answer. Not the Autopilot one: that hands over the mouse.
    public var asksAloud: Bool { confirm.map { !$0.autopilot } ?? false }

    public func hoverConfirm(_ inside: Bool) {
        guard var c = confirm else { return }
        let t = Self.now
        if inside, c.hoverStart == nil { c.hoverStart = t }
        if !inside, let h = c.hoverStart { c.pausedFor += t - h; c.hoverStart = nil }
        confirm = c
    }

    public func setMicLevel(_ level: Double) { rawLevel = min(1, max(0, level)) }

    public func draw(_ i: Ink) {
        ink.append(i)
        if ink.count > 24 { ink.removeFirst(ink.count - 24) }
    }

    /// `clear`, and Esc: every drawing goes at once.
    public func clearInk() {
        if !ink.isEmpty { ink.removeAll() }
        holdUntil = nil
        tracePath = nil
    }

    /// While set and in the future, the companion stays where it landed
    /// instead of following the pointer (a Guide point).
    public private(set) var holdUntil: Double?

    /// Guide: fly to a target and stay there for `hold` seconds. The user's
    /// real pointer never moves: only the overlay does.
    public func point(to target: CGPoint, hold: Double = BuddyModel.guideInkSeconds) {
        fly(to: target)
        holdUntil = Self.now + hold + (flight?.duration ?? 0)
    }

    /// The current flight (or where it parked) is a gate preview: nothing was
    /// clicked, so it lands with no ripple and `cancelPreview` takes it back.
    public private(set) var previewing = false
    /// Whether the current flight ends with a click ripple.
    var flightRipples = true

    /// The gate is deciding a line that acts at `target`: fly there now, as
    /// feedback only. No ripple on landing; the line itself, if it comes,
    /// flies again with the normal `fly(to:)`.
    public func preview(to target: CGPoint) {
        fly(to: target)
        flightRipples = false
        previewing = true
    }

    /// The previewed line will not run (blocked, declined, timed out, stopped,
    /// or dropped by the brain): end the flight and go back to the pointer,
    /// instead of staying parked on a target nothing acts on. No ripple.
    public func cancelPreview(pointer: CGPoint = Displays.pointer) {
        guard previewing else { return }
        previewing = false
        holdUntil = nil
        let home = CGPoint(x: pointer.x + Theme.Buddy.restOffset.width, y: pointer.y + Theme.Buddy.restOffset.height)
        var p = pose
        p.trail = []
        p.tilt = 0
        p.scale = 1
        if Theme.Motion.reduce {
            p.tip = home
            flight = nil
        } else {
            flight = Flight.plan(from: p.tip, to: home, at: Self.now)
        }
        objectWillChange.send()
        pose = p
        flightRipples = false
    }

    /// Fly the tip to a global point; `then` runs 50 ms after landing (the click).
    public func fly(to target: CGPoint, then: (() -> Void)? = nil) {
        let t = Self.now
        holdUntil = nil
        previewing = false
        flightRipples = true
        if Theme.Motion.reduce {
            objectWillChange.send()
            pose.tip = target
            flight = nil
            if let then { landing.append((t + 0.15, then)) }
            return
        }
        flight = Flight.plan(from: pose.tip, to: target, at: t)
        if let then, let f = flight { landing.append((f.startTime + f.duration + 0.05, then)) }
    }

    /// Ink: fly to the start of `points`, then move along them for `duration`
    /// seconds, like a hand holding the pen. Returns when the ink starts
    /// (seconds from now). Reduce Motion: no flight, no trace, 0.
    @discardableResult
    public func trace(_ points: [CGPoint], duration: Double) -> Double {
        guard let first = points.first, !Theme.Motion.reduce else { return 0 }
        fly(to: first)
        let t = Self.now
        let begin = (flight.map { $0.startTime + $0.duration } ?? t) + 0.05
        tracePath = (points, begin, duration)
        holdUntil = begin + duration + 1.5
        return begin - t
    }

    var tracePath: (points: [CGPoint], start: Double, duration: Double)?

    /// Async variant for the executor: returns once the Drop has landed.
    public func flyAndLand(to target: CGPoint) async {
        await withCheckedContinuation { (c: CheckedContinuation<Void, Never>) in
            DispatchQueue.main.async { self.fly(to: target) { c.resume() } }
        }
    }

    public func clickRipple(at p: CGPoint) { ripple = (p, Self.now) }

    // MARK: - Frame step

    public func advance(pointer: CGPoint, now t: Double = BuddyModel.now) {
        let dt = lastAdvance == 0 ? 1.0 / 60 : min(0.05, t - lastAdvance)
        lastAdvance = t
        var p = pose
        p.time = t
        // mic level: 40 ms attack, 180 ms release
        let tau = rawLevel > micLevel ? 0.04 : 0.18
        let lv = micLevel + (rawLevel - micLevel) * (1 - exp(-dt / tau))
        if abs(lv - micLevel) > 0.002 { micLevel = lv }

        if let tr = tracePath, t >= tr.start, flight.map({ $0.finished(at: t) }) ?? true {
            flight = nil  // landed on the pen's start
            let done = t >= tr.start + tr.duration
            p.tip = (done ? tr.points.last : Polyline.point(tr.points, at: (t - tr.start) / max(tr.duration, 0.01))) ?? p.tip
            p.trail = []
            p.tilt = 0
            p.scale = 1
            if done { tracePath = nil }
        } else if let f = flight {
            let pz = f.pose(at: t)
            p.tip = pz.point
            p.tilt = pz.tilt
            p.scale = pz.scale
            p.trail = f.trail(at: t).enumerated().map { TrailDot(id: $0.offset, point: $0.element.0, size: $0.element.1, alpha: $0.element.2) }
            if f.finished(at: t) {
                flight = nil
                p.trail = []
                p.tilt = 0
                p.scale = 1
                if flightRipples { clickRipple(at: f.end) }
            }
        } else if followPointer && state != .working && state != .waiting && !(holdUntil.map { t < $0 } ?? false) {
            // Critically-damped-ish spring toward pointer + rest offset.
            let target = CGPoint(x: pointer.x + Theme.Buddy.restOffset.width, y: pointer.y + Theme.Buddy.restOffset.height)
            let k = 120.0, damp = 2 * sqrt(k) * 0.72
            let ax = k * (target.x - p.tip.x) - damp * velocity.x
            let ay = k * (target.y - p.tip.y) - damp * velocity.y
            velocity = CGPoint(x: velocity.x + ax * dt, y: velocity.y + ay * dt)
            p.tip = CGPoint(x: p.tip.x + velocity.x * dt, y: p.tip.y + velocity.y * dt)
            p.trail = []
            // A spring never quite arrives: the last twentieth of a point is taken at once, so that it can rest.
            if hypot(target.x - p.tip.x, target.y - p.tip.y) < 0.05, hypot(velocity.x, velocity.y) < 1 { (p.tip, velocity) = (target, .zero) }
        }
        stepActivity(at: t)
        stepHover(pointer, ours: OwnWindows.pointerIsOurs(pointer))
        // landing callbacks
        if !landing.isEmpty {
            let due = landing.filter { $0.0 <= t }
            landing.removeAll { $0.0 <= t }
            due.forEach { $0.1() }
        }
        // idle breathing 2 s after the last state change
        if !Theme.Motion.reduce, flight == nil, t - lastStateChange > 2 {
            // In steps of a thirtieth, a twentieth of a point: a picture for every step, not for every frame.
            p.breath = ((1 - cos(2 * .pi * (t - lastStateChange - 2) / Theme.Buddy.breathPeriod)) * 15).rounded() / 30
        } else {
            p.breath = 0
        }
        // error shake: 3 cycles, 6 pt, 0.4 s
        if let e = errorStart, t - e < 0.4, !Theme.Motion.reduce {
            p.shake = 6 * sin((t - e) / 0.4 * 3 * 2 * .pi) * (1 - (t - e) / 0.4)
        } else {
            p.shake = 0
        }
        if let r = stateReset, t > r { stateReset = nil; set(state: running ?? .idle, text: running == nil ? "" : nil) }
        if t - linkAt > 0.05 { stepSwipe(to: t) }  // else the display does it
        if inCorner, boxRect?.contains(pointer) == true {
            pointerOnBox = t
            // What a task did waits too, once it has its last look.
            if let f = finished, t - f.start - Speech(f.text).seconds > Self.finishedWait + Water.seconds { finished?.start += dt }
        }
        if let b = bubble, b.expired(at: t - replyExtra(b)), swipe == nil, t >= (pointerOnBox ?? -.infinity) + Self.afterPointer,
           t > (copiedAt ?? 0) + Self.copiedSeconds { bubble = nil; copiedAt = nil }
        stepWords(at: t)
        // Something else took the place of the words: they do not go into dots any more. Unseen, they still did, and the
        // message or answer that was already up came in a second time (26 December).
        if let now = sent, !now.inside, box(at: t)?.sent != true { sent = nil }
        let turns = sentCount
        // While the task runs and has not done anything yet, what was asked stays.
        let hold = !acted && [.thinking, .working, .waiting].contains(shownState)
        if let was = sent, was.stepped(to: t, hold: hold) != was { sent = was.stepped(to: t, hold: hold) }
        stepTell(at: t, entering: sentCount != turns)
        if finished != nil, summary(at: t) == nil { finished = nil }
        if !heard.isEmpty, bubble?.style != .say, rested(at: t) { clearConversation() }
        if let c = confirm, c.remaining(at: t) <= 0 { answerConfirm(c.answerWhenUp(at: t)) }
        if ink.contains(where: { $0.until < t }) { ink.removeAll { $0.until < t } }
        if let h = holdUntil, t >= h { holdUntil = nil; velocity = .zero }
        if let r = ripple, t - r.time > 0.6 { ripple = nil }
        if let b = burstStart, t - b > 0.7 { burstStart = nil }
        if redraws(p, at: t) { objectWillChange.send() }
        pose = p
    }

    /// Whether the views would draw something else for this step. While anything with a clock of its own is up, they would;
    /// else only the companion itself can change, and hidden it cannot be seen to.
    private func redraws(_ p: Pose, at t: Double) -> Bool {
        if flight != nil || tracePath != nil || !landing.isEmpty || ripple != nil || burstStart != nil || confirm != nil || bubble != nil
            || !ink.isEmpty || visible && state != .idle || chatBox(at: t) != nil { movedAt = t }
        var same = p
        same.time = drawn.time
        guard t - movedAt < Self.settles || visible && same != drawn else { return false }
        drawn = p
        return true
    }
}

/// VoiceOver announcements, throttled to one per 1.5 s (high priority skips the throttle).
public final class Announcer {
    public static let shared = Announcer()
    var last: Double = 0
    public func announce(_ text: String, high: Bool = false) {
        let t = CACurrentMediaTime()
        guard high || t - last > 1.5 else { return }
        last = t
        let priority: NSAccessibilityPriorityLevel = high ? .high : .medium
        NSAccessibility.post(element: NSApp as Any, notification: .announcementRequested,
                             userInfo: [.announcement: text, .priority: priority.rawValue])
    }
}
