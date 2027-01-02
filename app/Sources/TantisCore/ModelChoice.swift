import Foundation

/// The Demo model plans and never acts; a user who lands on it must be told so
/// in plain words, with a one-click way to a model that works.
public enum ModelChoice {
    /// Shown wherever the Demo model is selected.
    public static let demoNotice =
        "This is the Demo model. It is a scripted demo: it shows a plan and where it would act, but it never clicks or types. Pick a real model to get work done."

    /// What the popover offers when the selected model cannot do real work.
    public struct Offer: Equatable, Sendable {
        /// The provider to switch to.
        public var provider: String
        /// The button.
        public var title: String
        /// One plain sentence above the button.
        public var note: String
    }

    /// The offer for the selected provider, nil when it can already work.
    public static func offer(provider name: String) -> Offer? {
        guard BrainLaunch.provider(named: name).scripted else { return nil }
        return Offer(provider: BrainLaunch.localName, title: "Use Qwen on this Mac",
                     note: demoNotice + " Qwen runs on this Mac with Ollama, and nothing leaves it.")
    }
}
