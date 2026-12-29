import AppKit
import TantisCore
import ScreenCaptureKit
import SwiftUI

/// The blur in the bubble, drawn by the system in the same frame as what is
/// under it, so it never trails. The system's own is strong and tinted; here it
/// is light and clear. What a later macOS builds differently stays as it comes.
struct SoftBlur: NSViewRepresentable {
    /// In points.
    static let radius = 4.0
    /// Under an answer to read: lines of a page behind it become an even tone (28 December: on a light page their smeared
    /// letters stood between the answer's own).
    static let calm = 16.0
    var radius = Self.radius

    func makeNSView(context: Context) -> NSVisualEffectView {
        let v = Soft()
        v.radius = radius
        v.blendingMode = .behindWindow
        v.state = .active
        v.material = .underWindowBackground
        return v
    }
    func updateNSView(_ v: NSVisualEffectView, context: Context) {
        guard let v = v as? Soft, v.radius != radius else { return }
        v.radius = radius
        v.soften()
    }

    final class Soft: NSVisualEffectView {
        var radius = SoftBlur.radius
        override func updateLayer() {
            super.updateLayer()
            soften()
        }
        override func layout() {
            super.layout()
            soften()
        }
        override func hitTest(_ point: NSPoint) -> NSView? { nil }

        func soften() {
            // By their kind: their names are not the same in light and dark.
            func live(_ l: CALayer) -> Bool { String(describing: type(of: l)) == "CABackdropLayer" }
            guard let parts = layer?.sublayers?.compactMap(\.sublayers).first(where: { $0.contains(where: live) }),
                  let backdrop = parts.first(where: live),
                  let blur = (backdrop.filters ?? []).compactMap({ $0 as? NSObject }).first(where: { ($0.value(forKey: "name") as? String)?.hasPrefix("gaussianBlur") == true }),
                  let soft = blur.copy() as? NSObject else { return }
            CATransaction.begin()
            CATransaction.setDisableActions(true)
            soft.setValue(radius, forKey: "inputRadius")
            backdrop.filters = [soft]
            backdrop.setValue(1, forKey: "scale")  // a light blur shows a coarse picture
            for tint in parts where tint !== backdrop { tint.isHidden = true }
            CATransaction.commit()
        }
    }
}

/// What is under the chat box, as far as its words care.
struct Under: Equatable {
    /// Dark on the whole.
    var dark: Bool
    /// Both dark and light: no one colour reads everywhere.
    var mixed = false
    /// Where it is dark, for a short label; nil when it is all the same there.
    var patches: DarkPatches?

    /// `share` of the other colour under the box (`UnderBubble.split`). It
    /// takes less to stay mixed than to become it, so the tint does not flicker.
    static func mixed(_ share: Double, before: Bool) -> Bool { share > (before ? 0.02 : 0.05) }

    /// Whether the words are light. A long text over both takes the system's
    /// look, and the bubble a tint to go with it (`BubbleTint`).
    static func lightWords(_ under: Under?, short: Bool, scheme: ColorScheme) -> Bool {
        guard let under, short || !under.mixed else { return scheme == .dark }
        return under.dark
    }
}

/// The colour in the bubble behind a long text over both dark and light. Still
/// a bubble: what is under it shows through, the same all over.
struct BubbleTint: View {
    let dark: Bool
    var depth = 0.45
    /// The words take their colour at once, so the tint has to be quick: until
    /// it is there they lie on their own colour.
    static func fade(_ on: Bool) -> Animation { .easeOut(duration: on ? 0.1 : 0.25) }

    var body: some View { Rectangle().fill((dark ? Color.black : .white).opacity(depth)) }
}

/// Where it is dark under a short label: a picture of the box's top right
/// corner, one pixel a point, opaque where the words have to be light. Always
/// one or the other, so words on a grey are never grey.
struct DarkPatches: Equatable {
    /// The largest short label, in points: whole pixels of `UnderBubble.scale`.
    static let size = CGSize(width: 340, height: 96)
    static let cell = Int(1 / UnderBubble.scale)
    static let columns = Int(size.width) / cell, rows = Int(size.height) / cell

    let alpha: [UInt8]
    let image: CGImage
    static func == (a: Self, b: Self) -> Bool { a.alpha == b.alpha }

    /// The brightness of that corner, softened over about a word (5 by 5
    /// cells, 20 points), so small print under the box never turns part of a
    /// letter. `right`: the
    /// picture's own width; `width` may be padded.
    static func brightness(_ p: Data, width: Int, right: Int) -> [Float]? {
        guard right >= columns, width >= right, p.count >= 4 * width * rows else { return nil }
        var raw = [Float](repeating: 0, count: columns * rows), soft = raw
        p.withUnsafeBytes { p in
            for y in 0..<rows {
                for x in 0..<columns {
                    let i = 4 * (y * width + right - columns + x)
                    raw[y * columns + x] = (0.07 * Float(p[i]) + 0.72 * Float(p[i + 1]) + 0.21 * Float(p[i + 2])) / 255
                }
            }
        }
        for y in 0..<rows {
            for x in 0..<columns {
                var sum: Float = 0, n: Float = 0
                for v in max(0, y - 2)...min(rows - 1, y + 2) {
                    for u in max(0, x - 2)...min(columns - 1, x + 2) { sum += raw[v * columns + u]; n += 1 }
                }
                soft[y * columns + x] = sum / n
            }
        }
        return soft
    }

    /// Which cells are dark. One near the middle stays as it was (`before`), so
    /// the words do not flicker.
    static func dark(_ light: [Float], before: [Bool]?) -> [Bool] {
        light.indices.map { light[$0] < (before?[$0] == true ? 0.55 : 0.5) }
    }

    /// nil when all of it is dark or all of it is light.
    init?(_ light: [Float], dark: [Bool]) {
        guard dark.contains(true), dark.contains(false) else { return nil }
        // Clear of the middle on its own side, so only a real edge is in between.
        let lift = light.indices.map { dark[$0] ? min(light[$0], 0.42) : max(light[$0], 0.58) }
        let (w, h, c) = (Int(Self.size.width), Int(Self.size.height), Self.cell)
        func cells(_ i: Int, _ n: Int) -> (Int, Int, Float) {
            let at = (Float(i) + 0.5) / Float(c) - 0.5, low = Int(at.rounded(.down))
            return (max(0, low), min(n - 1, low + 1), at - Float(low))
        }
        let across = (0..<w).map { cells($0, Self.columns) }
        var alpha = [UInt8](repeating: 0, count: w * h)
        for y in 0..<h {
            let (top, bottom, v) = cells(y, Self.rows)
            for x in 0..<w {
                let (left, right, u) = across[x]
                let a = lift[top * Self.columns + left] * (1 - u) + lift[top * Self.columns + right] * u
                let b = lift[bottom * Self.columns + left] * (1 - u) + lift[bottom * Self.columns + right] * u
                alpha[y * w + x] = UInt8(255 * min(1, max(0, 0.5 + (0.5 - (a * (1 - v) + b * v)) / 0.14)))
            }
        }
        let pixels = Data(alpha.flatMap { [$0, $0, $0, $0] })
        guard let from = CGDataProvider(data: pixels as CFData),
              let image = CGImage(width: w, height: h, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: 4 * w, space: CGColorSpaceCreateDeviceRGB(),
                                  bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue), provider: from,
                                  decode: nil, shouldInterpolate: true, intent: .defaultIntent) else { return nil }
        self.alpha = alpha
        self.image = image
    }
}

/// The part of a short label that lies on the dark (`light` words), or the rest.
struct PatchMask: View {
    let patches: DarkPatches?
    let light: Bool

    var body: some View {
        if light {
            Color.clear.overlay(alignment: .topTrailing) { picture }
        } else {
            Color.black.overlay(alignment: .topTrailing) { picture.blendMode(.destinationOut) }.compositingGroup()
        }
    }

    @ViewBuilder var picture: some View {
        if let patches {
            Image(decorative: patches.image, scale: 1).frame(width: DarkPatches.size.width, height: DarkPatches.size.height)
        }
    }
}

/// What is under the chat box, so its words can stand out from it. Looks at a
/// tiny picture of that corner a few times a second while the box is up. The
/// picture is never shown and goes nowhere: not to the brain, a model or a file.
final class UnderBubble: NSObject, ObservableObject, SCStreamOutput, @unchecked Sendable {
    /// The largest box, in points.
    static let patch = CGSize(width: 420, height: 480)
    static let scale: CGFloat = 0.25
    /// Where the patch lies in a box of this size.
    static func frame(in size: CGSize) -> CGRect {
        CGRect(origin: CGPoint(x: size.width - patch.width, y: 0), size: patch)
    }

    /// nil until it is known.
    @Published private(set) var now: Under?
    private var stream: SCStream?
    private var run = 0  // main thread; a start that comes back late belongs to an older run
    private let queue = DispatchQueue(label: "tantis.underbubble")
    // On `queue`:
    private var box = CGSize(width: 120, height: 40), was: Under?, cells: [Bool]?, last: (bytes: Data, width: Int)?
    private var content: (display: SCDisplay, own: [SCWindow])?

    /// The size of the box, to look at the brightness right under it.
    func fit(_ size: CGSize) { queue.async { self.box = size; self.look() } }

    /// Looking up the screen takes the longest, so it is done beforehand.
    @MainActor func prepare() async {
        guard content == nil, Self.allowed, let all = try? await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: false),
              let display = all.displays.first(where: { $0.displayID == CGMainDisplayID() }) else { return }
        // Without the overlay itself.
        content = (display, all.windows.filter {
            $0.owningApplication?.processID == getpid() && $0.windowLayer >= Int(CGWindowLevelForKey(.screenSaverWindow))
        })
    }

    /// Never asks for the permission: without it the words go by the system's look.
    static var allowed: Bool {
        CGPreflightScreenCaptureAccess() && !Theme.Accessibility.reduceTransparency && !Theme.Accessibility.increaseContrast
    }

    @MainActor func start(inset: CGSize) {
        guard stream == nil, Self.allowed else { return }
        run += 1
        let mine = run
        Task { @MainActor in
            await prepare()
            guard let (display, own) = content else { return }
            let c = SCStreamConfiguration()
            c.sourceRect = CGRect(x: CGFloat(display.width) - inset.width - Self.patch.width, y: inset.height, width: Self.patch.width, height: Self.patch.height)
            c.width = Int(Self.patch.width * Self.scale)
            c.height = Int(Self.patch.height * Self.scale)
            c.minimumFrameInterval = CMTime(value: 1, timescale: 10)
            c.pixelFormat = kCVPixelFormatType_32BGRA
            c.showsCursor = false
            let s = SCStream(filter: SCContentFilter(display: display, excludingWindows: own), configuration: c, delegate: nil)
            guard mine == run, (try? s.addStreamOutput(self, type: .screen, sampleHandlerQueue: queue)) != nil else { return }
            stream = s
            do { try await s.startCapture() } catch { if stream === s { stream = nil } }
            if mine != run { try? await s.stopCapture() }
        }
    }

    @MainActor func stop() {
        run += 1
        let s = stream
        stream = nil
        now = nil
        content = nil
        queue.async { self.was = nil; self.cells = nil; self.last = nil }
        Task { try? await s?.stopCapture() }
    }

    /// Brightness under the box as the eye sees it, 0 to 1, from every second
    /// pixel (blue, green, red, unused).
    static func light(_ p: Data, width: Int, under patch: CGRect, box: CGSize, scale: CGFloat) -> Double {
        let x0 = max(0, Int(-patch.minX * scale)), y0 = max(0, Int(-patch.minY * scale))
        let x1 = min(width, x0 + max(1, Int(box.width * scale))), y1 = min(p.count / 4 / width, y0 + max(1, Int(box.height * scale)))
        var sum = 0.0, n = 0.0
        p.withUnsafeBytes { p in
            for y in stride(from: y0, to: y1, by: 2) {
                for x in stride(from: x0, to: x1, by: 2) {
                    let i = 4 * (y * width + x)
                    sum += 0.07 * Double(p[i]) + 0.72 * Double(p[i + 1]) + 0.21 * Double(p[i + 2])
                    n += 1
                }
            }
        }
        return n > 0 ? sum / n / 255 : 0
    }

    /// How much of what is under the box is on the other side of the middle
    /// than most of it: 0 all alike, 0.5 half and half.
    static func split(_ p: Data, width: Int, under patch: CGRect, box: CGSize, scale: CGFloat) -> Double {
        let x0 = max(0, Int(-patch.minX * scale)), y0 = max(0, Int(-patch.minY * scale))
        let x1 = min(width, x0 + max(1, Int(box.width * scale))), y1 = min(p.count / 4 / width, y0 + max(1, Int(box.height * scale)))
        var dark = 0.0, n = 0.0
        p.withUnsafeBytes { p in
            for y in stride(from: y0, to: y1, by: 2) {
                for x in stride(from: x0, to: x1, by: 2) {
                    let i = 4 * (y * width + x)
                    if 0.07 * Double(p[i]) + 0.72 * Double(p[i + 1]) + 0.21 * Double(p[i + 2]) < 127.5 { dark += 1 }
                    n += 1
                }
            }
        }
        return n > 0 ? min(dark, n - dark) / n : 0
    }

    func stream(_ s: SCStream, didOutputSampleBuffer buffer: CMSampleBuffer, of type: SCStreamOutputType) {
        guard type == .screen, let pixels = buffer.imageBuffer else { return }
        CVPixelBufferLockBaseAddress(pixels, .readOnly)
        defer { CVPixelBufferUnlockBaseAddress(pixels, .readOnly) }
        guard let base = CVPixelBufferGetBaseAddress(pixels) else { return }
        let row = CVPixelBufferGetBytesPerRow(pixels)
        last = (Data(bytes: base, count: row * CVPixelBufferGetHeight(pixels)), row / 4)
        look()
    }

    private func look() {
        guard let last else { return }
        let patch = Self.frame(in: box)
        // Between the two it stays as it was, so the words do not flicker.
        let light = Self.light(last.bytes, width: last.width, under: patch, box: box, scale: Self.scale)
        var now = Under(dark: light < (was?.dark == true ? 0.6 : 0.5))
        now.mixed = Under.mixed(Self.split(last.bytes, width: last.width, under: patch, box: box, scale: Self.scale), before: was?.mixed == true)
        if let light = DarkPatches.brightness(last.bytes, width: last.width, right: Int(Self.patch.width * Self.scale)) {
            let dark = DarkPatches.dark(light, before: cells)
            cells = dark
            now.patches = DarkPatches(light, dark: dark)
        }
        guard now != was else { return }
        was = now
        DispatchQueue.main.async { if self.stream != nil { self.now = now } }
    }
}

/// The edge of the glass labels on screen: a thin line of light, and where the
/// light from the upper left leaves it again, a trace of colour.
struct Film<S: InsettableShape>: View {
    let shape: S
    /// The soft coloured line too.
    var glow = true
    @Environment(\.colorScheme) var scheme

    static var colors: [Gradient.Stop] {
        [.init(color: .clear, location: 0.55), .init(color: Color(red: 0.5, green: 0.85, blue: 1), location: 0.72),
         .init(color: Color(red: 0.7, green: 0.65, blue: 1), location: 0.86), .init(color: Color(red: 1, green: 0.65, blue: 0.85), location: 1)]
    }

    var body: some View {
        ZStack { line }
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }

    @ViewBuilder var line: some View {
        if glow {
            shape.strokeBorder(LinearGradient(stops: Self.colors, startPoint: .topLeading, endPoint: .bottomTrailing), lineWidth: 2.5).blur(radius: 1.2).opacity(0.3)
        }
        shape.strokeBorder(.black.opacity(scheme == .dark ? 0 : 0.07), lineWidth: 1)
        shape.strokeBorder(LinearGradient(stops: [.init(color: .white.opacity(0.75), location: 0), .init(color: .white.opacity(0.18), location: 0.4),
                                                  .init(color: .white.opacity(0.14), location: 0.65), .init(color: .white.opacity(0.4), location: 1)],
                                          startPoint: .topLeading, endPoint: .bottomTrailing), lineWidth: 0.75)
    }
}

/// The bubble never holds quite still while it has something to do: under a
/// point either way, a bit more with the voice. Only the bubble; the words rest.
struct Breath: GeometryEffect {
    var t: Double
    var amount: CGFloat
    var animatableData: CGFloat { get { amount } set { amount = newValue } }

    func effectValue(size: CGSize) -> ProjectionTransform {
        guard amount > 0, size.width > 0, size.height > 0 else { return ProjectionTransform() }
        let wide = 0.7 * amount * sin(2.3 * t), tall = 0.7 * amount * sin(2.9 * t + 1)
        let x = 1 + 2 * wide / size.width, y = 1 + 2 * tall / size.height
        return ProjectionTransform(CGAffineTransform(a: x, b: 0, c: 0, d: y, tx: -wide + 0.4 * amount * sin(1.3 * t), ty: -tall + 0.5 * amount * sin(1.7 * t + 2)))
    }
}

/// What the words of the chat box float in.
struct BubbleSkin: ViewModifier {
    var water: Water
    var liquid = Liquid.navy
    /// What is under the box; nil when that is not known.
    var under: Under?
    /// A short label: its words change colour where the screen under it does.
    var short = false
    /// A written answer: calmer glass, to read on.
    var reading = false
    /// 0 at rest, 1 while something goes on, up to 2 with a loud voice.
    var stir: CGFloat
    var edge: EdgeOffset?
    var gap: CGFloat = 16
    @Environment(\.colorScheme) var scheme

    func body(content: Content) -> some View {
        if Theme.Accessibility.reduceTransparency || Theme.Accessibility.increaseContrast {
            content.background(filled(1)).floatingSurface(ChatBox.shape, material: .regularMaterial)
        } else {
            let dark = Under.lightWords(under, short: short, scheme: scheme)
            let tinted = !short && under?.mixed == true
            content
                .foregroundStyle(Theme.Palette.ink)
                // Words in two colours bring their own, and a tint needs none.
                .shadow(color: (dark ? Color.black : .white).opacity(tinted || short && under?.patches != nil ? 0 : 0.5), radius: 1.5)
                .environment(\.colorScheme, dark ? .dark : .light)
                .background {
                    let skin = edgeSkin(tinted: tinted)
                    TimelineView(.animation(minimumInterval: 1 / 30, paused: Theme.Motion.reduce || stir == 0)) { context in
                        skin.modifier(Breath(t: context.date.timeIntervalSinceReferenceDate.truncatingRemainder(dividingBy: 3600), amount: Theme.Motion.reduce ? 0 : stir))
                    }
                    .animation(.easeInOut(duration: 0.3), value: stir)
                    .animation(BubbleTint.fade(tinted), value: tinted)
                }
        }
    }

    /// `tinted`: a long text over both dark and light, kept in one colour.
    @ViewBuilder func edgeSkin(tinted: Bool) -> some View {
        if let edge {
            EdgeSkin(edge: edge, gap: gap) { shape, moving in skin(tinted: tinted, shape: shape, moving: moving) }
        } else {
            skin(tinted: tinted, shape: EdgeWater(), moving: false)
        }
    }

    /// `moving`: on its way into the edge. The soft coloured line along the
    /// edge is left out then: drawn again for every step it costs the most.
    func skin(tinted: Bool, shape: EdgeWater, moving: Bool) -> some View {
        ZStack {
            SoftBlur(radius: reading ? SoftBlur.calm : SoftBlur.radius)
            BubbleTint(dark: scheme == .dark, depth: 0.3).opacity(reading && !tinted ? 1 : 0)
            BubbleTint(dark: scheme == .dark).opacity(tinted ? 1 : 0)
            filled(liquid.depth, magic: true).padding(shape.room)
            Film(shape: shape, glow: !moving)
        }
        .clipShape(shape)
        // Drawn again for every step it would cost the most; at the edge it is not missed.
        .shadow(color: .black.opacity(moving ? 0 : 0.12), radius: 4, y: 1.5)
        .animation(.easeOut(duration: 0.15), value: moving)
    }

    /// The liquid in the box. `magic`: its glints too, once it is in, on clear glass only.
    func filled(_ opacity: Double, magic: Bool = false) -> some View {
        let still = Theme.Motion.reduce  // then it only fades
        let glints = magic && liquid.magic > 0 && water.level >= 1
        return ZStack {
            Water(level: still ? 1 : water.level).fill(liquid.color.opacity(opacity))
            ZStack {
                if glints {
                    Magic(still: still)
                        .transition(.asymmetric(insertion: .opacity.animation(.easeIn(duration: 0.5).delay(still ? 0 : 0.7 * Water.seconds)),
                                                removal: .opacity.animation(.easeOut(duration: 0.15))))
                }
            }
            WaterLight(water: water).stroke(liquid.light.opacity(still ? 0 : 0.45), lineWidth: 1.5).blur(radius: 0.6)
        }
        .opacity(still ? water.level : 1)
        .clipShape(ChatBox.shape)
        .allowsHitTesting(false)
    }
}

extension AnyTransition {
    /// Pops in and out.
    static var bubble: AnyTransition {
        if Theme.Motion.reduce { return .opacity }
        return .asymmetric(
            insertion: .scale(scale: 0.6).animation(.spring(response: 0.32, dampingFraction: 0.62)).combined(with: .opacity.animation(.easeOut(duration: 0.1))),
            removal: .scale(scale: 0.7).animation(.easeIn(duration: 0.16)).combined(with: .opacity.animation(.easeIn(duration: 0.14))))
    }
}
