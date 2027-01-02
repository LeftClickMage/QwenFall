import Testing
@testable import TantisCore

/// Regression: an install left on the Demo model planned and never acted, with
/// one small line to say so.
@Suite struct ModelChoiceTests {
    @Test func demoSaysPlainlyThatItNeverActs() {
        #expect(ModelChoice.demoNotice.contains("Demo model"))
        #expect(ModelChoice.demoNotice.contains("never clicks or types"))
    }

    @Test func demoOffersTheModelOnThisMacAndARealOneOffersNothing() {
        let offer = ModelChoice.offer(provider: BrainLaunch.demoName)
        #expect(offer?.provider == BrainLaunch.localName)
        #expect(offer?.note.contains("Ollama") == true && offer?.note.contains(ModelChoice.demoNotice) == true)
        #expect(ModelChoice.offer(provider: BrainLaunch.localName) == nil)
    }

    @Test func onlyModelsOnThisMacCanBeChosen() {
        #expect(BrainLaunch.providers.map(\.vendor) == ["ollama", "fake"])
    }

    /// What an install from before 0.15 may have saved.
    @Test func aSavedOnlineModelBecomesTheLocalDefault() {
        let standard = BrainLaunch.localModels[0].id
        for name in ["OpenRouter", "OpenAI", "Anthropic", "Gemini", "DeepSeek", "ChatGPT plan (experimental)"] {
            #expect(BrainLaunch.saved(provider: name, model: "x/y") == (BrainLaunch.localName, standard), "\(name)")
        }
        #expect(BrainLaunch.saved(provider: nil, model: nil) == (BrainLaunch.localName, standard))
        #expect(BrainLaunch.saved(provider: "Local", model: "") == (BrainLaunch.localName, standard))
        #expect(BrainLaunch.saved(provider: "Local", model: "gemma4:26b") == (BrainLaunch.localName, "gemma4:26b"))
        #expect(BrainLaunch.saved(provider: "Demo", model: "demo") == (BrainLaunch.demoName, "demo"))
        #expect(BrainLaunch.saved(provider: "Local", model: "gpt-oss:120b-cloud") == (BrainLaunch.localName, standard))
    }

    @Test func ollamasOwnCloudModelsAreRefused() {
        for name in ["gpt-oss:120b-cloud", "qwen3-coder:480b-cloud", "glm-4.6:cloud", " kimi-k2:1t-Cloud "] {
            #expect(!BrainLaunch.runsHere(model: name), "\(name)")
        }
        for name in ["qwen3.5:4b", "gemma4:26b", "cloudy:7b", "my-cloud-notes:latest"] { #expect(BrainLaunch.runsHere(model: name), "\(name)") }
        #expect(BrainLaunch.inACloud("gpt-oss:120b-cloud").contains("this Mac only"))
    }

    @Test func speechInTheCloudBecomesTheModelOnThisMac() {
        let standard = LocalSpeechModel.all[0].id
        #expect(BrainLaunch.Voice.saved(model: "", whisperServer: false) == standard)
        #expect(BrainLaunch.Voice.saved(model: nil, whisperServer: false) == standard)
        #expect(BrainLaunch.Voice.saved(model: "", whisperServer: true) == "")  // the Whisper server stays chosen
        let other = LocalSpeechModel.all[1].id
        #expect(BrainLaunch.Voice.saved(model: other, whisperServer: true) == other)
    }
}
