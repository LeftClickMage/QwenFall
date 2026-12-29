"""Whose name was meant, when speech wrote it down wrong: "Orlin Vaxi" for Orlin Vacsi.

The owner, 28 December: an unusual surname was heard as another word, and the person was not found. "Type the name out and
find the name that is most like it? But make it FAST." So no picture and no model: the names that Messages lists are compared
by how they sound (`best`), its search is asked for short beginnings of the name (`beginnings`), and what the user
confirmed is kept on this Mac (`HeardNames`). Two people who are alike, or a weak likeness, are asked about, never guessed.
"""

from __future__ import annotations

import json
import os
import re
import time
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

FILE = "heard-names.json"
KEPT = 200
ASK_S = 180.0  # so long "yes" or a name answers the question who was meant
SURE, SURE_PART, LEAD, NEAR = 0.88, 0.82, 0.1, 0.62

# Written as a name that is that common, it was most likely heard right: another one is asked about ("Jon" is not Joan).
_COMMON = frozenset(
    "aaron abby adam aidan alan albert alex alice alicia allison amanda amber amy andrea andrew angela anna anne anthony ariel arthur ashley austin barbara beth ben benjamin betty bill bob brad brandon brenda brian"
    " brittany bruce bryan caleb cameron carl carla carlos carol caroline carter casey catherine chad charles charlie charlotte chloe chris christian christina christine cindy claire clara cody cole colin connor corey craig"
    " crystal curtis cynthia dale dan dana daniel danielle dave david dawn dean deborah denise dennis derek diana diane don donald donna dora doris dorothy doug dylan ed eddie edward elaine eli elijah elizabeth ella ellen emily emma eric"
    " erica erin ethan eugene eva evan evelyn faith felix frank fred gabriel gary gavin george gina glenn grace grant greg hailey hannah harold harry heather heidi helen henry holly howard ian isaac isabel jack jackson jacob jade jake"
    " james jamie jan jane janet janice jared jasmine jason jay jean jeff jen jenna jennifer jenny jeremy jerry jesse jessica jill jim joan joe joel john jon jonathan jordan jose joseph josh joshua joyce juan judith judy julia julian"
    " julie justin karen karl kate katherine kathy katie kayla keith kelly ken kenneth kevin kim kyle lance larry laura lauren leah lee leo leon leslie levi liam lily linda lisa logan lori louis lucas lucy luis luke lynn madison marc marcus maria"
    " marie marilyn mark martha martin mary mason matt matthew max megan melissa mia michael michelle miguel mike molly monica morgan nancy naomi natalie nathan neil nicholas nick nicole nina noah nora norma olivia oscar owen pamela"
    " pat patricia patrick paul paula peggy peter phil philip rachel ralph randy ray rebecca renee rich richard rick rita rob robert robin roger ron ronald rosa rose ross roy ruby russell ruth ryan sam samantha samuel sandra sara sarah scott"
    " sean seth shane shannon sharon shawn sheila shirley sophia sophie stacy stan stella stephanie stephen steve steven sue susan tammy tara taylor teresa terry theresa thomas tiffany tim timothy tina todd tom tony tracy travis trevor"
    " tyler vanessa vera victor victoria vincent virginia walter wanda wayne wendy will william wyatt zach zachary zoe".split()
)
_SHORT = {
    "mike": "michael", "matt": "matthew", "dan": "daniel", "danny": "daniel", "dave": "david", "chris": "christopher", "nick": "nicholas", "tom": "thomas", "tommy": "thomas", "tim": "timothy", "jim": "james", "jimmy": "james",
    "joe": "joseph", "joey": "joseph", "josh": "joshua", "sam": "samuel", "ben": "benjamin", "alex": "alexander", "andy": "andrew", "drew": "andrew", "tony": "anthony", "bob": "robert", "rob": "robert", "bobby": "robert", "bill": "william",
    "will": "william", "rick": "richard", "rich": "richard", "steve": "steven", "ed": "edward", "greg": "gregory", "jeff": "jeffrey", "ken": "kenneth", "zach": "zachary", "zack": "zachary", "jake": "jacob", "max": "maxwell", "nate": "nathan",
    "kate": "katherine", "katie": "katherine", "liz": "elizabeth", "beth": "elizabeth", "jen": "jennifer", "jenny": "jennifer", "jess": "jessica", "becca": "rebecca", "meg": "megan", "steph": "stephanie", "vicky": "victoria", "gabe": "gabriel",
}  # fmt: skip

# ------------------------------------------------------------------ how it sounds
_VOWELS = frozenset("aeiouEIOU")  # a capital: the long one, as in "Dane", "Mike", "Joan", "Luke"
_RULES = [
    (re.compile(p), r)
    for p, r in (
        (r"^(?:kn|gn|pn)", "n"), (r"^wr", "r"), (r"^x", "z"), (r"^ps", "s"), (r"^wh", "w"), (r"^mc(?=[^aeiouy])", "mak"), (r"^mc", "mak"),
        (r"tsch|tch", "C"), (r"sch(?=[aeiouy])", "sk"), (r"sch|sh", "S"), (r"ch(?=[rl])", "k"), (r"ch", "C"), (r"ph", "f"), (r"th", "t"), (r"gh(?=t|$)", ""), (r"gh", "g"), (r"dg(?=[eiy])", "J"), (r"ck", "k"), (r"qu", "kw"), (r"q", "k"),
        (r"x", "ks"), (r"tz", "ts"), (r"(?<=s)c(?=[eiy])", ""), (r"c(?=[eiy])", "s"), (r"c", "k"), (r"j", "J"), (r"g(?=[eiy](?!r))", "J"), (r"z", "s"), (r"ti(?=on)|si(?=on)", "S"),
        (r"([bdfgklmnprstv])\1", r"\1"),
        (r"a([^aeiouy\W])e(?=$|s$)", r"E\1"), (r"i([^aeiouy\W])e(?=$|s$)", r"I\1"), (r"o([^aeiouy\W])e(?=$|s$)", r"O\1"), (r"u([^aeiouy\W])e(?=$|s$)", r"U\1"),
        (r"ee|ea|ie(?=[^\W])|ie$|ey$|y$", "i"), (r"oo|ou|ew|ue", "U"), (r"oa|ow|oe", "O"), (r"a[iy]|e[iy]", "E"), (r"a[uw]", "o"), (r"(?<=[^\W])y(?=[^aeiou])", "i"), (r"y", "i"),
        (r"(?<=[^aeiouEIOU])e$", ""), (r"(?<!^)h", ""), (r"(.)\1", r"\1"),
    )
]  # fmt: skip


def _letters(text: str) -> str:
    return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", text.lower().replace("\u00df", "ss").replace("\u00f8", "o").replace("\u0142", "l")).encode("ascii", "ignore").decode())


@lru_cache(maxsize=4096)
def sound(word: str) -> str:
    """ "Vacsi", "Vaxi" and "Vaksey" are "vaksi"."""
    said = _letters(word)
    for rule, to in _RULES:
        said = rule.sub(to, said)
    return said


_ALIKE = {frozenset(p): c for p, c in (
    ("bp", 0.5), ("dt", 0.4), ("gk", 0.4), ("fv", 0.4), ("mn", 0.5), ("sS", 0.4), ("SC", 0.4), ("CJ", 0.4), ("JS", 0.5), ("sC", 0.6), ("vw", 0.4), ("bv", 0.5), ("gJ", 0.4), ("lr", 0.7), ("td", 0.4), ("lw", 0.7),
    ("ei", 0.2), ("ao", 0.2), ("iI", 0.3), ("eE", 0.2), ("aE", 0.3), ("oO", 0.2), ("uU", 0.1), ("oU", 0.3), ("ou", 0.3), ("aA", 0.2),
)}  # fmt: skip


def _swap(a: str, b: str) -> float:
    if a == b:
        return 0.0
    if (cost := _ALIKE.get(frozenset((a, b)))) is not None:
        return cost
    return 0.35 if a in _VOWELS and b in _VOWELS else 1.0


def _drop(a: str) -> float:
    return 0.45 if a in _VOWELS else 0.6 if a == "h" else 0.8


@lru_cache(maxsize=65536)
def _apart(a: str, b: str) -> float:
    row = [0.0]
    for y in b:
        row.append(row[-1] + _drop(y))
    for x in a:
        now = [row[0] + _drop(x)]
        for j, y in enumerate(b, 1):
            now.append(min(row[j - 1] + _swap(x, y), row[j] + _drop(x), now[-1] + _drop(y)))
        row = now
    return row[-1]


def alike(a: str, b: str) -> float:
    """0 to 1: how much one word, or some written together, sounds like another."""
    if not (x := sound(a)) or not (y := sound(b)):
        return 1.0 if a and a == b else 0.0
    if x == y:
        return 1.0
    p, q = _letters(a), _letters(b)
    if _SHORT.get(p, p) == _SHORT.get(q, q):
        return 0.95
    near = 1 - _apart(x, y) / max(len(x), len(y), 3)
    if x[0] not in _VOWELS and y[0] not in _VOWELS and _swap(x[0], y[0]) >= 0.7:
        near -= 0.1  # the first sound is the one that is heard best
    if p in _COMMON:
        near = min(near, SURE_PART - 0.01)
    return max(0.0, near)


# ------------------------------------------------------------------ whose name
def words_of(name: str) -> list[str]:
    name = re.sub(r"\s*\(.*?\)|\s+(?:from|at)\s+(?:the\s+)?\w+\s*$", "", name)
    return [w for w in re.findall(r"[^\W\d_]+(?:['\u2019-][^\W\d_]+)*", name) if _letters(w)]


def likeness(heard: str, name: str) -> tuple[float, float]:
    """(over all of it, of the part that fits worst). A surname may have been heard as two words, or two as one."""
    h, n = words_of(heard), words_of(name)
    if not h or not n:
        return 0.0, 0.0
    if len(h) == 1 or len(n) == 1:
        one, many = (h[0], n) if len(h) == 1 else (n[0], h)
        a = max(alike(one, w) if len(h) == 1 else alike(w, one) for w in many)
        if len(h) == len(n):
            return a, a
        whole = alike("".join(h), "".join(n))
        # Only a first name on one side: that is no full name found.
        return max((whole, whole), (min(a, 0.8) if len(h) > 1 else a, min(a, 0.7) if len(h) > 1 else a))
    best = (0.0, 0.0)
    for names in {tuple(n), (n[0], n[-1])}:
        for i in range(1, len(h)):
            for j in range(1, len(names)):
                first, last = alike("".join(h[:i]), "".join(names[:j])), alike("".join(h[i:]), "".join(names[j:]))
                best = max(best, (0.4 * first + 0.6 * last, min(first, last)))
    return best


@dataclass(frozen=True)
class Match:
    sure: str = ""
    near: tuple[str, ...] = ()  # the most alike first


def best(heard: str, names, recent=()) -> Match:
    """The one of `names` that was meant by `heard`: `sure` only when it sounds the same or nearly so and nobody else is close.
    `recent`: written to lately; they come first among those that are asked about."""
    seen = {}
    for name in names:
        seen.setdefault(" ".join(name.split()).lower(), " ".join(name.split()))
    late = {r.lower() for r in recent}
    rows = sorted(((*likeness(heard, n), n) for n in seen.values()), key=lambda r: (-r[0] - (0.03 if r[2].lower() in late else 0), -r[1], r[2]))
    rows = [r for r in rows if r[0] >= NEAR]
    if not rows:
        return Match()
    near = tuple(r[2] for r in rows[:4] if r[0] >= rows[0][0] - 0.2)
    (score, part, name), others = rows[0], rows[1:]
    exact = " ".join(words_of(heard)).lower()
    if [n for _, _, n in rows if " ".join(words_of(n)).lower() == exact] == [name]:
        return Match(name, near)
    # One word alone says too little: "Nora" may be Norah, or somebody who is not listed.
    if len(words_of(heard)) < 2 or score < SURE or part < SURE_PART or others and others[0][0] > score - LEAD:
        return Match("", near)
    return Match(name, near)


_FIRST_LETTERS = {"k": ("c",), "c": ("k", "s"), "f": ("ph",), "ph": ("f",), "j": ("g",), "g": ("j",), "s": ("c", "z"), "z": ("s", "x"), "i": ("e", "y"), "e": ("i", "a"), "y": ("i", "j"), "a": ("e", "o"), "o": ("a", "u"), "x": ("z",), "v": ("w",), "w": ("v",)}  # fmt: skip


def beginnings(heard: str, most: int = 5, whole: bool = False) -> list[str]:
    """What to type into a search that finds words by how they begin, the likeliest first: "Orlin Vaxi" is found under
    "Orlin", "Vax" or "Va". `whole`: the name is known to be right, so its longest word is enough."""
    w = words_of(heard)
    if not w:
        return []
    if whole:
        return [max(w, key=len)]
    out = [w[0], w[-1][:3], w[1][:3], w[1][:2]] if len(w) > 2 else [w[0], w[1][:3], w[1][:2]] if len(w) > 1 else [w[0][:3]]
    for word in [w[0], *w[1:2]]:
        low = word.lower()
        first = "ph" if low.startswith("ph") else low[0]
        out.append(word[:2])
        out += [(a + low[len(first) :])[:2].capitalize() for a in _FIRST_LETTERS.get(first, ())[:1]]
    kept = []
    for q in out:
        if len(q) >= 2 and q.lower() not in {k.lower() for k in kept} and q.lower() != heard.lower():
            kept.append(q)
    return kept[:most]


# ------------------------------------------------------------------ what the user confirmed
@dataclass
class HeardNames:
    """ "Vaxi" is Vacsi, said by the user once. On this Mac only, readable by its user only."""

    data_dir: str = ""
    recent: list[str] = field(default_factory=list)  # found in this run of the app
    pending: tuple[float, str] | None = None  # (when, as it was heard): the person found next is who was meant
    _kept: dict[str, str] | None = None

    def _file(self) -> Path | None:
        return Path(self.data_dir).expanduser() / FILE if self.data_dir else None

    def _all(self) -> dict[str, str]:
        if self._kept is None:
            self._kept = {}
            if (file := self._file()) is not None:
                try:
                    rows = json.loads(file.read_text(encoding="utf-8"))
                    self._kept = {str(k): str(v) for k, v in rows.items() if k and v} if isinstance(rows, dict) else {}
                except (OSError, ValueError):
                    pass
        return self._kept

    @staticmethod
    def _key(heard: str) -> str:
        return " ".join(sound(w) for w in words_of(heard))

    def known(self, heard: str) -> str:
        return self._all().get(self._key(heard), "")

    def learn(self, heard: str, name: str) -> None:
        key = self._key(heard)
        if not key or not words_of(name) or " ".join(words_of(heard)).lower() == " ".join(words_of(name)).lower():
            return
        kept = self._all()
        kept.pop(key, None)
        kept[key] = " ".join(name.split())
        while len(kept) > KEPT:
            kept.pop(next(iter(kept)))
        if (file := self._file()) is None:
            return
        try:
            file.parent.mkdir(parents=True, exist_ok=True)
            new = file.with_suffix(".new")
            fd = os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(kept, f, ensure_ascii=False, indent=1)
            os.replace(new, file)
        except OSError:
            pass  # it holds for this run

    def found(self, name: str) -> None:
        """Somebody's conversation was picked. After a question who was meant, that is the answer."""
        self.recent = [name, *(r for r in self.recent if r != name)][:20]
        waits, self.pending = self.pending, None
        if waits is not None and time.monotonic() - waits[0] <= ASK_S:
            self.learn(waits[1], name)


@dataclass
class Asked:
    """ "Who do you mean?" was said: about what, and what goes on with the answer."""

    at: float
    heard: str
    names: tuple[str, ...]
    task: str
    share: object = None  # the page that was to be shared (sharing.Share), with ...
    body: str = ""  # ... its message


_YES = re.compile(r"(?:yes|yeah|yep|yup|sure|correct|right|exactly|that's (?:right|him|her|them|the one|who i mean(?:t)?)|(?:yes |yeah )?(?:him|her|that one|i do|i did|it is))(?:[\s,]+(?:please|send it|that's (?:right|him|her|the one)|him|her|that one|thanks))*", re.I)
_LEADS = re.compile(r"^(?:(?:no|yes|yeah|i\s+mean(?:t)?|it's|it\s+is|to|i\s+said|send\s+it\s+to|the\s+name\s+is|(?:his|her|their)\s+name\s+is|sorry|actually|um+|uh+)[\s,.]+)+", re.I)
_NTH = {"first": 0, "1st": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2, "fourth": 3, "last": -1}


def answer(asked: Asked, said: str) -> str:
    """Whom the user names after the question; "" when these words are something else."""
    said = " ".join(said.replace("\u2019", "'").split()).strip(" .!?,")
    if _YES.fullmatch(said):
        return asked.names[0] if len(asked.names) == 1 else ""
    if (m := re.fullmatch(r"(?:the\s+)?(\w+)(?:\s+(?:one|person|name))?", said, re.I)) and (at := _NTH.get(m[1].lower())) is not None:
        return asked.names[at] if -1 <= at < len(asked.names) else ""
    said = _LEADS.sub("", said)
    words = words_of(said)
    if not 1 <= len(words) <= 4 or len(words) != len(said.split()):
        return ""
    fits = [n for n in asked.names if likeness(said, n)[0] >= SURE_PART]
    exact = [n for n in fits if set(w.lower() for w in words) <= set(w.lower() for w in words_of(n))]
    if len(exact or fits) == 1:
        return (exact or fits)[0]
    if fits:
        return ""
    # The name once more, spelled another way: only when it is written as one and sounds like the first.
    return said if all(w[0].isupper() for w in words) and likeness(asked.heard, said)[0] >= NEAR else ""
