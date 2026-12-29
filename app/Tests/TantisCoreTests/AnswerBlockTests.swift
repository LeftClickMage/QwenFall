import Testing
@testable import TantisCore

@Suite struct AnswerShapeTests {
    @Test func pointsRunTogetherBecomeAList() {
        #expect(AnswerBlock.parse("Clear a spot nearby. - Clear a fire pit. - Arrange the wood.")
            == [.paragraph("Clear a spot nearby."), .bullet("Clear a fire pit."), .bullet("Arrange the wood.")])
        #expect(AnswerBlock.parse("You need: - Water - and a shovel: - Gloves") == [.paragraph("You need:"), .bullet("Water - and a shovel:"), .bullet("Gloves")])
        #expect(AnswerBlock.parse("- One thing. - Another thing.") == [.bullet("One thing."), .bullet("Another thing.")])
        #expect(AnswerBlock.parse("Two ways. – The first. – The second.") == [.paragraph("Two ways."), .bullet("The first."), .bullet("The second.")])
        #expect(AnswerBlock.parse("Check these. - **Cost:** $3. - **Size:** 2 TB.") == [.paragraph("Check these."), .bullet("**Cost:** $3."), .bullet("**Size:** 2 TB.")])
        #expect(AnswerBlock.parse("He asked why. • Ink ran out. • Paper jammed.") == [.paragraph("He asked why."), .bullet("Ink ran out."), .bullet("Paper jammed.")])
    }

    @Test func aSignComesBackAsItWas() {
        for text in ["(~$4,000) and (~$3,300)", "5*3*2, 2**8, a*b", "__init__", "~~old~~ `~/a` \\~5", "**bold** _so_ 5 * 3", "plain", ""] {
            #expect(AnswerRepair.putBack(AnswerRepair.keepSigns(text)) == text)
        }
        for text in ["~~old~~ new", "**N**ational", "*so* and __So__", "5 * 3", "file_name_here", "\\~5"] {
            #expect(AnswerRepair.keepSigns(text) == text)  // the reader's own
        }
        #expect(!AnswerRepair.keepSigns("(~$4,000) or 5*3 or __init__").contains { "~*_".contains($0) })
    }

    @Test(arguments: [
        "A well-known, up-to-date answer.",
        "It costs $500–$1,000. Allow 2 - 3 days.",
        "Use 2 - 3 cups. Then 4 - 5 spoons.",
        "The result is - 5. The other is - 7.",
        "It works - mostly - on old Macs. Try it - you will see.",
        "Only one. - Such dash.",
        "The range was 1990. Temperatures fell to -5 and -10.",
        "Run `a. - B. - C` to see it.",
        "Paris - the capital. London - also one.",
        "x = 5 - 3. y = 9 - 1.",
        "Wait. - no, really. - fine.",
        "Monday - Friday: 9 - 5.",
    ])
    func dashesInProseStay(_ text: String) {
        #expect(AnswerRepair.runTogether(text) == [text])
    }

    @Test func codeIsNotRepaired() {
        #expect(AnswerBlock.parse("```\na. - B. - C.\n```") == [.code("a. - B. - C.")])
    }

    @Test func theRealAnswersKeepTheirPoints() {
        let camera = "The cheapest is the BGH1, about $1,999.\n- It is the lowest entry point.\n- It needs monitoring ($500–$1,000+ extra).\n- Used FS7 / FS7 II appear in the $2,000–$4,000 range."
        #expect(AnswerBlock.parse(camera).count == 4)
    }

    @Test func nestedTablesPicturesAndHeadings() {
        #expect(AnswerBlock.parse("- Warm:\n  - A hat\n- Cold") == [.bullet("Warm:"), .subbullet("A hat"), .bullet("Cold")])
        #expect(AnswerBlock.parse("- A point that goes\n  on below.") == [.bullet("A point that goes on below.")])
        #expect(AnswerBlock.parse("| A | B |\n|---|:-:|\n| 1 | 2 |") == [.table([["A", "B"], ["1", "2"]])])
        #expect(AnswerBlock.parse("See ![a map](https://example.org/m_(1).png) here.")
            == [.paragraph("See"), .image(alt: "a map", address: "https://example.org/m_(1).png"), .paragraph("here.")])
        #expect(AnswerBlock.parse("- ![x](/tmp/a.png \"t\")") == [.image(alt: "x", address: "/tmp/a.png")])
        #expect(AnswerBlock.parse("**What you need:**\n> quoted\n* * *") == [.heading(level: 3, text: "What you need:"), .paragraph("quoted"), .rule])
        #expect(AnswerBlock.parse("#### Deep") == [.heading(level: 3, text: "Deep")])
    }

    @Test func theFirstSentenceLeads() {
        #expect(AnswerRepair.lead("Honey does not spoil. It holds little water.")?.lead == "Honey does not spoil.")
        #expect(AnswerRepair.lead("It costs about $1,999.50 new. Used is less.")?.rest == "Used is less.")
        #expect(AnswerRepair.lead("Bring a tool, e.g. A shovel or a rake. Then dig.")?.rest == "Then dig.")
        #expect(AnswerRepair.lead("Ask for J. Smith at the desk. They know.")?.rest == "They know.")
        #expect(AnswerRepair.lead("Just one sentence here.") == nil)
        #expect(AnswerRepair.lead("This is **very bold. Still** one. Next.")?.rest == "Next.")
    }

    @Test func labels() {
        #expect(AnswerRepair.label("Prep the Spot & Safety: Check local rules.") == "Prep the Spot & Safety:")
        #expect(AnswerRepair.label("Light, Feed, and Put It Out: Ignite it.") == "Light, Feed, and Put It Out:")
        #expect(AnswerRepair.label("Meet at 5:30 by the door") == nil)
        #expect(AnswerRepair.label("https://example.org is it") == nil)
        #expect(AnswerRepair.label("**Bold:** already") == nil)
        #expect(AnswerRepair.label("It was clear to all of us that day what: nothing") == nil)
        #expect(AnswerRepair.label("Done. Next: go") == nil)
    }
}
