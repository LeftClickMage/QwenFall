"""Work with files that no rule reads, said again by the small model in a form
with paths: "Media > Kettle Test > Day 1 > A Cam", the outermost folder first.

The rules (files.py, folders.py) read what most people say. What is left is
long, or in an unusual order: "so there's the FS7 card, and under Movies I want
Winter Film, then Card 2 in that, clips go there". The model only orders the
words; the names have to be the user's own, every name of theirs has to come
back, and code finds the files. Several files that move this way ask first.

  jobs_prompt(text)     what the model is asked
  read_jobs(text, said) the steps of its answer, or None when it does not hold up
  tree_and_files(said)  "make a folder P with Footage and Audio, and copy the
                        clips from the card into Footage": rules only, no model
"""

from __future__ import annotations

import re
from dataclasses import replace
from itertools import permutations

from . import files as f
from . import folders
from .types import Message

# Shown as a conversation that has been going on: with the examples in one message, the small
# model answered the examples once more instead of the request (one time in six, 22 December).
RULES = """Someone tells their Mac what to do with files. Write it as one or more of these lines:
make PATH
copy WHAT from CARD to PATH
move WHAT from PLACE to PATH
rename WHAT to NAME
open PATH

A PATH goes from the outermost folder to the innermost, with > between: Documents > School > Math. Several folders side by side: Documents > School > Math, Art. A folder in each of them: Documents > School > Math, Art > Homework.
Use the names exactly as they were said. Write where things END UP. Leave out "from PLACE" when it was not said. WHAT is short: all the clips, all the files, all the PDFs, the essay. Say the day if one is said: all the clips from today. CARD is as they call it: the SD card, the XQD card, the FS7 card.
If they want folders and files put in one of them, write make first, then copy or move.
AFTER "then" comes the next folder inside: "Trip, then Day 1, then Raw" is Trip > Day 1 > Raw.
Write none for anything else: deleting, sending, editing, a question, or when a part has no line above.
"""
EXAMPLES = [
    ("my camera card's in, the footage has to land in documents, in Beach, and in there a Raw folder", 'copy all the footage from the camera card to Documents > Beach > Raw'),
    ('On the desktop make Clients with Open and Closed in it', 'make Desktop > Clients > Open, Closed'),
    ('the essay should really be in my homework folder', 'move the essay to Homework'),
    ("under movies I need Trip, that one has Video and Sound, yesterday's clips off the SxS card go in Video", 'make Movies > Trip > Video, Sound\ncopy all the clips from yesterday from the SxS card to Movies > Trip > Video'),
    ('throw every screenshot from downloads in a Physics folder in documents', 'move all the screenshots from Downloads to Documents > Physics'),
    ('call the resume Final Version', 'rename the resume to Final Version'),
    ('what is in that pdf', 'none'),
    ("Studio Tour folder on the desktop, inside go Selects, Sound and Titles, and the SxS card's stuff into Selects", 'make Desktop > Studio Tour > Selects, Sound, Titles\ncopy all the files from the SxS card to Desktop > Studio Tour > Selects'),
    ('Essay, change its name to Second Draft please', 'rename the essay to Second Draft'),
    ('Biology folder, open that for me', 'open Biology'),
    ("in my documents there's Receipts, show me what's in it", 'open Documents > Receipts'),
    ('Phantom card photos go in a new Selects folder in a new Prints folder in Pictures', 'copy all the photos from the Phantom card to Pictures > Prints > Selects'),
]

_LINE = [
    ("make", re.compile(r"make (?P<to>.+)", re.I)),
    ("copy", re.compile(r"copy (?P<what>.+?) (?:from|off|on) (?P<card>(?:the |my |our )?(?:(?!\bfrom )[^>])*?(?:card|drive|stick|disk|ssd|key)) to (?P<to>.+)", re.I)),
    ("move", re.compile(r"(?:move|copy) (?P<what>.+?)(?: from (?P<from>(?!today|yesterday)[^>]+?(?: > [^>]+?)*))? to (?P<to>.+)", re.I)),
    ("rename", re.compile(r"rename (?P<what>.+?) to (?P<name>[^>]+)", re.I)),
    ("open", re.compile(r"open (?P<to>.+)", re.I)),
]  # fmt: skip
_BASES = {"media": "media"} | {k: k for k in f._PLACES if k}
# Words of a request that are no name, though speech or a person may write them large.
_PLAIN = set(
    "a an the my our your this that these those it its them they there here i i'm i've i'd im you we so ok okay hey hi yo uh um like please and then also just now can could would will want need make makes making"
    " create copy move put get grab take toss throw stick drop place transfer rename call name named called open folder folders subfolder subfolders new inside in into on onto to from off of under within with for each every all"
    " both one two three four five six seven eight nine ten first second third last clip clips video videos footage file files photo photos picture pictures everything stuff thing things pdf pdfs document documents word"
    " screenshot screenshots card cards sd xqd sxs cf cfexpress cfast memory camera drive usb mac macbook computer siri today yesterday desktop downloads media movies home is are was be has have go goes going gonna"
    " main big structure inserted plugged got let's lets set up hello thanks thank essay resume report lab if at up out down over which where what when after before once next finally start by not no yes well alright right"
    " guy man bro dude want's needs should must do does done use using as or but because since while say said tell help me us him her keep hold sure all right anything something organize organized organise sort inside each".split()
) | set(f._KIND_WORDS)


def jobs_prompt(text: str) -> list[Message]:
    out = []
    for i, (asked, lines) in enumerate(EXAMPLES):
        out += [Message("user", f"{RULES}\n{asked}" if i == 0 else asked), Message("assistant", lines)]
    return [*out, Message("user", " ".join(f.plainer(text).split()))]


def _flat(text: str) -> str:
    return " ".join(f.words_of(text.replace("\u2019", "'").replace("'s", "")))


def _base(name: str) -> f.Place | None:
    low = re.sub(rf"^(?:the|my) |\s+{f._FOLDER}$", "", name.strip().lower())
    if low == "media":
        return f.Place(name="media")
    return f.Place(known=f._PLACES[low]) if low in f._PLACES and low not in ("home", "public", "") else None


def _parts(path: str) -> list[list[str]]:
    """ "A > B, C > D" -> [[A], [B, C], [D]]."""
    out = []
    for level in path.strip(" .").split(">"):
        # "a new folder", but the folder "A Cam" keeps its A
        names = [re.sub(rf"^(?:(?-i:the |a |my |The |My ))?(?:new )?(?:{f._FOLDER} (?:called )?)?|\s+{f._FOLDER}$", "", n.strip(" .\"'"), flags=re.I) for n in re.split(r",\s*(?:and )?", level)]
        out.append([n for n in names if n])
    return out


def _to_place(path: str, there: tuple = ()) -> f.Place | None:
    """Where a path leads: the first folder is there already, unless the others
    are to be made on the way (`maybe`: made when there is none)."""
    levels = _parts(path)
    if not levels or any(len(names) != 1 for names in levels):
        return None
    names = [names[0] for names in levels]
    place = _base(names[0]) or f.Place(name=names[0])
    for name in names[1:]:
        place = f.Place(name=name, maybe=True, inside=place)
    return place


def _tree(path: str) -> f.Step | None:
    levels = _parts(path)
    if not levels or any(not names for names in levels):
        return None
    to = _base(levels[0][0]) if len(levels[0]) == 1 else None
    if to is not None:
        levels = levels[1:]
    if not levels or len(levels[0]) != 1:
        return None if not levels else _side_by_side(to, levels)
    paths: list[tuple[str, ...]] = []
    above: list[tuple[str, ...]] = [()]
    for names in levels:
        above = [(*p, n) for p in above for n in names]
        paths += above
    if len(paths) > folders.MAX_MADE or any(folders._BAD_NAME.search(n) for p in paths for n in p):
        return None
    return f.Step("create", to=to, name=paths[0][0], paths=() if len(paths) == 1 else tuple(paths), at=above[0] if len(above) == 1 else paths[0])


def _side_by_side(to, levels) -> f.Step | None:
    paths = [(n,) for n in levels[0]]
    above = list(paths)
    for names in levels[1:]:
        above = [(*p, n) for p in above for n in names]
        paths += above
    if len(paths) > folders.MAX_MADE or any(folders._BAD_NAME.search(n) for p in paths for n in p):
        return None
    return f.Step("create", to=to, name=paths[0][0], paths=tuple(paths), at=())


def _in_tree(place: f.Place, tree: f.Step | None) -> f.Place:
    """ "... into Footage", when the step before made it: said in full."""
    if tree is None or place.inside is not None or place.known is not None:
        return place
    for path in tree.paths or ((tree.name,),):
        if f.likeness(place.name, path[-1], True) >= 4:
            out = tree.to
            for name in path:
                out = f.Place(name=name, maybe=True, inside=out)
            return out
    return place


def _files_of(what: str, card: str) -> f.Step | None:
    """The clips of a card, by the rules for cards."""
    read = f.card_request(f._card_said(f"copy {what} from {card} to Downloads"))
    return read[0] if read and len(read) == 1 and read[0].do == "copy" else None


_PLACE_SAID = re.compile(r"\b(?:(?:in|into|to|onto|on|under|inside|within)\s+(?:the\s+|my\s+)?(?=(?:media|desktop|downloads?|documents|movies|pictures|music)\b(?!\s+(?:files?|from|off|on)\b))|^\W*(?=(?:media|desktop|downloads)\s+(?:needs|should|gets|has)\b))(\w+)", re.I)
_MOVED_ITSELF = re.compile(rf"\b(?:wrap|put|move|stick|place|take|get|have|drop)\s+(?:the|my)\s+(?P<n>[^,.;]{{2,50}}?)\s+{f._FOLDER}\b", re.I)
_IS_FOLDER = re.compile(rf"\b{f._FOLDER} (?:{f._CALLED} )?(?P<n>\w+)(?= (?:in|inside|within|under)\b)|\b(?!in\b|inside\b|into\b|to\b|under\b|within\b|new\b)(?P<m>\w+) {f._FOLDER}\b", re.I)


def _names_in(text: str) -> set[str]:
    """Words of the request that look like a name: written large, not at the start of a sentence, or a number."""
    out = set()
    for m in re.finditer(r"[^\W_]+(?:['\u2019-][^\W_]+)*", text):
        before = text[: m.start()].rstrip()
        word = m[0]
        if word.lower() in _PLAIN or word.lower().removesuffix("'s") in _PLAIN:
            continue
        if word[0].isdigit() or word[0].isupper() and before and before[-1] not in ".!?":
            out |= set(f.words_of(word))
    return out


_EXAMPLES = {x.lower() for _, lines in EXAMPLES for x in lines.splitlines() if x != "none"}
_INSIDE = r"(?:(?:,\s*)?(?:(?:that|which)(?:'s| is| goes| should be)?|and that(?:'s| goes)?|it|goes|put it)\s+)?(?:in(?:side)?(?: of)?|within|under|into)"
_CARD_IN_IT = re.compile(rf"(?P<a>.*?)\b(?P<card>(?:(?:{f.cards.CAMERA}|[\w-]+) )?{f.cards.CARD})(?:'s)?\b(?P<b>.*)", re.I)


_KIND_OF_CARD = re.compile(rf"(?:all )?(?:of )?(?:the |my )?(?P<c>xqd|sxs|sd|micro ?sd|cf(?:ast| ?express)?|{f.cards.CAMERA}) (?P<k>videos?|clips?|footage|files?|photos?|pictures?|stills)", re.I)


def _is_inside(inner: str, outer: str, text: str) -> bool:
    """Whether the request says it in so many words: "Day 1 inside a new folder called Trip"."""
    # "In Movies, inside Trip, inside Day 1, put ...": there it goes inwards, after each comma
    comma = "" if (b := _AT_BASE.search(text)) and b.start() < text.lower().find(inner.lower()) else ",?"
    small = rf"(?:\s+(?:{f._FOLDER}|one))?{comma}\s+{_INSIDE}\s+(?:(?:an?|the|my|another|new|brand|big|main|{f._FOLDER}|{f._CALLED})\s+)*"
    if re.search(rf"(?<!\w){re.escape(inner)}{small}{re.escape(outer)}(?!\w)", text, re.I):
        return True
    # "... a folder named Snow Day. This folder should be inside FS7 A"
    then = rf"(?:\s+{f._FOLDER})?\s*[.;,]\s+(?:and )?(?:this|that|it|which|the)(?: (?:new )?(?:one|{f._FOLDER}))?(?: (?:should|needs? to|must|has to|will|is|goes|be|go|belongs?|sits?|to be|located))*\s+(?:in|inside|within|under)(?: of)?\s+(?:(?:an?|the|my|another|new|{f._FOLDER}|{f._CALLED})\s+)*"
    return re.search(rf"(?<!\w){re.escape(inner)}{then}{re.escape(outer)}(?!\w)", text, re.I) is not None


def _right_way_round(path: str, text: str) -> str | None:
    """The path in the order that the request gives in so many words; None when it fits no order."""
    levels = [x.strip() for x in path.split(">")]
    bases = [x for x in levels if _base(x) is not None]
    if len({x.lower() for x in bases}) == 1 and len(levels) > 1 and _base(levels[0]) is None:
        levels = [bases[0], *(x for x in levels if x not in bases)]  # "Day 3 > Trip > Downloads": Downloads is never inside
    head = [levels.pop(0)] if _base(levels[0]) is not None else []
    if any("," in x for x in levels) or not 1 < len(levels) <= 5:
        return path
    says = {(a, b) for a in levels for b in levels if a != b and _is_inside(a, b, text)}
    fits = [o for o in permutations(levels) if not any(o.index(a) < o.index(b) for a, b in says)]
    if not fits:
        return None
    return " > ".join([*head, *(levels if tuple(levels) in fits else fits[0])]) if tuple(levels) in fits or len(fits) == 1 else None


_AT_BASE = re.compile(r"\b(?:in|into|on|onto|to|under|inside(?: of)?|within)\s+(?:the\s+|my\s+)?(?P<b>media|movies|documents|desktop|downloads|pictures|music)\b(?!\s+(?:called|named))", re.I)


_IN_EACH = f.IN_EACH


def _in_each(out: list[str], text: str) -> list[str]:
    """ "... with Thermo and Statics, and a Homework folder in each": one line, however many the model wrote."""
    made = [x[5:] for x in out if x.lower().startswith("make ")]
    if not _IN_EACH.search(text) or not made:
        return out
    # the last name that stands before "in each", or that "each of those needs"
    names = {n for path in made for level in _parts(path)[1:] for n in level} | {m[1].strip() for x in out if (m := re.match(r"(?:copy|move) ([^>,]+?) to ", x, re.I))}
    e = _IN_EACH.search(text)
    spots = [(m.start(), n) for n in names for m in re.finditer(rf"(?<!\w){re.escape(n)}(?!\w)", text, re.I)]
    after = re.match(r".{0,24}?\b(?:needs?|has|have|gets?|should|must|with|a folder)\b", text[e.end() - 1 :], re.I)
    behind = sorted(x for x in spots if x[0] >= e.end())
    before = sorted(x for x in spots if x[0] < e.start())
    small = behind[0][1] if after and behind else before[-1][1] if before else ""
    first = [[n for n in level if n.lower() != small.lower()] for level in _parts(made[0])]
    first = [level for level in first if level]
    head = [level[0].lower() for level in first[:-1]] if first else []
    for path in made[1:]:  # "make P > Week 3 > Homework" on a line of its own
        for level in _parts(path):
            for n in level:
                if first and n.lower() not in (small.lower(), *head, *(x.lower() for x in first[-1])):
                    first[-1].append(n)
    if not small or len(first) < 2 or len(first[-1]) < 2:
        return out
    joined = " > ".join(", ".join(level) for level in [*first, [small]])
    return [f"make {joined}", *(x for x in out if not x.lower().startswith("make ") and not re.match(rf"(?:copy|move) {re.escape(small)} to ", x, re.I))]


def _unfolded(path: str) -> str:
    """The ways a small model bends the form: "Trip > A > Raw, B > Raw" is Trip > A, B > Raw, and
    "A Cam in Coffee Ad" one folder in another."""
    path = " > ".join(re.sub(r"^(.+?) (?:in|inside|within) (?:the |a |my )?(?:new )?(.+)$", r"\2 > \1", x.strip(), flags=re.I) if "," not in x else x.strip() for x in path.split(">"))
    chunks = [[y.strip() for y in x.split(">")] for x in path.split(",")]
    if len(chunks) < 2 or any(len(c) < 2 or c[-1].lower() != chunks[0][-1].lower() for c in chunks):
        return path
    first, small = chunks[0], chunks[0][-1]
    names = [c[-2] for c in chunks]
    return " > ".join([*first[:-2], ", ".join(names), small])


def _in_it(path: str, text: str) -> str:
    """ "Make a School folder, and put Thermo and Art in it": School holds them, it is not beside them."""
    head, _, end = path.rpartition(" > ")
    names = [n.strip() for n in end.split(",")]
    if len(names) < 2 or not re.search(r"\b(?:in|inside|into) (?:it|there|that)\b", text, re.I):
        return path
    if len(names) == 2 and re.search(rf"(?<!\w){re.escape(names[0])}(?!\w)(?: {f._FOLDER})?,? (?:and|then|and then) (?:make |create |add )?(?:a|another) (?:new )?{f._FOLDER} (?:called |named )?{re.escape(names[1])}(?!\w)(?: {f._FOLDER})? (?:inside|in|within) (?:it|that|there)\b", text, re.I):
        return " > ".join(filter(None, [head, *names]))  # "a folder called Reel 4 and a new folder called Harbor Lights inside it"
    if re.search(rf"(?<!\w){re.escape(names[0])}(?!\w)(?:\s+{f._FOLDER})?[^,]*?(?:,|\band\b|\bthen\b)[^,]*?\b(?:put|add|throw|stick|make|create|with)\b[^,]*?{re.escape(names[1])}(?!\w)", text, re.I):
        return " > ".join(filter(None, [head, names[0], ", ".join(names[1:])]))
    return path


def _beside(path: str, text: str) -> str:
    """ "Chemistry and Lecture Notes inside" are two folders side by side, whatever the model made of them."""
    levels = [x.strip() for x in path.split(">")]
    i = 1
    while i < len(levels):
        a, b = levels[i - 1].split(",")[-1].strip(), levels[i].split(",")[0].strip()
        if _base(a) is None and re.search(rf"(?<!\w){re.escape(a)}\s*(?:,|,?\s+and|\s+plus)\s+(?:an? |the )?{re.escape(b)}(?!\w)", text, re.I) and (
            _IN_EACH.search(text) or re.search(r"\b(?:inside|in it|in there)\W*$", text, re.I) or re.search(rf"(?<!\w){re.escape(a)}\s*,?\s+and\s+{re.escape(b)}(?!\w)", text, re.I)
        ):
            levels[i - 1 : i + 1] = [f"{levels[i - 1]}, {levels[i]}"]
        else:
            i += 1
    return " > ".join(levels)


def _one_place(path: str, text: str) -> str:
    """Files go to one folder: "Trip, Raw" is Raw in Trip, or the other way round when the words say so."""
    levels = [x.strip() for x in path.split(">")]
    if not any("," in x for x in levels) or re.search(r"\b(?:both|each)\b", text, re.I):
        return path
    return " > ".join(n.strip() for x in levels for n in x.split(",") if n.strip())


def _tidied(text: str, said: str) -> list[str] | None:
    """The model's lines, without what it only repeated."""
    lines = [x.strip(" -*`\"").rstrip(".") for x in said.strip().splitlines() if x.strip()]
    if not lines or lines[0].lower() == "none":
        return None
    heard = f" {_flat(text)} "
    out: list[str] = []
    for line in lines:
        if line.lower() in _EXAMPLES and not all(w in heard.split() or w in _PLAIN for w in _flat(line).split()):
            continue  # one of the examples, once more
        if m := re.match(r"(?P<a>(?:copy|move) .+? to |make |open )(?P<p>[^>]+ > .+|[^>]+)$", line, re.I):
            path = _unfolded(m["p"])
            first, _, rest = path.partition(" > ")
            base = _base(first)
            if rest and base is not None and not _said(base, text):
                path = rest  # "Documents > Homework", and nobody spoke of Documents
            if not any(_base(x) for x in path.split(">")) and re.search(rf"\bnew\b|\b{f._MAKES}\b", text, re.I) and not line.lower().startswith("open "):
                at = {b["b"].capitalize() for b in _AT_BASE.finditer(text)}
                path = f"{at.pop()} > {path}" if len(at) == 1 else path  # "... in Downloads" was left out
            path = _in_it(_beside(path, text), text) if line.lower().startswith("make ") else _one_place(path, text)
            path = _right_way_round(path, text)
            if path is None:
                return None
            line = m["a"] + path
        if line not in out:
            out.append(line)
    listed = re.compile(r"(?:copy|move) (?P<n>[^>]+,[^>]+) to (?P<p>.+)", re.I)
    for i, x in enumerate(out):
        if (m := listed.fullmatch(x)) and f"make {m['p']}".lower() in (y.lower() for y in out) and not re.search(rf"\b(?:files?|{f._KINDS_MANY})\b|{f._DISK}|\ball\b", m["n"], re.I):
            out[i] = f"make {m['p']} > {m['n']}"  # "a Spring folder, and throw English and Thermo in there"
    out = _in_each(out, text)
    made = [i for i, x in enumerate(out) if x.lower().startswith("make ")]
    if len(made) == 2 and re.search(r"\b(?:in|inside|under|within)(?: of)? (?:it|there|that)\b|\binside\W*$", text, re.I):
        # "make School in Media, and put Thermo in it": not beside School
        (a, b) = (out[i][5:] for i in made)
        if ">" in a and "," not in a and a.rsplit(" > ", 1)[0].lower() == b.rsplit(" > ", 1)[0].lower():
            out[made[0]] = f"make {a} > {b.rsplit(' > ', 1)[1]}"
            del out[made[1]]
    # "make Spring", and "copy Statics to Spring", "copy Physics Lab to Spring": folders, said to be thrown in there
    lone = re.compile(r"(?:copy|move) (?P<n>[A-Z][\w ]*?)(?: from [^>]+)? to (?P<p>.+)")
    hits = [m for x in out if (m := lone.fullmatch(x)) and not re.search(rf"\b(?:files?|{f._KINDS_MANY})\b|{f._DISK}", m["n"], re.I)]
    if len(hits) >= 2 and len({m["p"].lower() for m in hits}) == 1 and f"make {hits[0]['p']}".lower() in (x.lower() for x in out):
        gone = {m[0] for m in hits} | {x for x in out if x.lower() == f"make {hits[0]['p']}".lower()}
        out = [f"make {hits[0]['p']} > {', '.join(m['n'] for m in hits)}", *(x for x in out if x not in gone)]
    # "make A > B" beside "copy ... to A > B": a copy makes its folders itself
    if len(out) == 2 and out[0].lower().startswith("make ") and "," not in out[0] and re.search(r"\binside it\b[^.;]*?[,.;][^.;]*\bin(?:to)? there\W*$", text, re.I):
        front, _, goal = out[1].rpartition(" to ")
        if front and out[0][5:].lower().startswith(goal.lower() + " > "):
            out[1] = f"{front} to {out[0][5:]}"  # "... and a folder Harbor Lights inside it, then put the clips in there"
    goes = {x.rsplit(" to ", 1)[1].lower() for x in out if re.match(r"(?:copy|move) .+ to ", x, re.I)}
    made = [x for x in out if x.lower().startswith("make ")]
    out = [
        x for x in out
        if x not in made
        or re.sub(r"\s*,\s*", " > ", x[5:]).lower() not in goes  # "make Trip > Day 1, Raw" for the same Trip > Day 1 > Raw
        and ("," in x or not any(g == x[5:].lower() or g.startswith(x[5:].lower() + " > ") for g in goes))
    ]
    return [*(x for x in out if x in made), *(x for x in out if x not in made)]


def _said(base: f.Place, text: str) -> bool:
    return re.search(rf"\b{re.escape((base.known or base.name).split('/')[-1].rstrip('s'))}", text, re.I) is not None


def _day_of_clips(text: str, folders: list[str]) -> str | None:
    """The day that the clips are from. "Everything ... into a folder called Tuesday" is every clip: on 22 December
    only those of a Tuesday were copied, and nobody was told."""
    said = f._card_said(text)
    for name in folders:
        said = re.sub(rf"(?<!\bfrom )(?<!\bon )(?<!\bfilmed )(?<!\bshot )(?<!\w){re.escape(name)}(?!\w|'s)", " ", said, flags=re.I)
    m = f._DAY.search(said)
    return m[0] if m else None


def read_jobs(text: str, said: str) -> list[f.Step] | None:
    """The steps that the model wrote for `text`, checked against it."""
    text = f.plainer(text)
    lines = _tidied(text, said)
    if not lines or len(lines) > 4 or f.conditions(text):
        return None
    heard = f" {_flat(text)} "
    day = f._DAY.search(f._card_said(text))
    steps: list[f.Step] = []
    tree = None
    for line in lines:
        kind, m = next(((k, m) for k, rx in _LINE if (m := rx.fullmatch(line))), ("", None))
        if m is None:
            return None
        got = m.groupdict()
        if kind == "move" and got["from"] and re.fullmatch(r"(?:the |my )?(?:\w+ )?(?:card|sd|usb(?: stick| drive)?)", got["from"].strip(), re.I) and re.search(r"\b(?:cards?|drive|stick|camera|shoot|shot|filmed|footage|fs7|xqd|sxs|cf ?express)\b", text, re.I):
            kind, got = "copy", got | {"card": got["from"].strip()}  # a card is only ever copied from
        elif kind == "move" and not got["from"] and (c := _KIND_OF_CARD.fullmatch(got["what"])):
            kind, got = "copy", got | {"card": f"the {c['c']} card", "what": f"all the {c['k']}"}  # "the CFexpress videos"
        elif kind == "move" and (c := _CARD_IN_IT.fullmatch(got["what"] + (f" from {got['from']}" if got["from"] else ""))):
            kind = "copy"  # "all the camera card clips"
            got |= {"card": f"the {c['card'].strip()}", "what": re.sub(r"\s+(?:from|off|on|of)(?: the| my)?\s*$", "", " ".join(f"{c['a']} {c['b']}".split())) or "all the files"}
            if re.fullmatch(r"(?:(?:all|of|the|my|whole|entire|contents?|stuff|things?|material|data|content)\s*)*", got["what"].strip(), re.I):
                got["what"] = "all the files"
        for path in filter(None, (got.get("to"), got.get("from") if kind == "move" else None, got.get("name"))):
            for name in (n for names in _parts(path) for n in names):
                base = _base(name)
                if base is None and f" {_flat(name)} " not in heard or base is not None and not _said(base, text):
                    return None  # a name nobody said
        if kind == "make":
            step = tree = _tree(got["to"])
        elif kind == "copy":
            kinds = [w for w in f.words_of(got["card"]) if w not in ("the", "my", "our", "card", "drive", "stick", "disk", "camera", "memory")]
            if not re.search(r"\b(?:cards?|drive|stick|camera|shoot|shot|filmed)\b", text, re.I) and not f._SHOOT.search(text) and not (kinds and all(f" {w} " in heard for w in kinds)):
                return None  # there was no word of a card
            made_of = {x.lower() for x in re.findall(r"\b(xqd|sxs|cf ?express|sd)\b", text, re.I)}
            named = re.sub(r"(?i)^(?:the|my) | card$", "", got["card"])
            if len(made_of) == 1 and named.lower() not in made_of and re.search(rf"\b(?:{f._CALLED}|{f._FOLDER}|inside|in|then) (?:the |a )?{re.escape(named)}(?!\w| card)", text, re.I):
                got["card"] = f"the {made_of.pop()} card"  # "FS7 A" is a folder there, and the card is the XQD
            said_cards = {c.lower() for c in re.findall(r"\b(\w+) card\b(?! \d)", text, re.I) if c.lower() not in ("the", "my", "a", "that", "this", "our", "from", "new", "off", "on")}
            if len(said_cards) == 1 and not any(w in got["card"].lower() for w in said_cards):
                got["card"] = f"the {said_cards.pop()} card"  # "the memory card ... in a folder FS7": not the FS7's card
            what = "all the files" if got["what"].lower() in ("all", "it all", "all of it") else got["what"]
            said_day = _day_of_clips(text, [n for names in _parts(got["to"]) for n in names]) if day else None
            if said_day and not f._DAY.search(what):
                what += " from " + said_day.removesuffix("'s")
            elif said_day is None and f._DAY.search(what):
                return None  # a day that is only the name of a folder
            step = _files_of(what, got["card"])
            place = _to_place(got["to"])
            step = replace(step, to=_in_tree(place, tree)) if step and place else None
        elif kind == "move":
            what, place = f._what(got["what"]), _to_place(got["to"])
            if what is None or place is None or what.before or what.selected or what.container:
                return None
            if got["from"]:
                source = _to_place(got["from"])
                what = replace(what, source=_there(source)) if source else what
            own = what.name and f" {_flat(what.name)} " not in heard
            # 23 December: "copy the essay to Documents" took it out of Downloads
            copies = re.search(r"\b(?:cop(?:y|ies|ying)|duplicate)\b", text, re.I) and (line.lower().startswith("copy") or not re.search(r"\b(?:mov(?:e|ing)|transfer)\b", text, re.I))
            step = None if own or f._NOT_A_FILE.search(got["what"]) and not what.kind else f.Step("copy" if copies else "move", what=what, to=_in_tree(place, tree))
        elif kind == "rename":
            what = f._what(got["what"])
            good = what is not None and what.name and not what.every and f" {_flat(what.name)} " in heard
            step = f.Step("rename", what=what, name=f._name(got["name"])) if good and not f._NOT_A_FILE.search(got["what"]) else None
        else:
            place = _to_place(got["to"])
            step = f.Step("show", to=_there(place)) if place else None
        if step is None:
            return None
        steps.append(step)
    wrote = set(_flat(" ".join(lines)).split())
    paths = _flat(" ".join(re.sub(r"^(?:copy|move) .+ to |^\w+ ", "", x, flags=re.I) for x in lines))
    for m in _IS_FOLDER.finditer(text):
        name = m["n"] or m["m"]
        if name.lower() not in _PLAIN and (name[0].isupper() or name[0].isdigit()) and _flat(name) not in paths:
            return None  # "in folder FS7": a folder, and it took that for the camera
    if any(w not in wrote for w in _names_in(re.sub(rf"\bcard (?:from|off|out of|in|of) (?:my|the|our) (?:{f.cards.CAMERA})\b", "card", text, flags=re.I))):
        return None  # something they named is missing
    if any(x.do != "rename" for x in steps) and any(m[1].lower().rstrip("s") not in {w.rstrip("s") for w in wrote} for m in _PLACE_SAID.finditer(text)):
        return None  # "media needs a new folder Archive": and media is not in it
    if tree is not None and any((m := _MOVED_ITSELF.search(text)) and _flat(m["n"]) == _flat(p[-1]) for p in tree.paths):
        return None  # "wrap the Raw folder in a new folder": the one that is there, not another one
    return steps


def leaves_out(text: str, steps: list[f.Step]) -> bool:
    """A folder that they named is not in what a rule read: "Day 1 inside Day 2, inside Trip"."""
    if not any(s.do in ("create", "copy", "move") for s in steps):
        return False
    read = {w for n in f._names_of(steps) if n for w in f.words_of(n)} | {w for s in steps for p in s.paths for n in p for w in f.words_of(n)}
    read |= {w for s in steps if s.what is not None and s.what.source is not None for w in f.words_of(s.what.source.disk or "")}
    asked = f.plainer(text)
    names = [n for n in [*f._names_of(steps), *(n for s in steps for p in s.paths for n in p)] if n]
    if any(re.search(r"\w (?:inside|within) (?:the |a )?[A-Z]", n) for n in names):
        return True  # one folder "Card 1 inside Tuesday inside Wedding Teaser"
    flat = {_flat(n) for n in names}
    for m in re.finditer(rf"\b{f._FOLDER} (?:called |named )?(?P<n>[A-Z][\w'-]*(?: (?:[A-Z][\w'-]*|\d+))*)", asked):
        if _flat(m["n"]) not in flat and not any(_flat(m["n"]) in n or n in _flat(m["n"]) for n in flat):
            return True  # "to new folder Card 1 inside new folder Clips": every word of these is a plain one too
    folders_said = {w for m in re.finditer(rf"\b(?:in|inside|into|within|under|{f._CALLED})\s+(?:(?:an?|the|my|new|{f._FOLDER}|{f._CALLED})\s+)*(?P<n>[A-Z][\w'-]*(?:\s+(?:[A-Z][\w'-]*|\d+))*)", asked) for w in f.words_of(m["n"])}
    return any(w not in read and w not in _PLAIN for w in _names_in(asked) & folders_said)


def _there(place: f.Place | None) -> f.Place | None:
    return replace(place, maybe=False, inside=_there(place.inside)) if place else None


# ------------------------------------------------------------------ rules only
_THEN_FILES = re.compile(
    r"(?:\s*[,.;]+\s*(?:(?:and|then|also|so)\s+)*|\s+(?:(?:and|then|also)\s+)+)(?=(?:copy|import|offload|dump|grab|get|take|transfer|move|put|stick|throw|drop|place|bring|pull|load|save)\b(?!\s+(?:it|that|an?|another|one|two|three|folders?)\b))",
    re.I,
)


_NEW_ONE = rf"(?:an?|the|another)\s+(?:new\s+)?{f._FOLDER}\s+(?:called|named)\s+"
_NEST = re.compile(
    rf"(?:please\s+)?(?:copy|import|offload|dump|transfer|put|save|get|take|grab|pull)\s+(?P<what>[^,;]+?)\s+(?:from|off(?: of)?|on)\s+(?P<card>(?:the|my)\s+(?:{f.cards.CARD}|(?:\w+\s+)?(?:card|xqd|sxs))(?:\s+from\s+(?:my|the)\s+\w+)?)\s+(?:in)?to\s+(?P<path>{_NEW_ONE}[^,;.]+)",
    re.I,
)
_IN_NEXT = re.compile(rf"\s+(?:in|inside|inside\s+of|within|under)\s+(?={_NEW_ONE})", re.I)


def nested_copy(text: str) -> list[f.Step] | None:
    """ "Copy all the clips from the XQD card into a new folder called A in a new folder called B in Media", said that plainly."""
    m = _NEST.fullmatch(text.strip(" .!?"))
    if m is None or re.search(r"\b(?:and|then)\b", m["path"]):
        return None
    names = [re.sub(rf"^{_NEW_ONE}", "", x, flags=re.I) for x in _IN_NEXT.split(m["path"])]
    if len(names) < 2 or any(re.search(rf"\b(?:{f._FOLDER}|{f._CALLED})\b", x, re.I) for x in names):
        return None
    last = re.fullmatch(r"(?P<n>.+?)\s+(?:in|inside|on|within|under)\s+(?:the\s+|my\s+)?(?P<at>[^,]+)", names[-1])
    if last is None or re.search(r"\s(?:in|inside|on|within|under)\s", last["at"]):
        return None
    path = [last["at"], last["n"], *names[-2::-1]]
    card = re.sub(r"\s+from\s+(?:my|the)\s+\w+$", "", m["card"], flags=re.I)
    day = re.search(r"\s+from\s+(today|yesterday)$", m["what"], re.I)
    what = m["what"][: day.start()] if day else m["what"]
    what = "all the files" if re.fullmatch(r"everything|it all|all(?: of it)?", what, re.I) else what
    line = f"copy {what}{f' from {day[1]}' if day else ''} from {card if re.search('card', card, re.I) else card + ' card'} to {' > '.join(path)}"
    return read_jobs(text, line)


_THEN_FOLDER = re.compile(rf",?\s*(?:and\s+)?then\s+(?:(?:make|create|add)\s+)?(?P<f>(?:a|another)\s+(?:new\s+)?{f._FOLDER}\s+(?:{f._CALLED}\s+)?[\w'-]+(?:\s+(?!inside|in\b|within|under|then|and)[\w'-]+)*)(?:\s+(?:inside|in|within|under)\s+(?:that|it|there|that one))?(?=\s*(?:,|$|\bthen\b))", re.I)


def tree_and_files(said: str, app: str | None) -> list[f.Step] | None:
    """A tree of folders, and then files from a card or a folder into one of them."""
    for m in _THEN_FILES.finditer(said):
        first, second = said[: m.start()], said[m.end() :]
        if not re.search(rf"\b(?:{f._FOLDER}s?|{f._CALLED})\b", first, re.I) or re.search(f._DISK, first, re.I) or f._SHOOT.search(first):
            continue
        if re.search(r"\b(?:there|it|that(?: one| folder)?)\W*$", second, re.I) and (first.lower().count("then ") or 0) == len(_THEN_FOLDER.findall(first)):
            # "make Ingest, then a new folder Card 2, and put it there": nobody wants an empty Ingest beside it.
            first = _THEN_FOLDER.sub(lambda t: f", then {t['f']} inside that", first)
        made = f._on_this_mac(first, app, False)
        if not made or len(made) != 1 or made[0].do != "create":
            continue
        tree = made[0]
        if not (tree.name or tree.paths):
            continue  # one without a name is found as "it", not by name
        names = sorted({p[-1] for p in tree.paths or ((tree.name,),)}, key=len, reverse=True)
        to = re.search(
            rf"\s+(?:in|into|inside(?: of)?|to|under)\s+(?:the |that |my )?(?P<n>{'|'.join(map(re.escape, names))}|it|there|that(?: {f._FOLDER})?)(?:\s+(?:{f._FOLDER}|one))?$|\s+(?P<t>there)$",
            second,
            re.I,
        )
        if to is None:
            continue
        name = (to["n"] or "").lower()
        path = next((p for p in tree.paths or ((tree.name,),) if p[-1].lower() == name), tree.at or (tree.name,))
        place = tree.to
        for part in path:
            place = f.Place(name=part, maybe=True, inside=place)
        what = f._card_said(second[: to.start()])
        read = f.file_request(f"{what} to Downloads", app)
        if not read or len(read) != 1 or read[0].do not in ("copy", "move"):
            return None
        return [tree, replace(read[0], to=place)]
    return None
