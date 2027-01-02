import Combine
import TantisClient
import TantisCore
import SwiftUI

typealias P = Theme.Palette
typealias T = Theme.Typography

/// The logo, drawn by the same code as the app icon (Logo.swift).
struct DropMark: View {
    var size: CGFloat = 16
    var body: some View {
        Image(nsImage: Logo.image(size: size))
            .accessibilityHidden(true)
    }
}

/// A slider in the app's style.
struct StyledSlider: View {
    @Binding var value: Double
    var range: ClosedRange<Double> = 0...1
    var step: Double = 0
    /// A mark at every step.
    var marks = false
    @Environment(\.isEnabled) private var enabled

    var body: some View {
        GeometryReader { g in
            let knob: CGFloat = 16, room = max(1, g.size.width - knob), at = (value - range.lowerBound) / (range.upperBound - range.lowerBound)
            ZStack(alignment: .leading) {
                Capsule().fill(P.ink.opacity(0.14)).frame(height: 6)
                Capsule().fill(P.canopy).frame(width: knob / 2 + room * at, height: 6)
                if marks, step > 0 {
                    ForEach(0...Int(((range.upperBound - range.lowerBound) / step).rounded()), id: \.self) { i in
                        let x = CGFloat(i) * step / (range.upperBound - range.lowerBound)
                        Circle().fill(x <= at ? Color.white.opacity(0.8) : P.ink3).frame(width: 3, height: 3).offset(x: knob / 2 - 1.5 + room * x)
                    }
                }
                Circle().fill(.white).overlay(Circle().stroke(P.hairlineStrong, lineWidth: 0.5)).shadow(color: .black.opacity(0.2), radius: 1, y: 0.5)
                    .frame(width: knob, height: knob).offset(x: room * at)
            }
            .frame(maxHeight: .infinity)
            .contentShape(Rectangle())
            .gesture(DragGesture(minimumDistance: 0).onChanged { set(range.lowerBound + Double(($0.location.x - knob / 2) / room) * (range.upperBound - range.lowerBound)) })
        }
        .frame(height: 20)
        .opacity(enabled ? 1 : 0.45)
        .focusable()
        .onMoveCommand { way in
            let by = step > 0 ? step : (range.upperBound - range.lowerBound) / 10
            if way == .left || way == .down { set(value - by) } else { set(value + by) }
        }
        .accessibilityRepresentation { Slider(value: $value, in: range, step: step > 0 ? step : 0.05) }
    }

    private func set(_ v: Double) {
        let snapped = step > 0 ? range.lowerBound + ((v - range.lowerBound) / step).rounded() * step : v
        let new = min(max(snapped, range.lowerBound), range.upperBound)
        if new != value { value = new }
    }
}

struct Keycap: View {
    let text: String
    var lit = false
    var body: some View {
        Text(text)
            .font(T.mono)
            .foregroundStyle(P.ink2)
            .padding(.horizontal, 6)
            .frame(height: 20)
            .background(RoundedRectangle(cornerRadius: 5).fill(P.surface))
            .overlay(RoundedRectangle(cornerRadius: 5).stroke(lit ? P.canopy : P.hairlineStrong, lineWidth: lit ? 1.5 : 0.5))
    }
}

/// Dry-run | Background | Drive | Guide, styled like the mock (white selected segment on a sunken track).
struct ModeSegments: View {
    @Binding var mode: InputMode
    var driveAllowed: Bool
    var body: some View {
        HStack(spacing: 2) {
            ForEach(InputMode.allCases, id: \.self) { m in
                let disabled = m == .drive && !driveAllowed
                Button { if !disabled { mode = m } } label: {
                    Text(m.title)
                        .font(.system(size: 12, weight: mode == m ? .semibold : .regular))
                        .foregroundStyle(disabled ? P.ink3 : P.ink)
                        .frame(maxWidth: .infinity)
                        .frame(height: 24)
                        .background {
                            if mode == m {
                                RoundedRectangle(cornerRadius: Theme.Radius.segment).fill(P.surface)
                                    .shadow(color: .black.opacity(0.08), radius: 1.5, y: 1)
                            }
                        }
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .help(disabled ? "Turn on Allow Drive mode in Settings first" : m.note)
                .accessibilityLabel(m.title)
                .accessibilityAddTraits(mode == m ? .isSelected : [])
            }
        }
        .padding(2)
        .background(RoundedRectangle(cornerRadius: 9).fill(P.surfaceSunken))
        .animation(Theme.Motion.snappy, value: mode)
    }
}

extension InputMode {
    var title: String {
        switch self {
        case .dryRun: return "Dry-run"
        case .background: return "Background"
        case .drive: return "Drive"
        case .guide: return "Guide"
        }
    }
    var note: String {
        switch self {
        case .dryRun: return "Shows what it would do. Nothing is clicked."
        case .background: return "Acts in your apps while you keep working. Your pointer stays put."
        case .drive: return "Uses your mouse and keyboard on Autopilot. Press Esc twice or the talk keys to stop."
        case .guide: return "Explains, points and draws. You do the clicking; it never acts."
        }
    }
}

/// Draws a small part of a view again at a steady pace, such as a clock. Put it around that part
/// and nothing that scrolls. A plain timer: a `TimelineView` around the card of the running task
/// drew it again without end on macOS 26, and the app hung while the popover was open.
struct Ticking<Content: View>: View {
    @ViewState private var now = Date()
    @ViewState private var timer: Publishers.Autoconnect<Timer.TimerPublisher>
    private let content: (Date) -> Content

    init(every seconds: Double, @ViewBuilder content: @escaping (Date) -> Content) {
        _timer = ViewState(initialValue: Timer.publish(every: seconds, on: .main, in: .common).autoconnect())
        self.content = content
    }

    var body: some View { content(now).onReceive(timer) { now = $0 } }
}

/// 16 pt status glyph for a step or task.
/// Solid, with a white mark, so it shows on any window colour; the other way
/// round in a selected row, which is blue itself.
struct StepGlyph: View {
    let status: Step.Status
    var time: Double = 0
    @Environment(\.backgroundProminence) private var prominence
    private func mark(_ name: String, _ color: Color) -> some View {
        let selected = prominence == .increased
        return ZStack {
            Circle().fill(selected ? .white : color)
            Image(systemName: name).font(.system(size: 8.5, weight: .heavy)).foregroundStyle(selected ? color : .white)
        }
    }
    var body: some View {
        ZStack {
            switch status {
            case .done:
                mark("checkmark", P.canopyDeep)
            case .active:
                Circle().fill(prominence == .increased ? .white : P.canopyDeep)
                Circle().fill(prominence == .increased ? P.canopyDeep : .white).frame(width: 6, height: 6)
                    .opacity(Theme.Motion.reduce ? 1 : 0.5 + 0.5 * cos(time * 4))
            case .waiting:
                Circle().stroke(P.hold, lineWidth: 2).padding(2)
            case .todo:
                Circle().stroke(P.ink3, lineWidth: 1).padding(1.5)
            case .failed:
                mark("xmark", P.failed)
            }
        }
        .frame(width: 16, height: 16)
        .accessibilityHidden(true)
    }
}

struct SectionHeader: View {
    let text: String
    var trailing: AnyView? = nil
    var body: some View {
        HStack {
            Text(text).font(T.caption).foregroundStyle(P.ink2)
            Spacer()
            trailing
        }
    }
}

struct PrimaryButton: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 12.5, weight: .semibold))
            .foregroundStyle(.white)
            .padding(.horizontal, 12)
            .frame(height: 28)
            .background(RoundedRectangle(cornerRadius: Theme.Radius.button)
                .fill(LinearGradient(colors: [P.canopyHi, configuration.isPressed ? P.canopyDeep : P.canopy], startPoint: .top, endPoint: .bottom)))
            .shadow(color: P.canopy.opacity(0.35), radius: 4, y: 2)
    }
}

struct SecondaryButton: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 12.5, weight: .medium))
            .foregroundStyle(P.ink)
            .padding(.horizontal, 12)
            .frame(height: 28)
            .background(RoundedRectangle(cornerRadius: Theme.Radius.button).fill(P.surface))
            .overlay(RoundedRectangle(cornerRadius: Theme.Radius.button).stroke(P.hairlineStrong, lineWidth: 0.5))
            .opacity(configuration.isPressed ? 0.7 : 1)
    }
}

struct LinkButton: ButtonStyle {
    var color: Color = P.ink2
    func makeBody(configuration: Configuration) -> some View {
        configuration.label.font(T.callout).foregroundStyle(color).opacity(configuration.isPressed ? 0.6 : 1)
    }
}

/// Switch tinted Canopy in every window state (the system switch greys out
/// in inactive windows, which reads as "off").
struct CanopySwitch: ToggleStyle {
    func makeBody(configuration: Configuration) -> some View {
        HStack {
            configuration.label
            Spacer()
            Button { configuration.isOn.toggle() } label: {
                ZStack(alignment: configuration.isOn ? .trailing : .leading) {
                    Capsule().fill(configuration.isOn ? P.canopy : P.ink.opacity(0.12)).frame(width: 32, height: 19)
                    Circle().fill(.white).shadow(color: .black.opacity(0.2), radius: 1, y: 0.5).frame(width: 17, height: 17).padding(1)
                }
                .animation(Theme.Motion.snappy, value: configuration.isOn)
            }
            .buttonStyle(.plain)
        }
        .accessibilityRepresentation {
            Toggle(isOn: configuration.$isOn) { configuration.label }
                .toggleStyle(.switch)
        }
    }
}

struct FormHeader: View {
    let text: String
    init(_ text: String) { self.text = text }
    var body: some View { Text(text).font(T.caption).foregroundStyle(P.ink3) }
}

func formatDuration(_ s: Double) -> String {
    if s < 10 { return String(format: "%.1f s", s) }
    if s < 60 { return String(format: "%.0f s", s) }
    if s < 3600 { return String(format: "%.0f min", s / 60) }
    return String(format: "%.0f h", s / 3600)
}
