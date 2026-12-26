"""26 December: YouTube's Ask panel said "The video does not mention how much a transistor costs.", and the transcript was read all
the same. Such an answer is final. The lists named HELD_OUT were written before the rule and scored once against its first version."""

import time

import pytest

from qwenfall.brain.not_in_video import says_absent

ABSENT = """
The video does not mention how much a transistor costs.
The video doesn’t mention how much a transistor costs.
The video doesn't mention the price of a transistor.
There is no part where he talks about the price.
There's no part of the video where she explains taxes.
He doesn't talk about solar panels.
She does not discuss her salary.
This isn't covered in the video.
This is not discussed in the video.
That is not shown in the video.
The video doesn't contain a section on soldering.
I couldn't find any mention of batteries in the video.
Not in the video.
It's not in the video.
N/A
None
None.
Not mentioned.
Not applicable.
The speaker never mentions the price.
The host doesn't explain how to clean the lens.
Sorry, the video does not cover that topic.
Unfortunately, the video doesn't say who built the bridge.
No, he does not mention the weight of the drone.
Based on the transcript, there is no mention of a warranty.
According to the video, there is no mention of a release date.
The topic of inflation is not covered in this video.
The cost of a transistor is not mentioned in the video.
There is no mention of the cost of a transistor in the video.
There is no information about shipping in this video.
The video does not provide a price for the camera.
The provided video doesn't include a recipe for bread.
I could not find a part where the narrator talks about whales.
I can't find any section about parking in this video.
No part of the video talks about the price.
The video does not mention how much a transistor costs. It focuses on how transistors work as switches and amplifiers.
The video does not specify the exact temperature.
The video never shows the finished table.
They don't talk about the war at any point in the video.
The narrator does not address that question.
""".strip().splitlines()

ABSENT_HELD_OUT = """
The creator doesn't bring up insurance at all.
Nowhere in the video does he talk about his brother.
At no point does the presenter discuss pricing.
The video makes no mention of a refund.
There isn't a moment where she shows the back of the phone.
There are no references to climate change in this video.
There wasn't any discussion of the budget in the video.
I did not find anything about tire pressure in the video.
I don't see any mention of that in this video.
I was unable to find a section where he compares the two phones.
I'm sorry, but the video doesn't talk about that.
I'm sorry, but there is no segment about gardening.
That topic isn't addressed.
That specific detail is not included in the video.
This information is not provided in the video.
The information you're looking for isn't in this video.
The exact price isn't stated in the video.
The names of the actors are never mentioned.
Mental health is not a topic in this video.
Your question isn't answered in the video.
The video doesn't go into the history of the company.
The video doesn't touch on politics.
The video does not appear to mention a discount code.
The video doesn't seem to cover installation on Windows.
The video does not explicitly mention how long the battery lasts.
The video does not directly discuss vaccines.
This video does not feature a part about cooking rice.
This video has no section about cooking rice.
The video contains no information about the author's age.
The transcript does not mention any dogs.
The YouTuber doesn't reveal how much the car cost.
Dr. Lee does not talk about side effects.
Mark doesn't mention the price in the video.
The part where he talks about cost is not in the video.
There is no timestamp for that, as the video doesn't discuss it.
No timestamp is available because the topic is not discussed.
No such part exists in the video.
No mention of this in the video.
The video doesn't give any details about the size of the engine.
Hmm, it looks like the video doesn't mention sharks.
""".strip().splitlines()

OTHER = """
0:42
The part starts at 1:00.
1:00 - 1:23
The video does not mention the price directly, but he hints at it at 4:05.
He talks about it at 2 minutes.
It is discussed 10 minutes and 33 seconds into the video.
Something went wrong. Please try again.
I can't help with that.
I'm having trouble answering right now.
I can't access this video.
The transcript is not available for this video.
There is no transcript available for this video.
Looking through the video...
Thinking
He says transistors don't need a heat sink at low current.
The video explains why there is no gravity on the station.
The video explains how transistors work as switches.
The video shows that the light is not on until the base gets a voltage.
She explains that nobody mentions the price in the contract.
He argues that the book does not mention slavery.
He does not recommend buying the cheap model.
No, he thinks the cheap one is not worth it.
No, transistors do not store energy.
There is no difference between the two, according to the host.
There is no need for a resistor, he says.
There are no moving parts in a transistor.
The main point is that sleep is not optional.
He doesn't like the new design because it scratches easily.
The speaker does not believe that the plan will work.
The video covers three topics: doping, current gain and heat.
None of the three phones survived the drop test.
None of the batteries lasted a full day.
The video doesn't just mention the price, it compares five shops.
The host does not talk about price until the end, where he calls it a bargain.
The transistor does not conduct without a voltage at the base.
He never lost a race that year.
The company never told its customers about the leak.
Not all transistors are made of silicon.
Not much, he says: about five cents each.
They found no evidence of water on the surface.
""".strip().splitlines()

OTHER_HELD_OUT = """
About 12 minutes in, he starts with the engine.
At 1h 2m 5s.
Around the 3 minute mark.
The topic is not covered until 7:15.
An error occurred. Try again later.
I'm not able to answer that question.
I can't answer questions about this video.
Sorry, I can't discuss that topic.
Ask is not available for this video.
This video is not available.
I couldn't load the video.
I couldn't generate a response. Please try again.
Captions are not available for this video.
Generating response...
Analyzing the video
Working on it...
The video is about a town with no roads.
The film follows a man who never talks about his past.
The witness does not mention the car in her statement, which the lawyer calls suspicious.
The report did not include the costs, and the host explains why.
The Bible does not mention the apple, the speaker points out.
Wikipedia does not list the island, so he went there himself.
The label doesn't say how much sugar is in it, which is her main complaint.
Because the manual doesn't cover this step, he shows it himself.
The presenter shows that the phone does not include a charger.
The box does not include a charger.
The kit doesn't come with batteries.
He does not show his face because he wants privacy.
She doesn't explain it as magic but as chemistry.
The video not only covers the engine but also the brakes.
There is no sound in space because there is no air.
There is no cure yet, but the drug slows the disease.
There is no single best diet, the doctor concludes.
There aren't any side effects at low doses, she says.
No, the bridge was not finished in 1930.
No. The engine needs oil.
No one knows who built it, according to the narrator.
Nothing happens when the switch is open.
Nobody survived the crash, the narrator says.
It isn't the voltage but the current that matters.
""".strip().splitlines()


# Written after the first scores, before the second version was run on them.
ABSENT_SECOND = """
The lecturer does not mention quantum computers.
She never brings up the lawsuit.
The video doesn't reveal who won.
There is no explicit mention of a price.
There is no specific section about safety.
There is no scene where the dog appears.
The clip does not show the inside of the box.
Sorry, but he doesn't talk about his childhood in this video.
The question of cost isn't discussed.
That detail is not given in the video.
The recipe's oven temperature is not specified.
I can't find a moment where he opens the hood.
This topic does not come up in the video.
Anna Smith does not discuss the merger.
The video doesn’t discuss how much it cost in the 1970s.
It does not mention any discounts.
No, there is no mention of that.
The video provides no information about the price.
There's no discussion of that topic in this video.
No timestamp found.
""".strip().splitlines()

OTHER_SECOND = """
No, it does not include a charger.
He doesn't have a car.
The body was never found.
The battery is not included.
Dental care is not covered by the plan.
The suspect was not named.
There is no time to lose, he warns.
There is no point in waiting.
There is no place like home, she says.
There is no information about the pilot, the host says.
He never tells her the truth.
She doesn't answer the phone.
It does not contain gluten.
Tesla does not list the price, so he calls the shop.
He does not cover the pot, so that the steam gets out.
The video doesn't only show the engine.
The recipe is not a secret.
The wire is not in the socket.
The narrator says that the island is not shown on maps.
Mostly no: he found two small mistakes.
""".strip().splitlines()


def test_the_lists():
    for some in (ABSENT, ABSENT_HELD_OUT, OTHER, OTHER_HELD_OUT):
        assert len(set(some)) == 40
    assert len(set(ABSENT_SECOND)) == len(set(OTHER_SECOND)) == 20


@pytest.mark.parametrize("answer", ABSENT + ABSENT_HELD_OUT + ABSENT_SECOND)
def test_not_in_the_video(answer):
    assert says_absent(answer)


@pytest.mark.parametrize("answer", ["", "  \n", *OTHER, *OTHER_HELD_OUT, *OTHER_SECOND])
def test_something_else(answer):
    assert not says_absent(answer)


@pytest.mark.parametrize("piece", ["the video does not ", "there is no ", "no ", "a", " ", "sorry, ", "is not mentioned, ", "not in the video. ", "nowhere does he "])
def test_long_text_is_quick(piece):
    began = time.monotonic()
    says_absent((piece * 3000)[:3000])
    says_absent("The " + (piece * 3000)[:3000] + "!")
    assert time.monotonic() - began < 0.2
