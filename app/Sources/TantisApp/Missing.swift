import AVFoundation
import AppKit
import CoreGraphics
import TantisClient
import TantisCore
import SwiftUI

/// Something Tantis needs and does not have yet. There is no setup: the app
/// starts in the menu bar, and whatever is missing has a warning sign next to it
/// in the popover and in Settings, with the button that fixes it.
struct Missing: Identifiable, Equatable {
    enum Kind: String { case screen, accessibility, input, microphone, consent, model, speech, shortcut }
    let kind: Kind
    let title: String
    let why: String
    /// The word on its button.
    var fix = "Open"
    var id: Kind { kind }

    var pane: SettingsView.Pane {
        switch kind {
        case .screen, .accessibility, .input, .microphone, .consent: return .permissions
        case .model: return .models
        case .speech: return .voice
        case .shortcut: return .shortcuts
        }
    }

    /// Nothing works without it: the menu-bar icon shows the sign too.
    var stops: Bool { [.screen, .accessibility, .consent, .model].contains(kind) }

    /// What macOS allows. None of these ask the user.
    struct Grants: Equatable {
        var screen = true, accessibility = true, input = true, microphone = true
        static var now: Grants {
            Grants(screen: CGPreflightScreenCaptureAccess(), accessibility: AXIsProcessTrusted(), input: CGPreflightListenEventAccess(),
                   microphone: AVCaptureDevice.authorizationStatus(for: .audio) == .authorized)
        }
    }

    /// In the order of what stops the most. `sendsTo`: a brain on another computer that is not allowed yet.
    static func list(grants: Grants, sendsTo: [String], model: String?, speech: Bool, shortcut: String?) -> [Missing] {
        var out: [Missing] = []
        if !grants.screen { out.append(Missing(kind: .screen, title: "Screen Recording", why: "Needed to see your screen. macOS asks to reopen Tantis after you allow it.", fix: "Allow")) }
        if !grants.accessibility { out.append(Missing(kind: .accessibility, title: "Accessibility", why: "Needed to click and type.", fix: "Allow")) }
        if !grants.microphone { out.append(Missing(kind: .microphone, title: "Microphone", why: "Needed to hear you.", fix: "Allow")) }
        if !grants.input { out.append(Missing(kind: .input, title: "Input Monitoring", why: "Needed to notice when you use the mouse or keyboard yourself. Esc twice stops it either way.", fix: "Allow")) }
        if !sendsTo.isEmpty { out.append(Missing(kind: .consent, title: "Sending to \(Disclosure.list(sendsTo))", why: "Your screen goes there only after you allow it.", fix: "Review")) }
        if let model { out.append(Missing(kind: .model, title: "Model", why: model)) }
        if speech { out.append(Missing(kind: .speech, title: "Speech model", why: "Needed to understand your voice.")) }
        if let shortcut { out.append(Missing(kind: .shortcut, title: "Shortcut", why: shortcut)) }
        return out
    }
}

/// The yellow warning sign.
struct WarningSign: View {
    var size: CGFloat = 11
    var label = "Needs attention"
    var body: some View {
        Image(systemName: "exclamationmark.triangle.fill").font(.system(size: size, weight: .semibold)).foregroundStyle(Color.yellow)
            .shadow(color: .black.opacity(0.35), radius: 0.5)
            .accessibilityLabel(label)
    }
}

extension AppState {
    /// Looks again at what is missing. Cheap, and never asks for anything.
    func refreshMissing() {
        let speech = !speechModel.isEmpty && SpeechModels.shared.state(speechModel) == .missing
        let now = Missing.list(grants: grants(), sendsTo: consent.unaccepted(shownRecipients),
                               model: modelOffer == nil ? localModelProblem : "\(provider) cannot do real work yet.",
                               speech: speech, shortcut: shortcutNote ?? openShortcutNote)
        if now != missing { missing = now }
        checkLocalModel()
    }

    /// The Local model: is its server there, and has it the model? Asked at
    /// most every few seconds, only on this Mac.
    private func checkLocalModel() {
        guard provider == "Local" else { localModelProblem = nil; return }
        let name = model
        guard let url = URL(string: ollamaURL), Disclosure.isLoopback(host: url.host ?? "") else {
            let why = "Ollama's address is not on this Mac: \(ollamaURL). Tantis uses models on this Mac only."
            if localModelProblem != why { localModelProblem = why; refreshMissing() }
            return
        }
        guard Date().timeIntervalSince(localModelChecked) > 8 else { return }
        localModelChecked = Date()
        var request = URLRequest(url: url.appendingPathComponent("models"))
        request.timeoutInterval = 3
        Task { @MainActor [weak self] in
            var problem: String?
            if let (data, _) = try? await URLSession.shared.data(for: request) {
                problem = Self.localModelProblem(name, list: data)
            } else {
                problem = "Ollama is not running. Open it to use \(name)."
            }
            guard let self, self.provider == "Local", self.model == name, self.localModelProblem != problem else { return }
            self.localModelProblem = problem
            self.refreshMissing()
        }
    }

    /// nil when the server's list has the model, or cannot be read.
    nonisolated static func localModelProblem(_ name: String, list: Data) -> String? {
        guard let o = try? JSONSerialization.jsonObject(with: list) as? [String: Any], let models = o["data"] as? [[String: Any]] else { return nil }
        let ids = models.compactMap { $0["id"] as? String }
        return ids.contains(name) || ids.contains(name + ":latest") ? nil : "\(name) is not downloaded. In Terminal: ollama pull \(name)"
    }

    /// The button next to a missing thing.
    func fix(_ m: Missing, openSettings: (SettingsView.Pane) -> Void) {
        switch m.kind {
        case .screen: PermissionsModel.open("Privacy_ScreenCapture")
        case .accessibility: PermissionsModel.open("Privacy_Accessibility")
        case .input: PermissionsModel.open("Privacy_ListenEvent")
        case .microphone: PermissionsModel.open("Privacy_Microphone")
        case .consent, .model, .speech, .shortcut: openSettings(m.pane)
        }
    }
}
