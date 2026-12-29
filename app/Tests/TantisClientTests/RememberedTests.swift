import Testing
@testable import TantisClient

@MainActor @Suite struct RememberedTests {
    @Test func aValueIsWorkedOutOnceAndTheStoreStaysSmall() {
        let r = Remembered<Int, String>(limit: 3)
        var made = 0
        func get(_ k: Int) -> String { r.value(k) { made += 1; return "v\(k)" } }
        #expect(get(1) == "v1" && get(1) == "v1" && made == 1)
        #expect([2, 3, 4].map(get) == ["v2", "v3", "v4"])  // full: it starts over
        #expect(get(1) == "v1" && made == 5)
    }

    @Test func rememberedMarkdownReadsTheSameASecondTime() {
        let s = "**Price:** about ~$4,000, [there](https://a.invalid) and 5*3"
        let first = AnswerCard.attributed(s)
        #expect(AnswerCard.attributed(s) == first && first.runs.allSatisfy { $0.link == nil })
        #expect(AnswerCard.words(first) == AnswerCard.words(first))
        #expect(String(first.characters) == "Price: about ~$4,000, there and 5*3")
    }
}
