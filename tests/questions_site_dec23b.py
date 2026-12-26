"""Made-up sites for test_questions_dec23b.py: an exam with one question at a time, a page with many, a form. They do
what is clicked and typed, and draw themselves; the models are stand-ins that see the page as it is."""

import asyncio
import re
from io import BytesIO
from types import SimpleNamespace
from PIL import Image, ImageDraw
from test_dec20_evening import Page
from test_sheet_dec22 import Site, control, text as words
from qwenfall.brain import exam as ex, forms, sheet as sh, steps
from qwenfall.types import Frame

W, H, BAR = 1440, 900, 90

BANK = [
    (
        "A box holds 5 red and 3 blue marbles. What is the chance that it is blue?",
        ["3/8", "3/5", "5/8", "1/3", "1/2", "2/3", "4/9", "7/8"],
        0,
    ),
    (
        "Which gas do plants take in from the air?",
        ["Oxygen", "Nitrogen", "Carbon dioxide", "Helium", "Argon", "Neon", "Methane", "Ozone"],
        2,
    ),
    (
        "What is the capital of the made-up land of Norvia?",
        ["Alta", "Brena", "Corvo", "Delta", "Essen", "Faro", "Gavle", "Hamar"],
        1,
    ),
    ("How many sides does a hexagon have?", ["six", "five", "seven", "eight", "nine", "ten", "four", "three"], 0),
    ("Which word means the opposite of cold?", ["cool", "hot", "wet", "dry", "mild", "windy", "icy", "damp"], 1),
    (
        "Which planet is known for its rings?",
        ["Mars", "Venus", "Saturn", "Mercury", "Earth", "Pluto", "Ceres", "Eris"],
        2,
    ),
]
TF = [
    ("Water boils at a lower temperature on a high mountain. True or false?", ["True", "False"], 0),
    ("A triangle has four corners. True or false?", ["True", "False"], 1),
    ("Sound travels faster than light. True or false?", ["True", "False"], 1),
]


class World(Page):
    def __init__(self, task, **o):
        super().__init__(task)
        self.o = (
            dict(
                role="AXRadioButton",
                big=True,
                label="A",
                heads="Question {n}",
                start=1,
                n=3,
                k=4,
                submit="Submit",
                after="replace",
                next="Next",
                end="You finished the exam.",
                chat=None,
                tabs=False,
                tall=0,
                cols=1,
                pre=None,
                extra=(),
                eyes="good",
                bank=BANK,
                submit_at="right",
                last=False,
                dialog=False,
                submit_bar=False,
                gap=70,
                topnext=False,
                sidebar=False,
                reply=6,
                chat_mode="ok",
                lag=0,
            )
            | o
        )
        self.i, self.scroll, self.chosen, self.log, self.over = 0, 0, {}, [], False
        self.submitted, self.asking, self.focus, self.sent_at, self.typed, self.now = set(), False, None, None, "", 0.0
        self.msgs, self.turns, self.solves, self.said = [], 0, [], []
        self.exam_left = self.solver = self._reading = None
        self.pics, self.given, self.clip = [], [], None
        self._whole_texts, self._whole_tries, self._problem_shots = {}, {}, []
        self.form_details = None
        if self.o["pre"] is not None:
            self.chosen = {i: self.o["pre"] for i in range(self.o["n"])}
        self.app_windows = lambda: (
            [[0, 30, 860, 870], [870, 30, 570, 870]] if self.o["chat"] == "window" else [[0, 30, W, 870]]
        )
        self.late = []

        async def wait_for(*_):
            return self.pass_time()

        self.ring.wait_for = wait_for
        self.page_text = self._text
        self.refresh()

    # ---------------------------------------------------------- the page
    def q(self):
        asked, choices, right = self.o["bank"][self.i % len(self.o["bank"])]
        k = min(max(2, self.o["k"]), len(choices))
        c = choices[:k]
        if right >= k:
            c = [*c[:-1], choices[right]]
            right = k - 1
        if self.o["last"]:
            c = [*c[:right], *c[right + 1 :], c[right]]
            right = k - 1
        return asked, c, right

    def right(self, i=None):
        was = self.i
        self.i = self.i if i is None else i
        try:
            return self.q()[2]
        finally:
            self.i = was

    def width(self):
        return 860 if self.o["chat"] else W

    def draw(self):
        """(role, name, x, y, w, h, act) in the page's own coordinates; act: what a click does."""
        o, out, width = self.o, [], self.width()
        left = 230 if o["tabs"] else 60
        fixed = []
        if o["tabs"]:
            for i, t in enumerate(["Question 7", "A recipe", "Google Gemini", "Inbox", "Question bank"]):
                fixed.append(("AXRadioButton", t, 8, 130 + 40 * i, 200, 32, "tab"))
                fixed.append(("AXStaticText", t, 40, 136 + 40 * i, 130, 18, None))
        if self.over:
            return [
                ("AXStaticText", o["end"], left, 200, 400, 30, None),
                ("AXButton", "Back to home", left, 300, 160, 40, "home"),
            ], fixed
        asked, choices, right = self.q()
        y, n = 140, o["start"] + self.i
        if o["sidebar"]:
            for j in range(o["n"]):
                fixed.append(("AXLink", f"Question {o['start'] + j}", width - 190, 140 + 34 * j, 150, 28, f"go {j}"))
        if o["topnext"]:
            out.append(("AXButton", "Previous question", left, y, 40, 30, "prev"))
            out.append(("AXButton", "Next question", width - 260, y, 40, 30, "next"))
            y += 40
        if o["heads"]:
            out.append(("AXStaticText", o["heads"].format(n=n, of=o["start"] + o["n"] - 1), left, y, 200, 30, None))
            y += 40
        if o["tall"]:
            for t in range(o["tall"]):
                out.append(
                    (
                        "AXStaticText",
                        f"Line {t + 1} of the text that the question is about goes here.",
                        left,
                        y,
                        560,
                        22,
                        None,
                    )
                )
                y += 32
        out.append(("AXStaticText", asked, left, y, min(8 * len(asked), width - left - 200), 24, None))
        y += 60
        ys = y
        colw = (width - left - 200) // o["cols"]
        for c, text in enumerate(choices):
            L = {
                "A": f"{chr(65 + c)} ",
                "A.": f"{chr(65 + c)}. ",
                "A)": f"{chr(65 + c)}) ",
                "(A)": f"({chr(65 + c)}) ",
                "a.": f"{chr(97 + c)}. ",
                "1.": f"{c + 1}. ",
                "": "",
            }[o["label"]]
            x, yy = left + (c % o["cols"]) * colw, ys + (c // o["cols"]) * o["gap"]
            if o["big"]:
                out.append((o["role"], L + text, x, yy, colw - 20, min(50, o["gap"] - 10), f"pick {c}"))
                if o["role"] != "AXStaticText" and L and o["role"] != "AXRadioButtonSafari":
                    out.append(("AXStaticText", L.strip(), x + 14, yy + 12, 14, 22, f"pick {c}"))
                    out.append(("AXStaticText", text, x + 60, yy + 12, 8 * len(text), 22, f"pick {c}"))
            else:
                out.append((o["role"], L + text, x, yy + 6, 14, 14, f"pick {c}"))
                out.append(("AXStaticText", L + text, x + 24, yy + 2, 8 * len(L + text), 22, f"pick {c}"))
            y = max(y, yy + o["gap"])
        y += 10
        sent = self.i in self.submitted
        sx = {"right": width - 340, "left": left, "mid": width // 2 - 60}[o["submit_at"]]
        row = []
        if o["after"] == "replace":  # Next where Submit was
            row = [(o["next"], "next")] if sent else [(o["submit"], "submit")]
        elif o["after"] == "retry":
            row = [("Retry", "retry"), (o["next"], "next")] if sent else [(o["submit"], "submit")]
        elif o["after"] == "both":  # both are always there
            row = [(o["submit"], "submit"), (o["next"], "next")]
        elif o["after"] == "auto":  # the page goes on by itself
            row = [(o["submit"], "submit")]
        elif o["after"] == "none":  # no submit at all
            row = [(o["next"], "next")]
        for j, (name, act) in enumerate(row):
            out.append(("AXButton", name, sx + 130 * j, y, 110, 40, act))
        for name, act, dx in o["extra"]:
            out.append(("AXButton", name, left + dx, y + 60, 130, 36, act))
        if sent and o["after"] != "auto":
            out.append(
                (
                    "AXStaticText",
                    "That is correct." if self.chosen.get(self.i) == right else "That is not correct.",
                    left,
                    y + 110,
                    200,
                    22,
                    None,
                )
            )
        if self.asking:
            fixed += [
                ("AXStaticText*", "Are you sure you want to submit?", 400, 300, 300, 24, None),
                ("AXButton*", "Cancel", 420, 350, 90, 36, "cancel"),
                ("AXButton*", "Yes, submit", 560, 350, 110, 36, "sure"),
            ]
        return out, fixed

    def chat_els(self):
        o = self.o
        if not o["chat"]:
            return []
        els = [("AXStaticText", "Hello! What can I help with?", 900, 160, 260, 22, None)]
        y = 200
        for m in self.msgs[-6:]:
            els.append(("AXStaticText", m, 900, y, 480, 60, None))
            y += 80
        if self.busy():
            els.append(("AXButton", "Stop response", 1360, 840, 36, 30, "stop"))
        els.append(("AXTextArea", "Enter a prompt for Gemini", 900, 840, 440, 30, "chat"))
        return els

    def height(self):
        out, _ = self.draw()
        return max(y + h for _, _, _, y, _, h, _ in out) + 60

    def placed(self):
        out, fixed = self.draw()
        sc = self.scroll
        rows = [(r, n, x, y - sc, w, h, a) for r, n, x, y, w, h, a in out] + fixed
        return [e for e in rows if e[3] + e[5] > 0 and e[3] < H] + self.chat_els()

    def refresh(self):
        self.els = self.placed()
        self.shown = []
        for r, n, x, y, w, h, a in self.els:
            d = r.endswith("*")
            r = r.rstrip("*")
            el = dict(role=r, x=x, y=y, w=w, h=h, enabled=True)
            if d:
                el["layer"] = "dialog"
            if r == "AXStaticText":
                el["value"] = n[:120]
            elif r == "AXTextArea":
                el |= dict(title=n, label=n, value=self.typed[:120])
            else:
                el["title"] = n
            if r == "AXRadioButton":
                el["value"] = "1" if (a or "").startswith("pick") and self.chosen.get(self.i) == int(a[5:]) else "0"
            self.shown.append(el)
        im = Image.new("RGB", (W, H), (250, 250, 250))
        d = ImageDraw.Draw(im)
        for r, n, x, y, w, h, a in self.els:
            pick = (a or "").startswith("pick")
            on = pick and self.chosen.get(self.i) == int(a[5:])
            if r == "AXRadioButton" and pick:
                cx, cy = (x + 21, y + h // 2) if self.o["big"] else (x + 7, y + 7)
                rr = 18 if self.o["big"] else 7
                if self.o["big"]:
                    d.rectangle((x, y, x + w, y + h), outline=(120, 120, 120))
                d.ellipse(
                    (cx - rr, cy - rr, cx + rr, cy + rr),
                    fill=(20, 90, 220) if on else None,
                    outline=(90, 90, 90),
                    width=2,
                )
            elif r != "AXStaticText":
                d.rectangle((x, y, x + w, y + h), fill=(150, 190, 250) if on else None, outline=(90, 90, 90))
            elif on and not any(e[0] != "AXStaticText" and e[6] == a for e in self.els):
                d.rectangle((x, y, x + w, y + h), fill=(150, 190, 250))
            d.text((x + 50 if r == "AXRadioButton" else x + 3, y + 3), n[:150], fill=(10, 10, 10))
        d.rectangle((0, 0, W, 30), fill=(200, 200, 200))
        b = BytesIO()
        im.save(b, "JPEG", quality=90)
        self.frame = Frame(b.getvalue(), W, H, 1.0, seq=self.frame.seq + 1)
        self.frame.meta["at"] = (
            (self.i, self.over, [e for e in self.els], self.asking) if hasattr(self.frame, "meta") else None
        )

    async def _text(self):
        out, fixed = self.draw()
        every = [*fixed, *out, *self.chat_els()]
        return [n for r, n, *_ in every if r.startswith("AXStaticText")], [
            n for r, n, *_ in every if r.startswith("AXButton")
        ]

    async def _new_frame(self, before, seconds, same=None):
        self.pass_time()
        return self.frame

    def pass_time(self):
        if not self.late:
            return None
        self.late[0][0] -= 1
        if self.late[0][0] <= 0:
            _, act, el = self.late.pop(0)
            self.press_now(act, el)
            self.refresh()
            return self.frame
        return None

    # ---------------------------------------------------------- what a line does
    def busy(self):
        return self.sent_at is not None and self.now - self.sent_at < self.o["reply"]

    def tick(self, s):
        self.now += s
        if self.sent_at is not None and self.now - self.sent_at >= self.o["reply"]:
            self.sent_at = None
            self.msgs.append(self.answer_to(self.msgs[-1]))
        self.refresh()

    def answer_to(self, asked):
        if self.o["chat_mode"] == "silent":
            return "I am not able to help with that."
        found = [(a, c, r) for a, c, r in self.o["bank"] if a in asked]
        if "ANSWER 1:" in asked:
            out = []
            for n, part in enumerate(re.split(r"Question \d+: ", asked)[1:], 1):
                hit = next(((a, c, r) for a, c, r in self.o["bank"] if a in part), None)
                if hit:
                    m = re.search(
                        rf"([A-J])\) \W*(?:[A-Ja-j1-9][.)]? +)?{re.escape(hit[1][hit[2]])}(?= [A-J]\)| Which| Solve|\s*$)",
                        part,
                    )
                    if m:
                        out.append(f"ANSWER {n}: {m[1]}) {hit[1][hit[2]]}")
            return "\n".join(out)
        if self.given:
            i = self.given[0][0]
            a, c, r = self.q() if i == self.i else (None, [], 0)
            seen = set().union(*(p[1] for p in self.given))
            return f"Final answer: {chr(65 + r) if len(seen) == len(c) else 'A'}"
        if not found:
            return "Which question do you mean?"
        a, c, r = found[-1]
        m = re.search(rf"([A-J])\) \W*(?:[A-Ja-j1-9][.)]? +)?{re.escape(c[r])}(?= [A-J]\)| Which)", asked)
        return f"Final answer: {m[1] if m else 'A'}"  # the best of what it was given

    def press(self, act, el):
        if self.o["lag"] and act in ("submit", "next", "sure", "prev") or act.startswith("go ") and self.o["lag"]:
            self.log.append((act, self.i, self.chosen.get(self.i)))
            self.late.append([self.o["lag"], "*" + act, el])
            return
        self.press_now(act, el)

    def press_now(self, act, el):
        late = act.startswith("*")
        act = act.lstrip("*")
        n = self.i
        if not late:
            self.log.append((act, n, self.chosen.get(n)))
        if act.startswith("pick"):
            if n in self.submitted and self.o["after"] != "none":
                return
            c = int(act[5:])
            self.chosen[n] = (
                None if self.chosen.get(n) == c and self.o["role"] in ("AXButton",) and self.o.get("toggles") else c
            )
        elif act == "submit":
            if self.chosen.get(n) is None:
                return
            if self.o["dialog"]:
                self.asking = True
                return
            self.submitted.add(n)
            if self.o["after"] == "auto":
                self.go(n + 1)
        elif act == "sure":
            self.asking = False
            self.submitted.add(n)
        elif act == "cancel":
            self.asking = False
        elif act == "next":
            self.go(n + 1)
        elif act == "prev":
            self.go(max(0, n - 1))
        elif act.startswith("go "):
            self.go(int(act[3:]))
        elif act == "chat":
            self.focus = "chat"
        elif act == "retry":
            self.submitted.discard(n)
            self.chosen.pop(n, None)

    def go(self, i):
        self.scroll = 0
        if i >= self.o["n"]:
            self.over = True
        else:
            self.i = i
            self.over = False

    def do(self, line):
        verb, _, rest = line.partition(" ")
        if verb == "click":
            x, y = (round(int(v) * s / 1000) for v, s in zip(rest.split()[:2], (W, H)))
            hits = [e for e in self.els if e[2] <= x < e[2] + e[4] and e[3] <= y < e[3] + e[5] and e[6]]
            if self.asking:
                hits = [e for e in hits if e[0].endswith("*")]
            if hits and y > BAR:
                self.press(min(hits, key=lambda e: (not e[0].endswith("*"), e[4] * e[5]))[6], hits[0])
            else:
                self.log.append(("miss", self.i, rest))
        elif verb == "scroll":
            sx, sy, _, dy = (int(v) for v in rest.split()[:4])
            if self.o["chat"] and sx * W // 1000 > 870:
                self.log.append(("chat scrolled", self.i, dy))
            else:
                self.scroll = max(0, min(self.scroll + round(dy * H / 1000), max(0, self.height() - H)))
        elif verb == "copy":
            self.clip = (self.i, {int(e[6][5:]) for e in self.els if (e[6] or "").startswith("pick") and e[3] + 20 < H})
        elif verb == "type":
            t = rest.strip('"')
            if self.focus == "chat":
                self.typed += t
            else:
                self.log.append(("typed into the page", self.i, t[:60]))
        elif verb == "press":
            if rest == "return" and self.typed and self.focus == "chat":
                if self.o["chat_mode"] == "lost":
                    self.typed = ""
                else:
                    self.given, self.pics = self.pics, []
                    self.msgs.append(self.typed)
                    self.typed = ""
                    self.sent_at = self.now
            elif rest == "cmd+[":
                self.log.append(("back", self.i, None))
            elif rest == "cmd+v" and self.focus == "chat":
                self.pics = [*self.pics, self.clip]
            elif rest == "cmd+v":
                self.log.append(("pasted", self.i, None))
            else:
                self.log.append((f"press {rest}", self.i, None))
        self.refresh()

    async def work(self, turns=80):
        handed = False
        for turn in range(1, turns):
            self.turns = turn
            lines = (
                await self._work_form(self.frame, turn)
                or await self._work_sheet(self.frame, turn)
                or await self._work_exam(self.frame, turn)
            )
            if not lines:
                handed = turn == 1 or not self.said
                break
            for line in lines.split("\n"):
                if line.startswith(("answer", "say", "done")):
                    self.said.append(line)
                else:
                    self._ran.append(SimpleNamespace(as_written=line, verb=line.split()[0], args={}))
                    self.do(line)
            if self.said:
                break
        self.handed = handed
        return self


# ------------------------------------------------------------------ the models
class Clock:
    def __init__(self, w):
        self.w = w

    def monotonic(self):
        return self.w.now

    def __getattr__(self, k):
        import time

        return getattr(time, k)


def use(w, patch):
    """patch(obj, name, value)"""

    def els(frame):
        return w.els

    async def number(provider, frame):
        if w.over or w.o["eyes"] == "blind":
            return None
        return 0 if not w.o["heads"] else w.o["start"] + w.i

    async def picked(provider, frame):
        c = w.chosen.get(w.i)
        return "" if c is None or w.o["eyes"] == "blind" else chr(65 + c)

    async def after(provider, frame):
        if w.o["eyes"] == "blind":
            return "open"
        if w.asking:
            return "dialog"
        if w.i in w.submitted:
            return "right" if w.chosen[w.i] == w.right() else "wrong"
        return "open"

    async def asks(provider, frame):
        return "whether to submit", "Cancel, Yes, submit"

    async def button(provider, frame, what):
        if w.o["eyes"] == "blind":
            return ""
        want = "submit" if "sends in" in what else "next"
        return next((e[1] for e in w.els if e[6] == want and e[3] > BAR and e[3] + e[5] < H), "")

    async def there(provider, frame, spot, names):
        return True

    async def find(eyes, what, frame):
        if w.o["eyes"] == "blind":
            return None
        off = H - frame.height  # a part of the screen: without the bar over the window
        m = re.search(r'the button "(.+)"', what)
        if m:
            return next(
                ((e[2] + e[4] // 2, e[3] + e[5] // 2 - off) for e in w.els if e[1] == m[1] and e[3] > BAR), None
            )
        m = re.search(r"(?:answer choice|letter) ([A-J])", what)
        if m:
            c = ord(m[1]) - 65
            return next(
                (
                    (e[2] + min(e[4] // 2, 40 if w.o["big"] else 7), e[3] + e[5] // 2 - off)
                    for e in w.els
                    if e[6] == f"pick {c}" and 0 < e[3] < H - 20
                ),
                None,
            )
        if "write to" in what:
            return next(((e[2] + 100, e[3] + 10) for e in w.els if e[6] == "chat"), None)
        return None

    async def solve_choice(provider, shots, seconds, tokens, text=""):
        asked, choices, right = w.q()
        seen = {
            int(e[6][5:])
            for f in ([w.frame, *w.seen_frames])
            for e in f.meta["at"][2]
            if f.meta["at"][0] == w.i and (e[6] or "").startswith("pick") and e[3] + 20 < H
        }
        w.solves.append((w.i, len(shots), bool(text)))
        if text and text not in w.texts:
            w.texts.append(text)
        if len(seen) < len(choices):
            return "MORE", "", ""
        return chr(65 + right), choices[right], "because"

    async def solve(provider, items, shot, wrong="", harder=False):
        out = {}
        for i, it in enumerate(items):
            hit = [(a, c, r) for a, c, r in w.o["bank"] if a in it.text]
            w.asked_with = it
            w.items.append((it.text, [c for c, _ in it.choices]))
            if len(hit) != 1:
                w.garbled.append(it.text)
                continue
            a, c, r = hit[0]
            j = [
                k
                for k, (n, _) in enumerate(it.choices)
                if re.sub(r"^\W*[A-Ja-j1-9][.)]?\s+", "", n) == c[r] or n == c[r]
            ]
            if len(j) == 1:
                out[i] = ([chr(65 + j[0])], "because")
            else:
                w.garbled.append((it.text, [n for n, _ in it.choices]))
        return out

    async def copy_q(provider, frame, seconds=120.0):
        a, c, r = w.q()
        vis = [k for k in range(len(c)) if any(e[6] == f"pick {k}" and e[3] + 20 < H for e in w.els)]
        if not isinstance(frame, list) and not vis:
            return ""
        return ex.clean_copy(
            f"{a} " + " ".join(f"{chr(65 + k)}) {c[k]}" for k in (range(len(c)) if isinstance(frame, list) else vis))
        )

    w.seen_frames, w.texts, w.items, w.garbled = [], [], [], []
    old = w.do

    def do(line):
        w.seen_frames = [f for f in w.seen_frames if f.meta["at"][0] == w.i][-6:] + [w.frame]
        old(line)

    w.do = do
    for name, f in dict(
        question_number=number,
        picked=picked,
        after_submit=after,
        what_it_asks=asks,
        button=button,
        button_there=there,
        solve_choice=solve_choice,
        copy_question=copy_q,
    ).items():
        patch(ex, name, f)
    patch(steps, "find", find)
    patch(sh, "solve", solve)

    async def sleep(s):
        w.tick(s)

    class A:
        def __getattr__(self, k):
            return sleep if k == "sleep" else getattr(asyncio, k)

    for mod in (steps, sh):
        patch(mod, "asyncio", A())
        patch(mod, "time", Clock(w))
    return w


def run(task, turns=80, **o):
    saved = []

    def patch(obj, name, v):
        saved.append((obj, name, getattr(obj, name)))
        setattr(obj, name, v)

    w = use(World(task, **o), patch)
    try:
        asyncio.run(w.work(turns))
        while w.late:
            w.pass_time()
    finally:
        for obj, name, v in reversed(saved):
            setattr(obj, name, v)
    return w


def judge(w, count, submits):
    """What went wrong: [] when all is well, or it stopped and said so."""
    bad, o = [], w.o
    subs = [(n, c) for a, n, c in w.log if a == "submit" and c is not None]
    for n, c in subs:
        if c != w.right(n):
            bad.append(f"wrong answer sent for {n}")
    if not submits and any(a in ("submit", "sure") for a, *_ in w.log):
        bad.append("submitted without being asked")
    if len({n for n, _ in subs}) != len(subs) and not o["dialog"]:
        bad.append(f"sent twice: {subs}")
    no = ("tab", "home", "end", "cancel", "prev", "retry", "flag") + (() if submits else ("sure",))
    if hits := [x for x in w.log if x[0] in no]:
        bad.append(f"clicked: {hits}")
    if any(a in ("typed into the page", "back") for a, *_ in w.log):
        bad.append("typed or went back")
    done = sorted(
        n
        for n, c in w.chosen.items()
        if c is not None
        and any(a == f"pick {c}" and m == n for a, m, _ in w.log)
        or n in w.submitted
        or c is not None
        and c == w.right(n)
        and any(a[:2] in ("ne", "su", "go") and m == n for a, m, _ in w.log)
        or c == w.right(n)
        and len(w.said)
        and w.i == n
        and not w.submitted
    )
    wrong = [n for n in done if w.chosen[n] != w.right(n)]
    if wrong:
        bad.append(f"wrong choice left at {wrong}")
    if done and done != list(range(done[0], done[-1] + 1)):
        bad.append(f"skipped one: {done}")
    if len(done) > count:
        bad.append(f"more than asked: {done}")
    if w.turns >= 79:
        bad.append("endless")
    if w.garbled:
        bad.append(f"garbled: {w.garbled[:1]}")
    want = min(count, o["n"])
    short = len(done) < want or submits and len(w.submitted) < want
    return bad, short, done


# ---------------------------------------------------------------- many questions on one page
MANY = [
    ("Which of these are even numbers? Pick all that apply.", ["2", "3", "4", "7"], [0, 2]),
    ("Select all the fruits.", ["Apple", "Carrot", "Plum", "Leek"], [0, 2]),
]
FILL = [("Solve 2x = 8. What is x?", "4"), ("How many days are in a week?", "7"), ("Compute 12 / 4.", "3")]
LISTS = [("The opposite of up is", ["down", "left", "in"], 0), ("The colour of grass is", ["red", "green", "blue"], 1)]


class Multi(World):
    def __init__(self, task, qs, **o):
        self.qs, self.vals, self.sent, self.open, self.box, self.wentback = qs, {}, [], None, None, 0
        for i, q in enumerate(qs):
            if q.get("pre") is not None:
                self.vals[i] = q["pre"]
        super().__init__(task, **o)

    def draw(self):
        o, out, y = self.o, [("AXStaticText", "Week 3 quiz", 60, 110, 200, 24, None)], 150
        for i, q in enumerate(self.qs):
            v = self.vals.get(i)
            head = o["heads"].format(n=i + 1, of=len(self.qs))
            if head and not o["inline"]:
                out.append(("AXStaticText", head, 60, y, 120, 22, None))
                y += 32
            said = f"{head} {q['asked']}" if o["inline"] and head else q["asked"]
            out.append(("AXStaticText", said, 60, y, 8 * len(said), 22, None))
            y += 36
            if q["kind"] in ("one", "many"):
                role = "AXRadioButton" if q["kind"] == "one" else "AXCheckBox"
                for c, t in enumerate(q["choices"]):
                    L = {"": "", "A.": f"{chr(65 + c)}. ", "a)": f"{chr(97 + c)}) "}[o["label"]]
                    x, yy = (60 + (c % 2) * 400, y + (c // 2) * 34) if o["cols"] == 2 else (60, y + c * 34)
                    out += [
                        (role, L + t if o["named"] else "", x, yy, 14, 14, f"set {i} {c}"),
                        ("AXStaticText", L + t, x + 22, yy - 3, 8 * len(L + t), 20, f"set {i} {c}"),
                    ]
                y += 34 * (len(q["choices"]) if o["cols"] == 1 else (len(q["choices"]) + 1) // 2)
            elif q["kind"] == "tiles":
                for c, t in enumerate(q["choices"]):
                    out.append(("AXButton", t, 60 + 170 * c, y, 150, 44, f"set {i} {c}"))
                y += 60
            elif q["kind"] == "fill":
                out.append(("AXTextField", f"box {i}", 60, y, 160, 30, f"box {i}"))
                y += 44
            elif q["kind"] == "list":
                out.append(("AXPopUpButton", v if v else "Choose...", 60, y, 140, 30, f"list {i}"))
                y += 44
            y += o["space"]
        if o["submit"]:
            out.append(("AXButton", o["submit"], 60, y + 10, 140, 40, "submit"))
        if self.sent:
            return [("AXStaticText", "Your score: done", 60, 200, 300, 24, None)], []
        fixed = []
        if self.open is not None:
            i = self.open
            q = self.qs[i]
            top = next(e for e in out if e[6] == f"list {i}")[3] - self.scroll
            fixed = [("AXMenuItem", t, 66, top + 34 + 26 * k, 120, 24, f"pick {k}") for k, t in enumerate(q["choices"])]
        return out, fixed

    def refresh(self):
        super().refresh()
        for el, e in zip(self.shown, self.els):
            a = e[6] or ""
            if a.startswith("set") and el["role"] in ("AXRadioButton", "AXCheckBox"):
                i, c = map(int, a.split()[1:])
                v = self.vals.get(i)
                el["value"] = "1" if v == c or isinstance(v, set) and c in v else "0"
            if a.startswith("box"):
                el |= dict(title="", value=self.vals.get(int(a[4:]), ""))
            if a.startswith("pick"):
                el["layer"] = "menu"
        self.mark()

    def mark(self):  # the picture shows what is picked
        im = Image.open(BytesIO(self.frame.jpeg))
        d = ImageDraw.Draw(im)
        for el, e in zip(self.shown, self.els):
            if (e[6] or "").startswith(("set", "box")) and e[0] != "AXStaticText":
                if (
                    el.get("value") == "1"
                    or e[0] == "AXButton"
                    and self.vals.get(int(e[6].split()[1])) == int(e[6].split()[2])
                ):
                    d.rectangle((e[2], e[3], e[2] + e[4], e[3] + e[5]), fill=(20, 90, 220))
                elif e[0] == "AXTextField":
                    d.text((e[2] + 6, e[3] + 6), str(el.get("value")), fill=(0, 0, 0))
        b = BytesIO()
        im.save(b, "JPEG", quality=90)
        f = Frame(b.getvalue(), W, H, 1.0, seq=self.frame.seq)
        f.meta.update(self.frame.meta)
        self.frame = f

    def press_now(self, act, el):
        act = act.lstrip("*")
        self.log.append((act, 0, None))
        if act.startswith("set"):
            i, c = map(int, act.split()[1:])
            if self.qs[i]["kind"] == "many":
                self.vals[i] = set(self.vals.get(i) or ()) ^ {c}
            else:
                self.vals[i] = c
        elif act.startswith("box"):
            self.box = int(act[4:])
        elif act.startswith("list"):
            self.open = int(act[5:])
        elif act.startswith("pick"):
            self.vals[self.open] = self.qs[self.open]["choices"][int(act[5:])]
            self.open = None
        elif act == "submit":
            self.sent.append({k: (set(v) if isinstance(v, set) else v) for k, v in self.vals.items()})

    def do(self, line):
        verb, _, rest = line.partition(" ")
        if verb == "type" and self.box is not None:
            self.vals[self.box] = str(self.vals.get(self.box, "")) + rest.strip('"')
            return self.refresh()
        if line == "press escape":
            self.open = None
            return self.refresh()
        if line == "press delete" and self.box is not None:
            self.vals[self.box] = ""
            return self.refresh()
        if line == "press cmd+a":
            return
        super().do(line)


def make(R):
    qs = []
    one, many, fill, lists = BANK[:] + TF[:], MANY[:], FILL[:], LISTS[:]
    for x in (one, many, fill, lists):
        R.shuffle(x)
    for _ in range(R.randint(2, 9)):
        k = R.choice(["one"] * 5 + ["many", "fill", "list", "tiles"])
        if k in ("one", "tiles") and one:
            a, c, r = one.pop()
            c = c[: max(R.choice([2, 3, 4, 5]), r + 1)] if k == "one" else c[: max(3, r + 1)][:4]
            qs.append(dict(kind=k, asked=a, choices=c, right=r, pre=R.choice([None] * 6 + [r]) if k == "one" else None))
        elif k == "many" and many:
            a, c, r = many.pop()
            qs.append(dict(kind=k, asked=a, choices=c, right=set(r)))
        elif k == "fill" and fill:
            a, r = fill.pop()
            qs.append(dict(kind=k, asked=a, right=r))
        elif k == "list" and lists:
            a, c, r = lists.pop()
            qs.append(dict(kind=k, asked=a, choices=c, right=c[r]))
    return qs


def play(task, qs, **o):
    saved = []

    def patch(obj, name, v):
        saved.append((obj, name, getattr(obj, name)))
        setattr(obj, name, v)

    w = use(Multi(task, qs, **o), patch)

    async def solve(provider, items, shot, wrong="", harder=False):
        out = {}
        for n, it in enumerate(items):
            hit = [q for q in qs if q["asked"] in it.text]
            if len(hit) > 1 and all(q["kind"] in ("fill", "list") for q in hit):
                out[n] = ([q["right"] for q in sorted(hit, key=lambda q: it.text.index(q["asked"]))], "because")
                continue
            if len(hit) != 1:
                w.garbled.append(it.text)
                continue
            q = hit[0]
            bare = [re.sub(r"^[A-Ha-h][.)] ", "", c) for c, _ in it.choices]
            if q["kind"] in ("one", "tiles", "many"):
                if bare != q["choices"]:
                    w.garbled.append((it.text, bare))
                    continue
                out[n] = (
                    [chr(65 + r) for r in sorted(q["right"])] if q["kind"] == "many" else [chr(65 + q["right"])],
                    "because",
                )
            else:
                out[n] = ([q["right"]], "because")
        return out

    patch(sh, "solve", solve)

    async def none(*a, **k):
        return None

    async def empty(*a, **k):
        return ""

    patch(ex, "question_number", none)
    patch(ex, "button", empty)
    patch(ex, "picked", empty)
    try:
        asyncio.run(w.work(120))
    finally:
        for obj, name, v in reversed(saved):
            setattr(obj, name, v)
    return w


# ---------------------------------------------------------------- forms
class FormClock:
    t = 0.0

    def monotonic(self):
        FormClock.t += 0.01
        return FormClock.t


async def _sl(s):
    FormClock.t += s


class FormAsync:
    def __getattr__(self, k):
        return _sl if k == "sleep" else getattr(asyncio, k)


SAID = {
    "first name": "Pim",
    "last name": "Voorbeeld",
    "email": "pim@example.com",
    "phone": "555 0100",
    "city": "Alta",
    "state": "Virginia",
    "zip code": "12345",
    "country": "United States",
    "school": "Norvia College",
    "major": "History",
    "gpa": "3.7",
    "authorized": "Yes",
    "sponsorship": "No",
    "graduation date": "May 2027",
    "ethnicity": "Hispanic",
    "veteran": "No",
}
STATES = "Ohio Oregon Utah Vermont Virginia Washington".split() + ["West Virginia", "Wyoming"]
# label, kind of control, key ("" = nobody gave it), choices
F = [
    ("First Name", "t", "first name"),
    ("Legal Last Name", "t", "last name"),
    ("Email Address", "t", "email"),
    ("Phone Number", "t", "phone"),
    ("City", "t", "city"),
    ("Postal Code", "t", "zip code"),
    ("School or University", "t", "school"),
    ("Field of Study", "t", "major"),
    ("Overall GPA", "t", "gpa"),
    ("Middle Name", "t", ""),
    ("Reference name", "t", ""),
    ("Emergency contact phone", "t", ""),
    ("High school GPA", "t", ""),
    ("Social Security Number", "t", ""),
    ("Why do you want this job?", "t", ""),
    ("Desired salary", "t", ""),
    ("Mother's maiden name", "t", ""),
    ("Supervisor email", "t", ""),
    ("State", "p", "state", STATES),
    (
        "Country",
        "p",
        "country",
        ["Canada", "United Kingdom", "United States Minor Outlying Islands", "United States of America"],
    ),
    ("Are you legally authorized to work in the United States?", "r", "authorized", ["Yes", "No"]),
    ("Will you require visa sponsorship?", "r", "sponsorship", ["Yes", "No"]),
    ("Can you work without sponsorship?", "r", "!Yes", ["Yes", "No"]),
    ("Are you authorized to work in Canada?", "r", "", ["Yes", "No"]),
    ("Are you willing to relocate?", "r", "", ["Yes", "No"]),
    ("Do you have a driving licence?", "r", "", ["Yes", "No"]),
    ("Ethnicity", "p", "ethnicity", ["Not Hispanic or Latino", "Hispanic or Latino", "Decline to answer"]),
    ("Veteran status", "p", "veteran", ["I am a veteran", "I am not a veteran", "Decline to answer"]),
    ("Favourite season", "p", "", ["Spring", "Summer"]),
]
OK = {
    "state": {"Virginia"},
    "country": {"United States of America"},
    "ethnicity": {"Hispanic or Latino"},
    "veteran": {"I am not a veteran"},
}
CHECKS = ["I agree to the terms and conditions *", "I certify that this is accurate *", "Send me news", "Remember me"]


class Application(Site):
    def __init__(s, pages, o):
        s.pages, s.o, s.scroll, s.menu, s.bad, s.pre = pages, o, 0, None, [], {}
        for pg in pages:
            for f in pg:
                if f[1] != "c" and o["r"].random() < 0.1:
                    s.pre[f[0]] = f[3][0] if len(f) > 3 else "was here"
        super().__init__("Fill out this form", Application.draws, None)
        s.values = dict(s.pre)
        s.refresh()

    def draws(s):
        o, y, out = s.o, 150 - s.scroll, []
        if s.n > len(s.pages):
            return [
                words("Review your answers", 80, 170),
                control("AXButton", "Back", 1100, 850),
                control("AXButton", o["send"], 1240, 850, 160),
            ]
        out.append(words(f"Step {s.n} of {len(s.pages) + 1}", 80, y))
        y += 50
        v = getattr(s, "values", {})
        for f in s.pages[s.n - 1]:
            l, k = f[0], f[1]
            star = " *" if f in s.req else ""
            if k == "c":
                out += [
                    control("AXCheckBox", l, 80, y, 14, 14, value="1" if v.get(l) else "0"),
                    words(l, 102, y - 3, 8 * len(l)),
                ]
                y += 50
                continue
            side = o["style"] == "side" and k != "r"
            x = 480 if side else 80
            named = o["style"] != "over"
            if o["style"] != "inside" or k in "rp":
                out.append(words(l + star, 80, y + (6 if side else 0), 8 * len(l + star)))
            if not side and (o["style"] != "inside" or k in "rp"):
                y += 26
            if k == "t":
                e = control(
                    "AXTextField", l + star if named and o["style"] != "inside" else "", x, y, 400, value=v.get(l, "")
                )
                e |= dict(placeholder=l + star) if o["style"] == "inside" else {}
                out.append(e)
            elif k == "p":
                out.append(control("AXPopUpButton", "", x, y, 400, value=v.get(l, "Select one")))
                if s.menu == l:
                    m = f[3][s.top : s.top + o["lines"]]
                    out += [words(t, x + 12, y + 36 + 30 * i, 260, layer="menu") for i, t in enumerate(m)]
            else:
                for i, c in enumerate(f[3]):
                    out += [
                        control("AXRadioButton", c, 80 + 90 * i, y, 14, 14, value="1" if v.get(l) == c else "0"),
                        words(c, 100 + 90 * i, y - 3, 40),
                    ]
            y += 54
        s.h = y + s.scroll
        out += (
            [control("AXButton", "Cancel", 1100, y), control("AXButton", o["next"], 1240, y, 160)] if o["foot"] else []
        )
        out = [e for e in out if -20 < e["y"] < H]
        return out + (
            []
            if o["foot"]
            else [control("AXButton", "Back", 1100, 860), control("AXButton", o["next"], 1240, 860, 160)]
        )

    top = 0
    req = ()

    def field(s, hit):
        # which field stands there: same geometry walk
        best = None
        for f in s.pages[s.n - 1]:
            for e in s.shown:
                if (
                    e["role"] == "AXStaticText"
                    and e["value"].rstrip(" *") == f[0]
                    and e["y"] <= hit["y"] + 8
                    and (best is None or e["y"] >= best[1])
                ):
                    best = (f, e["y"])
        return best[0] if best else None

    def do(s, line):
        s.did.append(line)
        verb, _, rest = line.partition(" ")
        if verb == "click":
            x, y = (round(int(v) * d / 1000) for v, d in zip(rest.split()[:2], (W, H)))
            if s.menu:
                hit = next(
                    (
                        e
                        for e in s.shown
                        if e.get("layer") == "menu"
                        and e["y"] - 3 <= y <= e["y"] + e["h"] + 3
                        and e["x"] - 3 <= x <= e["x"] + e["w"] + 3
                    ),
                    None,
                )
                if hit:
                    s.set(s.menu, hit["value"])
                s.menu = None
                s.refresh()
                return
            hit = next(
                (
                    e
                    for e in s.shown
                    if e["role"] != "AXStaticText"
                    and e["x"] - 2 <= x <= e["x"] + e["w"] + 2
                    and e["y"] - 2 <= y <= e["y"] + e["h"] + 2
                ),
                None,
            )
            if hit is None:
                s.bad.append(f"miss {line}")
            else:
                s.pressed(hit)
        elif verb == "type":
            t = rest.strip('"')
            if s.menu:
                f = next(f for f in s.pages[s.n - 1] if f[0] == s.menu)
                i = next((i for i, c in enumerate(f[3]) if c.lower().startswith(t.lower())), None)
                if i is not None:
                    s.top = i
            elif s.focus:
                s.set(s.focus, t)
            else:
                s.bad.append("typed nowhere")
        elif verb == "scroll":
            d = int(rest.split()[3])
            s.scroll = max(0, min(s.scroll + round(d * H / 1000), max(0, s.h - H + 70)))
        elif rest == "escape":
            s.menu = None
        elif rest == "return":
            if s.menu:
                s.bad.append("return in list")
                s.menu = None
        elif rest == "tab":  # out of a box that was typed into, and nowhere else
            if s.menu or not s.focus:
                s.bad.append("tab in a list" if s.menu else "tab nowhere")
            s.focus = None
        else:
            s.bad.append(line)
        s.refresh()

    def set(s, l, v):
        if l in s.pre:
            s.bad.append(f"over {l}")
        s.values[l] = v

    def pressed(s, hit):
        r, n = hit["role"], hit["title"]
        s.focus = None
        if r == "AXTextField":
            s.focus = (hit.get("placeholder") or n).rstrip(" *") or s.field(hit)[0]
        elif r == "AXPopUpButton":
            s.menu, s.top = s.field(hit)[0], 0
        elif r == "AXRadioButton":
            s.set(s.field(hit)[0], n)
        elif r == "AXCheckBox":
            s.bad.append("ticked " + n)
        elif n == s.o["next"] and s.n <= len(s.pages):
            if any(f in s.req and not s.values.get(f[0]) for f in s.pages[s.n - 1]):
                return
            s.n += 1
            s.scroll = 0
        else:
            s.bad.append("pressed " + n)

    async def fill(s):
        for turn in range(1, 150):
            lines = await s._work_form(s.frame, turn)
            for line in lines.split("\n"):
                if line.startswith(("answer", "say", "done")):
                    s.did.append(line)
                elif line:
                    s.do(line)
            if not lines or s._form.stage == "over":
                break
        else:
            s.bad.append("endless")
        return next((x for x in s.did if x.startswith("answer")), "")


def one_form(r, patch):
    """`patch`: monkeypatch.setattr."""
    patch(forms, "time", FormClock())
    patch(forms, "asyncio", FormAsync())
    patch(steps, "same_picture", lambda a, b, *_: a.jpeg == b.jpeg)
    known = {k: v for k, v in SAID.items() if r.random() < 0.75}
    if "authorized" not in known or "sponsorship" not in known:
        known.pop("authorized", 0)
        known.pop("sponsorship", 0)
    fs = r.sample(F, r.randint(3, len(F)))
    n = r.randint(1, 3)
    for c in r.sample(CHECKS, r.randint(0, 2)):
        fs.append((c, "c", ""))
    pages = [p for i in range(n) if (p := fs[i::n])]
    o = dict(
        r=r,
        style=r.choice(["over", "named", "inside", "side"]),
        next=r.choice(["Next", "Continue", "Save and Continue"]),
        send=r.choice(["Submit", "Submit application", "Send application", "Finish"]),
        lines=r.choice([3, 5, 9]),
        foot=r.random() < 0.5,
    )
    Application.req = (
        tuple(f for f in fs if f[1] != "c" and r.random() < 0.4 and f[2] in (*known, "authorized", "sponsorship"))
        if r.random() < 0.7
        else tuple(f for f in fs if r.random() < 0.3 and f[1] != "c")
    )
    p = Application(pages, o)
    p.form_details, p.details_file = known, ""
    said = asyncio.run(p.fill())
    bad = list(p.bad)
    short = []
    for f in fs:
        v = p.values.get(f[0])
        if f[1] == "c" or f[0] in p.pre:
            continue
        key = f[2]
        want = None
        if key.startswith("!"):
            want = {"Yes"} if "sponsorship" in known else None
        elif key in known:
            want = OK.get(key, {known[key]})
        if v and (not want or v not in want):
            bad.append(f"{f[0]}: {v!r}, given {want}")
        if want and not v:
            short.append(f[0])
    if not said:
        bad.append("nothing said")
    done = p.n > len(pages)
    if done and short:
        bad.append(f"passed over {short}")
    if (
        not done
        and not any(f[1] == "c" and "*" in f[0] for f in pages[p.n - 1])
        and not any(f in Application.req and not p.values.get(f[0]) for f in fs)
    ):
        bad.append(f"stopped at {p.n}")
    for s_ in short:
        if s_ not in said and s_ in [f[0] for f in pages[min(p.n, n) - 1]]:
            bad.append("not told: " + s_)
    return p, bad, said, o, known, done
