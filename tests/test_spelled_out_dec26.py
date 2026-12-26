"""26 December, the owner: "failed to understand that L-A-R-Q is how they spell it". "Search up LARC water bottle, L-A-R-Q water
bottle" was searched for as it was heard."""

import asyncio
import re
import time

import pytest

from qwenfall import spelled
from qwenfall.spelled import spelled_out, understood

SEEN = [
    ("Search up LARC water bottle, L-A-R-Q water bottle", "Search up LARQ water bottle"),
    ("Search up LARC water bottle L-A-R-Q water bottle and summarize it in a new note", "Search up LARQ water bottle and summarize it in a new note"),
    ("Search for Lark, L-A-R-Q", "Search for Larq"),
    ("Look up Lark spelled L-A-R-Q", "Look up Larq"),
    ("Search for the Lark bottle, that's L A R Q", "Search for the Larq bottle"),
    ("Search for LARC water bottles, L.A.R.Q.", "Search for LARQ water bottles"),
    ("Look up L-A-R-Q not L-A-R-C", "Look up LARQ"),
    ("Google LARC water bottle, L-A-R-Q, not L-A-R-C", "Google LARQ water bottle"),
    ("Search for LARC with a Q", "Search for LARQ"),
    ("Look up LARC water bottle, with a Q", "Look up LARQ water bottle"),
    ("Search for L-A-R-Q water bottle", "Search for LARQ water bottle"),
    ("Search for L-A-R-Q, LARC water bottle", "Search for LARQ water bottle"),
    ("Search L-A-R-Q water bottle, LARC water bottle", "Search LARQ water bottle"),
    ("Open lark dot com, l-a-r-q", "Open larq dot com"),
    ("search for lark water bottle, l a r q", "search for larq water bottle"),
    ("Send a message to Jon, J-O-H-N, that I'll be late", "Send a message to John, that I'll be late"),
    ("Text Kaitlyn, spelled C-A-I-T-L-I-N, that dinner is at seven", "Text Caitlin, that dinner is at seven"),
    ("Message Catherine with a K that I'm outside", "Message Katherine that I'm outside"),
    ("Find a video about Neuro Link, N-E-U-R-A-L-I-N-K", "Find a video about Neuralink"),
    ("Find me a YouTube video about Hue Beam, H-O-O-V-E-R", "Find me a YouTube video about Hue Beam, HOOVER"),
    ("Write a note about Nicki, N-I-K-K-I, and her new job", "Write a note about Nikki, and her new job"),
    ("Make a new note that says buy a LARC bottle, L-A-R-Q bottle", "Make a new note that says buy a LARQ bottle"),
    ("Play the new song by Sean, S-H-A-W-N Mendes", "Play the new song by Shawn Mendes"),
    ("Search for Anker, it's spelled A-N-K-E-R", "Search for Anker"),
    ("Search for anchor chargers, A-N-K-E-R chargers", "Search for Anker chargers"),
    ("Look up reviews of Hoka, H-O-K-A, shoes", "Look up reviews of Hoka, shoes"),
    ("Look up Smith, S-M-Y-T-H-E, on LinkedIn", "Look up Smythe, on LinkedIn"),
    ("Open Figma, F-I-G-M-A", "Open Figma"),
    ("Search Amazon for Sues backpacks, I mean Z-U-C-E backpacks", "Search Amazon for Zuce backpacks"),
    ("Look up the company Zappy Er, Z-A-P-I-E-R", "Look up the company Zapier"),
    ("Search for Lucid with a K, L-U-K-I-D", "Search for Lukid"),
    ("Search for Kwik Trip, K-W-I-K Trip", "Search for Kwik Trip"),
    ("Search for Quick Trip, K-W-I-K Trip", "Search for Kwik Trip"),
    ("Email Marc, that's M A R C, about the meeting", "Email Marc, about the meeting"),
    ("Email Mark, that's M-A-R-C, about the meeting", "Email Marc, about the meeting"),
    ("Look up Smith with a Y", "Look up Smyth"),
    ("Search for LARC, L as in lemon, A as in apple, R as in red, Q as in queen", "Search for LARQ"),
    ("Look up the Xiaomi phone, X-I-A-O-M-I phone", "Look up the Xiaomi phone"),
    ("Look up the Shaomi phone, X-I-A-O-M-I phone", "Look up the Xiaomi phone"),
    ("Search for Fiver, F-I-V-E-R-R", "Search for Fiverr"),
    ("Search for Fiver, F-I-V-E-double R", "Search for Fiverr"),
    ("Pull up the website for Lift, L-Y-F-T", "Pull up the website for Lyft"),
    ("Can you look up Lift, L Y F T, prices?", "Can you look up Lyft, prices?"),
    ("Search for Flicker, F-L-I-C-K-R photos", "Search for Flickr photos"),
    ("Find out who founded Tumbler, T-U-M-B-L-R", "Find out who founded Tumblr"),
    ("Research Gen Shin Impact, G-E-N-S-H-I-N Impact", "Research Genshin Impact"),
    ("Search for a Yeti cooler, Y-E-T-I", "Search for a Yeti cooler"),
    ("Look up LARC water bottle. L-A-R-Q.", "Look up LARQ water bottle."),
    ("Search for LARC (L-A-R-Q) water bottle", "Search for LARQ water bottle"),
    ("Look up LARC water bottle, L-A-R-Q is how it's spelled", "Look up LARQ water bottle"),
]
HELD = [
    ("Look up Stanlee cups, S-T-A-N-L-E-Y cups", "Look up Stanley cups"),
    ("Google the O Walla bottle, O-W-A-L-A bottle", "Google the Owala bottle"),
    ("Search up Heidi Low, spelled H-Y-D-L-O", "Search up Hydlo"),
    ("Look up Lulu Lemon, spelled L-U-L-U-L-E-M-O-N", "Look up Lululemon"),
    ("What is Kaggle, K-A-G-G-L-E?", "What is Kaggle?"),
    ("What is Cagle, K-A-G-G-L-E?", "What is Kaggle?"),
    ("Search for Aisus laptops, A-S-U-S laptops", "Search for Asus laptops"),
    ("Text Brian, B-R-Y-A-N, happy birthday", "Text Bryan, happy birthday"),
    ("Message Geoffrey, J-E-F-F-R-E-Y, that I am on my way", "Message Jeffrey, that I am on my way"),
    ("Tell Alicia, A-L-Y-S-H-A, that the game starts at eight", "Tell Alysha, that the game starts at eight"),
    ("Send Sara with an H a message", "Send Sarah a message"),
    ("Open Notion, N-O-T-I-O-N", "Open Notion"),
    ("Go to canvas dot com, C-A-N-V-A dot com", "Go to canva dot com"),
    ("Go to Verso, V-E-R-C-E-L", "Go to Vercel"),
    ("Open the website of Pore Kobe, P-O-R-K-B-U-N", "Open the website of Porkbun"),
    ("Find a video by Mr. Beast, M-R-B-E-A-S-T", "Find a video by MrBeast"),
    ("Find a video about the Riccoh camera, R-I-C-O-H camera", "Find a video about the Ricoh camera"),
    ("Play a video about the Fuji film X100, F-U-J-I-F-I-L-M X100", "Play a video about the Fujifilm X100"),
    ("Add a note about Siobhan's party, S-I-O-B-H-A-N", "Add a note about Siobhan's party"),
    ("Write down that I need to call Shivon, S-I-O-B-H-A-N", "Write down that I need to call Siobhan"),
    ("Create a note called Kiehls, K-I-E-H-L-S", "Create a note called Kiehls"),
    ("Look up keels face wash, K-I-E-H-L-S face wash", "Look up Kiehls face wash"),
    ("Search for Nvidea, it is N-V-I-D-I-A", "Search for Nvidia"),
    ("Search for the band Corn, spelled with a K, K-O-R-N", "Search for the band Korn"),
    ("Search for the band Corn, K-O-R-N", "Search for the band Korn"),
    ("Look up the rapper Loon, L-U-N-E", "Look up the rapper Lune"),
    ("Look up Lynk and Co, L-Y-N-K and Co", "Look up Lynk and Co"),
    ("Look up Link and Co cars, L-Y-N-K and Co cars", "Look up Lynk and Co cars"),
    ("Search for Reeses, R-E-E-S-E-S, on Amazon", "Search for Reeses, on Amazon"),
    ("Look up Bows headphones, B-O-S-E", "Look up Bose headphones"),
    ("Look up B-O-S-E headphones", "Look up BOSE headphones"),
    ("Search for Q-O-B-U-Z", "Search for Qobuz"),
    ("Search for Cobuz, Q O B U Z", "Search for Qobuz"),
    ("Search for Cobuz, Q.O.B.U.Z.", "Search for Qobuz"),
    ("Look up Sonus speakers, no, S-O-N-O-S speakers", "Look up Sonos speakers"),
    ("Look for Nyke shoes, N-I-K-E, not N-Y-K-E", "Look for Nike shoes"),
    ("Search YouTube for lynas tech tips, L-I-N-U-S tech tips", "Search YouTube for Linus tech tips"),
    ("search youtube for linas, l-i-n-u-s", "search youtube for linus"),
    ("Google Hims, H-I-M-S, and tell me what it costs", "Google Hims, and tell me what it costs"),
    ("Look up Cody with a K", "Look up Kody"),
    ("Look up Suzy with an S", "Look up Suzy"),
    ("Look up ink scape, I-N-K-S-C-A-P-E, and download it", "Look up Inkscape, and download it"),
    ("Please search for Lark, um, L-A-R-Q, on Amazon", "Please search for Larq, on Amazon"),
    ("Look up Row Coup, which is spelled R-O-K-U", "Look up Roku"),
    ("Look up Lark's water bottle, L-A-R-Q", "Look up Larq's water bottle"),
    ("Hey, search for Phizer, P-F-I-Z-E-R, news", "Hey, search for Pfizer, news"),
    ("Search for Wreck Spin, spelled R-E-X-P-I-N", "Search for Rexpin"),
    ("Research the history of Lego, L-E-G-O, and put it in a note", "Research the history of Lego, and put it in a note"),
    ("Open Trail O, T-R-E-L-L-O", "Open Trello"),
    ("Look up Fischer, F-I-S-H-E-R, not F-I-S-C-H-E-R", "Look up Fisher"),
]
ALIKE = [
    "Search for UV-C water bottles", "Find me a T-shirt on Amazon", "Turn off the Wi-Fi", "Write an e-mail to my professor", "What does an X-ray cost?",
    "Play the A-B-C song", "Find a video of the A-B-C-D-E-F-G song", "My grades are A, B, C", "I got an A, a B and a C", "What is the capital of the U.S.A.?",
    "Open the F-A-Q page", "Who is C-3PO?", "Call 555-123-4567", "Open the page with 17-25 ounce bottles", "Solve a - b - c = 0",
    "Type L-A-R-Q with dashes", "Type L-A-R-Q", "Write down L-A-R-Q exactly like that", "Type this: L-A-R-Q", "How do you spell L-A-R-Q?",
    "Look up LARC water bottle", "Search for Lark", "Scroll down", "Open YouTube", "Play the video",
    "Search for plug-in hybrids", "Look up state-of-the-art GPUs", "Go to example.com/a-b-c-d", "Rename the file to a_b_c", "Tune my guitar to E A D G B E",
    "The answers are B C A D", "Select option A, B, C or D", "Is W-A-S-D better than the arrow keys?", "Show me the X Y W H values", "What is x-y-z if x is 3?",
    "Find a video with a B plot", "Skip to 1:23", "Search for the A-10 Warthog", "Compare the R-T-X cards", "Look up vitamin C",
]  # fmt: skip
ALIKE_HELD = [
    "Search for a U-shaped pillow", "Order a V-neck sweater", "Book a Q-and-A session", "What is a G-force?", "Look up the T-Rex",
    "Turn on the A/C", "Search for J.R.R. Tolkien books", "Find books by George R.R. Martin", "What did the F.B.I. say today?", "Search for D-I-Y shelves",
    "Look up vitamins A, B, C, D and E", "Search for a USB-C to USB-A cable", "Open the PDF about A-B testing", "Find the hip-hop playlist", "Send the message: see you at the Y-M-C-A",
    "Mark it A.S.A.P.", "Play Y-M-C-A by the Village People", "What does S-O-S mean?", "What does N-A-S-A stand for?", "Write a program with a, b, c as variables",
    "Type the letters L A R Q", "Type out L-A-R-Q letter by letter", "Spell L-A-R-Q for me", "Write “L-A-R-Q” in the note", "Simplify a-b-c-d+e",
    "Find me a recipe with an egg", "Find words with a Q", "Play a song with a C chord", "Which class did I get with a B?", "Search for cables with a C connector",
    "Turn to page A-4", "Look up flight BA-2490", "Go to e-commerce news", "Look up part number K-L-7-9", "Read the A P U S H notes",
    "Is it the X, Y, or Z axis?", "Look up twenty-one pilots", "Look up Spider-Man", "Look up R&B songs", "Choose A. B. C. or D. on the form",
]  # fmt: skip

# Written after the rule was changed for the lists above, and run once before it was touched again.
FRESH = [
    ("Search up Ooni pizza oven, O-O-N-I pizza oven, and tell me the price", "Search up Ooni pizza oven, and tell me the price"),
    ("Search up Uni pizza oven, O-O-N-I pizza oven, and tell me the price", "Search up Ooni pizza oven, and tell me the price"),
    ("Could you look up the Cricket maker, C-R-I-C-U-T maker, please", "Could you look up the Cricut maker, please"),
    ("Look up Sirius XM. It's spelled S-I-R-I-U-S", "Look up Sirius XM"),
    ("Go to Temu, T-E-M-U, and search for socks", "Go to Temu, and search for socks"),
    ("Go to Teemoo, T-E-M-U, and search for socks", "Go to Temu, and search for socks"),
    ("Message Shaun, S-E-A-N, are you coming?", "Message Sean, are you coming?"),
    ("Tell Kristen, that's K-R-I-S-T-I-N, I said hi", "Tell Kristin, I said hi"),
    ("Write a note called Dyson versus Shark, D-Y-S-O-N", "Write a note called Dyson versus Shark"),
    ("Find a review of the Boss soundbar, B-O-S-E soundbar", "Find a review of the Bose soundbar"),
    ("Search for Keychron, K-E-Y-C-H-R-O-N keyboards", "Search for Keychron keyboards"),
    ("Search for Key Crown, K-E-Y-C-H-R-O-N keyboards", "Search for Keychron keyboards"),
    ("Look up Logic Tech mice, L-O-G-I-T-E-C-H mice", "Look up Logitech mice"),
    ("Look up Ray Zer mice, R-A-Z-E-R", "Look up Razer mice"),
    ("Search for the Nothing phone and the brand Carl, K-A-R-L", "Search for the Nothing phone and the brand Karl"),
    ("Pull up a video on Veritasium, V-E-R-I-T-A-S-I-U-M", "Pull up a video on Veritasium"),
    ("Pull up a video on Very Tasium, V-E-R-I-T-A-S-I-U-M", "Pull up a video on Veritasium"),
    ("Open Replit, R E P L I T", "Open Replit"),
    ("Open Rep Lit, R E P L I T", "Open Replit"),
    ("Look up Clark shoes, C-L-A-R-K-S shoes", "Look up Clarks shoes"),
    ("Look up Ug boots, U-G-G boots", "Look up Ugg boots"),
    ("Look up Cloud Flare, C-L-O-U-D-F-L-A-R-E, outage", "Look up Cloudflare, outage"),
    ("Search for Aldi, not A-L-D-O, A-L-D-I", "Search for Aldi"),
    ("Research Hubble telescope, H-U-B-B-L-E telescope, and make a note", "Research Hubble telescope, and make a note"),
    ("Is Quora down? Q-U-O-R-A", "Is Quora down?"),
    ("Look up the singer Beyonsay, B-E-Y-O-N-C-E", "Look up the singer Beyonce"),
    ("Look up Mark Ruffalo, Marc with a K", "Look up Mark Ruffalo"),
    ("Search for Nespresso, N-E-S-P-R-E-S-S-O pods", "Search for Nespresso pods"),
    ("Look up the word receive, R-E-C-E-I-V-E", "Look up the word receive"),
    ("Play R-E-S-P-E-C-T by Aretha Franklin", "Play Respect by Aretha Franklin"),  # was among those that stay at first
    ("Text Jon with an H that I'm here", "Text John that I'm here"),
]
FRESH_ALIKE = [
    "Look up the best TV, L-E-D or O-L-E-D", "Find a GPS, an SUV and a PDF", "Play Beethoven's symphony in C minor", "Look up plan B", "Set the thermostat in unit B-12",
    "Search for do-it-yourself bird houses", "What is the A-Team about?", "Look up H-1B visas", "Search for Coca-Cola",
    "Text Sam: ok, I, um, I can't", "Email Dr. J. P. Morgan", "Find J. K. Rowling's website", "Skip to part B", "Play a video with an A I voice",
    "Look up D.C. weather", "Find the 9 a.m. flight", "Look up the i-n-g ending", "I got a B minus on test A", "Write an essay on W. E. B. Du Bois",
    "Find a hotel with a view", "Search for a shirt with a V neck", "Order a cake with a K on it", "What's a-b if a is 3?", "Look up A1C levels",
    "Open tab A, then tab B, then tab C", "Look up M-theory", "Search for e e cummings", "Look up S.H.I.E.L.D.", "Click on a, then b",
]  # fmt: skip


def plain(text):
    return " ".join(re.findall(r"[\w'\u2019.+/&:=-]+", text.rstrip(" .?!"))).casefold()


@pytest.mark.parametrize(("said", "meant"), [*SEEN, *HELD, *FRESH])
def test_the_word_as_it_was_spelled(said, meant):
    assert plain(spelled_out(said)) == plain(meant)


@pytest.mark.parametrize("said", [*ALIKE, *ALIKE_HELD, *FRESH_ALIKE])
def test_what_is_no_spelling_stays(said):
    assert spelled_out(said) == said


def test_text_without_spelling_costs_nothing():
    long = "Search for a good water bottle and tell me what it costs, then put it in a note. " * 20
    began = time.perf_counter()
    for _ in range(100):
        assert spelled_out(long) is long
    assert time.perf_counter() - began < 0.5


@pytest.mark.parametrize("said", ["a-" * 1500, "A " * 1500, "L-A-R-Q " * 200, "um, " * 400 + "L-A-R-Q", " " * 1500 + "L-A-R-Q", "A.B" * 600])
def test_no_text_takes_long(said):
    began = time.perf_counter()
    spelled_out(said)
    assert time.perf_counter() - began < 1.0


class Reads:
    def __init__(self, line, wait=0.0):
        self.line, self.wait, self.asked = line, wait, 0

    async def stream(self, _messages, **_more):
        self.asked += 1
        await asyncio.sleep(self.wait)
        yield self.line


UNSURE = "Find a video about the Hue Beam vacuum, H-O-O-V-E-R"


@pytest.mark.parametrize(("line", "meant"), [
    ("Find a video about the Hoover vacuum", "Find a video about the Hoover vacuum"),
    ("Find a video about the Hue Beam vacuum", "Find a video about the Hue Beam vacuum, Hoover"),  # without the letters
    ("Delete the Hoover video", "Find a video about the Hue Beam vacuum, Hoover"),  # a word that nobody said
    ("Hoover", "Find a video about the Hue Beam vacuum, Hoover"), ("", "Find a video about the Hue Beam vacuum, Hoover"),
])  # fmt: skip
def test_the_model_is_believed_only_with_the_users_words(line, meant):
    model = Reads(line)
    assert asyncio.run(understood(UNSURE, lambda: model)) == meant and model.asked == 1


def test_the_model_is_not_asked_when_the_rule_knows():
    def never():
        raise AssertionError("asked")

    assert asyncio.run(understood("Search up LARC water bottle, L-A-R-Q water bottle", never)) == "Search up LARQ water bottle"
    assert asyncio.run(understood("Open YouTube", never)) == "Open YouTube"


def test_a_slow_model_or_none_at_all_is_no_trouble(monkeypatch):
    monkeypatch.setattr(spelled, "TIMEOUT_S", 0.05)
    assert "Hoover" in asyncio.run(understood(UNSURE, lambda: Reads("Find a video about the Hoover vacuum", 5)))

    def broken():
        raise RuntimeError("no key")

    assert "Hoover" in asyncio.run(understood(UNSURE, broken))


@pytest.mark.parametrize("spoken", [True, False])
def test_the_request_itself_is_put_right(monkeypatch, spoken):
    """Where a request comes in, said or typed: the task has the name as it was spelled."""
    from types import SimpleNamespace

    from qwenfall.config import Config
    from qwenfall.server.session import Session

    async def run():
        started = []

        async def heard(_pcm, _rate):
            return "Search up LARC water bottle, L-A-R-Q water bottle."

        async def send(_raw):
            return None

        session = Session(Config(provider="fake", decider="fake", stt="fake"), ws=SimpleNamespace(send=send))
        monkeypatch.setattr("qwenfall.server.session.make_stt", lambda *_: SimpleNamespace(transcribe=heard))
        monkeypatch.setattr("qwenfall.server.session.heard_speech", lambda *_: True)
        monkeypatch.setattr(type(session), "file_steps", lambda _self, text: started.append(text))
        try:
            if spoken:
                await session.listen(b"\x00\x20" * 2400)
            else:
                try:
                    await session.start(await heard(b"", 0), user=True)
                except Exception:
                    assert started
        finally:
            await session.close()
        return started

    assert asyncio.run(asyncio.wait_for(run(), 10)) == ["Search up LARQ water bottle."]
