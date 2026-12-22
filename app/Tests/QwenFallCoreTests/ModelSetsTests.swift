import Foundation
import Testing
@testable import QwenFallCore

@Suite struct ModelSetsTests {
    @Test func eachMacGetsTheBestSetItHolds() {
        #expect(ModelSets.recommended(memoryGB: 8).id == "4b")
        #expect(ModelSets.recommended(memoryGB: 16).id == "9b")
        #expect(ModelSets.recommended(memoryGB: 18).id == "9b")
        #expect(ModelSets.recommended(memoryGB: 24).id == "gpt-oss")
        #expect(ModelSets.recommended(memoryGB: 36).id == "gpt-oss")
        #expect(ModelSets.recommended(memoryGB: 128).id == "gpt-oss")
        for gb in [8, 16, 24, 36, 64] { #expect(ModelSets.recommended(memoryGB: gb).memory <= gb) }
    }

    @Test func aChosenSetStaysChosenOnAnyMac() {
        #expect(ModelSets.chosen(stored: "gemma4", memoryGB: 16).id == "gemma4")
        #expect(ModelSets.chosen(stored: "27b", memoryGB: 36).id == "gpt-oss")  // the 27B set was taken out
        #expect(ModelSets.chosen(stored: nil, memoryGB: 36).id == "gpt-oss")
        #expect(ModelSets.chosen(stored: "gone", memoryGB: 8).id == "4b")
    }

    @Test func everySetIsComplete() {
        #expect(Set(ModelSets.all.map(\.id)).count == ModelSets.all.count)
        #expect(ModelSets.all.map(\.memory) == ModelSets.all.map(\.memory).sorted())
        for set in ModelSets.all {
            #expect(!set.solvers.isEmpty && set.main == "qwen3.5:4b" && set.eyes == BrainLaunch.pointingModel)
            #expect(set.models.first == set.main && set.models.last == set.eyes)
        }
        #expect(ModelSets.named("4b")!.models == ["qwen3.5:4b", BrainLaunch.pointingModel])
        #expect(ModelSets.named(ModelSets.defaultID)!.solvers.first == "gpt-oss:20b")
    }

    @Test func theSetsSolversGoToTheBrain() {
        let set = ModelSets.named("gemma4")!
        #expect(BrainLaunch.solverArguments(provider: "Local", on: true, solvers: set.solvers) == ["--solver", "ollama:gemma4:26b,ollama:qwen3.5:9b"])
        #expect(BrainLaunch.solverArguments(provider: "OpenAI", on: true, solvers: set.solvers).isEmpty)
    }

    @Test func memoryIsReadInWholeGigabytes() {
        #expect(MacInfo.gigabytes(38_654_705_664) == 36)
        #expect(MacInfo.gigabytes(8 * 1_073_741_824) == 8)
        #expect(MacInfo(chip: "Apple M3 Pro", memoryGB: 36).summary == "Apple M3 Pro, 36 GB")
        #expect(MacInfo(chip: "", memoryGB: 16).summary == "16 GB")
        #expect(MacInfo.current.memoryGB > 0)
    }
}
