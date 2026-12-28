"""Folders in folders, in the words people use (20 December).

  plain(said)   the same request with its folders named: a first sentence that
                only tells where things are ("in my Downloads I have a folder
                called X"), "those files inside of it", "inside of that make ..."
  Maker         "make a folder called School with folders Math and Science, and
                in each of them one called Homework": one step for the whole tree

`files.py` reads what comes out of `plain`, and makes and moves what was meant.
"""

from __future__ import annotations

import re
from dataclasses import replace

from . import files as f

_N = rf"(?:\d{{1,2}}|{'|'.join(list(f._NUMBERS)[1:])})"
_BLANKS = {
    "text": "txt",
    "txt": "txt",
    "markdown": "md",
    "md": "md",
    "csv": "csv",
    "html": "html",
    "json": "json",
    "python": "py",
    "": "",
}
_FOLDERS = r"(?:(?:sub[- ]?)?(?:folders?|directory|directories))"
_BLANK = rf"(?:(?:(?:{'|'.join(b for b in _BLANKS if b)}) )?files?)"
_THING = rf"(?:{_FOLDERS}|{_BLANK})"
_NEW = r"(?:(?:brand )?(?:new|empty|blank|separate|different|more|other)[, ]+)*"
_HEAD = rf"(?:(?P<n>an?|another|the|one(?: more)?|{_N}|some|these|the following)\s+)?{_NEW}(?P<k>{_THING})\b"
_MANY = re.compile(rf"(?:sub[- ]?)?(?:folders|directories)|(?:(?:{'|'.join(b for b in _BLANKS if b)}) )?files", re.I)
_IN = r"(?:in(?:side)?(?: of)?|within|under|into)"
_IT = r"(?:it|that(?: one| (?:new )?folder)?|there|the new (?:one|folder)|this(?: one| folder)?)"
_EACH = r"(?:each(?: one| folder| of (?:them|those|these)(?: folders)?)?|every one(?: of them)?|all (?:three |four |five )?of (?:them|those|these)|both(?: of (?:them|those|these))?|them|those)"
_NAMED = r"(?:called|named|titled|labell?ed|numbered|with the names?)"

# "A shared folder", "a smart folder": not only a name for one
_NOT_A_NAME = r"shared|smart|zip|zipped|compressed|private|hidden|locked|public|google|gmail|mail|email|e-mail|notes?|bookmarks?|photos|same|right|better|big|small|simple|quick|nice|good|few|couple"

# ------------------------------------------------------- the same, said plainly

_HAVE = r"(?:i have|i've got|i got|i've|there is|there's|there should be|you(?:'ll| will) (?:find|see)|we have)"
_SCENE = re.compile(
    rf"^(?:(?:so|okay|ok|well|basically|alright)[\s,]+)*(?:(?:in|on|inside(?: of)?) (?P<a>[^.,]{{2,60}}?),? )?{_HAVE} (?:a|this|another|one|my) {f._FOLDER}"
    rf"(?: (?:in|on|inside(?: of)?) (?P<b>[^.,]{{2,60}}?))?,? (?:that(?:'s| is) |that i |it's )?{_NAMED} (?P<n>[^.,]{{1,80}}?)"
    r"(?:\s*[.,]+\s*(?:and |so |then |now )*|\s+(?:and|so)\s+(?=(?:i want|i need|i'd like|can you|could you|please|then|take|move|put|get|grab|make|create|rename)\b))(?P<rest>\S.*)$",
    re.I | re.S,
)
_ASKS = re.compile(
    r"^(?:(?:(?:can|could|would|will) you|i (?:want|need|would like) (?:you )?to|i'd like (?:you )?to|so|and|then|now|okay|ok|just|please|go ahead and|let's|help me)[\s,]+)+(?=\S)",
    re.I,
)
_STUFF = rf"(?:{f._KINDS_MANY}|stuff|things?|contents?)"
_INSIDE_IT = rf"(?:(?:that are |that's |which are |that i have )?(?:{_IN}|from|out of) (?:it|there|that(?: folder)?|this(?: folder)?|the folder)|(?:that are |that's )?(?:inside|in there)(?= *(?:$|[,.]|and\b|to\b|into\b|in\b)))"
_THOSE = re.compile(
    rf"\b(?:(?P<all>everything|all of it)|(?:(?:all|every|each)(?: of)? )?(?:(?:the|those|these|my|of the) )?(?P<k>{_STUFF})) {_INSIDE_IT}",
    re.I,
)
_THOSE_BARE = re.compile(
    rf"\b(?:all (?:of )?)?(?:those|these|the) (?P<k>{_STUFF})\b(?! (?:in|from|on|called|named|with)\b)", re.I
)
_THAT = re.compile(
    rf"(?<=\s)(?:it|that(?: whole| entire)? {f._FOLDER}|this {f._FOLDER}|the(?: whole| entire)? {f._FOLDER})(?=\s|$)",
    re.I,
)
# "All of those files inside of it, all those screenshots, ...": said twice
_AGAIN = re.compile(
    rf"(?P<w>\b{_STUFF}\b[^,.]{{0,80}}),\s*(?:so |like |basically |i mean )?(?:all )?(?:of )?(?:the|those|these|my) {f._KINDS_MANY}(?=\s*,|\s+(?:and|then)\b)",
    re.I,
)
_TAKE = rf"(?:take|get|grab|select|highlight|find|collect|gather|{f._MOVES})"
_PUT_IN_IT = re.compile(
    rf"^{_TAKE} (?P<w>[^.]+?)(?:\s*[,.]\s*(?:and )?(?:then )?|\s+(?:and (?:then )?|then ))(?:i want you to )?{f._MAKES}(?: me)? (?P<f>(?:an?|another|one)?(?: ?(?:new|separate|single))* ?{f._FOLDER}(?: [^.,]*?)?)"
    rf"(?:\s*[,.]\s*(?:and )?(?:then )?|\s+(?:and (?:then )?|then ))(?:{f._MOVES}|stick|place) (?:all (?:of )?)?(?:them|those|these|it|everything|{f._KINDS_MANY}|(?:the|those|these) {f._KINDS_MANY})(?: all| files)? (?:{_IN}|to) (?:{_IT}|the {f._FOLDER})(?P<n> {_NAMED} (?:(?!\band\b)[^,.])+?)?(?=$|\s*[,.]|\s+(?:and|then)\b)",
    re.I,
)
# "... into a new folder in Media and call it Stills"
_CALL_IT = re.compile(
    rf"(?P<f>\b(?:an?|another|one) (?:new |separate )?{f._FOLDER})(?P<p> {_IN} (?:(?!\b(?:and|{_NAMED[3:-1]})\b)[^,.])+?)?(?:\s*[,.])?\s+(?:and )?(?:then )?(?:call|name) (?:it|that|(?:that|the)(?: new)? {f._FOLDER}) (?P<n>(?:(?!\band\b)[^,.])+?)(?=$|\s*[,.]|\s+(?:and|then)\b)",
    re.I,
)
_JOIN = r"(?:\s*[,.;]+\s*(?:(?:and|then)\s+)*|\s+(?:(?:and|then)\s+)+)"
# "... and inside of that make a folder called Math", "In it, make folders called A and B"
_INSIDE_MAKE = re.compile(
    rf"(?P<j>^|{_JOIN})(?P<also>also )?{_IN} (?:(?P<p>{_EACH}|{_IT}),? (?:(?:please |also |i want (?:you to )?|you should |there should be )?(?P<v>{f._MAKES}|put|have)?(?: me)? ?)|(?P<p2>[^,.]{{1,60}}?),? (?:please |also |i want (?:you to )?|you should )?(?:{f._MAKES}|put|have)(?: me)? )(?P<w>(?:(?:an?|another|one|{_N}|some) )?{_NEW}{_THING})\b(?P<t>[^.]*?)(?=$|\.|{_JOIN}(?:{f._VERBS}|also|{_IN} )\b)",
    re.I,
)
# "Put three folders in it: Math, Science and English"
_PUT_FOLDERS = re.compile(
    rf"\b(?:put|have|stick) (?P<w>(?:an?|another|one|{_N}|some) {_NEW}{_THING}) (?={_IN} {_IT}|{_NAMED}|{_IN}\b)", re.I
)
# "... and a folder called Audio"
_AND_ONE = re.compile(
    rf"(?:\s*,\s*(?:(?:and|then) )*|\s+(?:(?:and|then) )+)(?:also )?(?=(?:an?|another|one(?: more)?) {_NEW}{_THING} (?:{_IN} {_IT} )?(?:{_NAMED}\b|for (?!me\b|my\b|the\b|all\b|it\b|them\b))|folder (?!(?:in|with|and|to|from|for|on|is|that)\b)\w)",
    re.I,
)
_ONLY_NAMES = rf"(?:(?!\b(?:{_FOLDERS}|files?|in|inside|within|for|called|named|{f._VERBS})\b)[^.])+?"
# "Inside Film make Footage, Audio and Edits", once folders are being made
_INSIDE_NAMES = re.compile(
    rf"(?P<j>{_JOIN}){_IN} (?P<p>{_EACH}|{_IT}|[^,.]{{1,60}}?),? {f._MAKES} (?P<n>(?-i:(?!an? ))(?!(?:the|my|some|another|one|{_N}|me)\b){_ONLY_NAMES})(?: {_FOLDERS})?(?=$|\.|{_JOIN}(?:{f._VERBS}|also|{_IN} )\b)",
    re.I,
)
# "Create Day 1, Day 2 and Day 3 folders"
_NAMES_FOLDERS = re.compile(
    rf"\b(?P<v>{f._MAKES}) (?P<n>(?!(?:an?|the|my|some|another|one|new|{_N}|me)\b){_ONLY_NAMES},? and {_ONLY_NAMES}) folders(?= {_IN} |$|\s*[,.])",
    re.I,
)
# "I want the X folder to be inside of Y"
_WANTED = re.compile(
    rf"^(?:(?:i want|i need|i'd like|i would like) (?P<w>(?!you\b|to\b).+?) (?:to (?:be|go|move)|put|moved|placed)(?: put| moved)?|(?:make it so|make sure|have it so)(?: that)? (?P<w2>.+?) (?:is|are|goes?|ends? up|sits?)(?: put| moved)?) (?:{_IN}|to) ",
    re.I,
)
# "Everything from X should just be in Media", "the Math folder belongs in Documents"
_BELONGS = re.compile(
    rf"^(?P<w>(?:everything|all|the|my|those|these)\b(?:(?!\b(?:and|then|which|that)\b)[^,.])*?) (?:(?:should|has to|have to|needs? to|must|ought to)(?: just| really| all| also)* (?:be|go|live|sit|end up|move|belong)|(?:really |all |actually )?(?:belongs?|goes))(?: loose| put| moved)? (?:{_IN}|to|on) ",
    re.I,
)
_WANT_ONE = re.compile(
    rf"^(?:i want|i need|i'd like|i would like|there should be) (?=(?:an?|some|{_N}) {_NEW}{_FOLDERS}\b)", re.I
)
# "... and then that folder should go into Media"
_IT_GOES = re.compile(
    rf"(?<=[\s,.])(?P<w>(?:that|the(?: new)?) {f._FOLDER}|that|it) (?:should|needs to|has to|must|goes|can)(?: then| also)?(?: be)?(?: go| moved| put| move)? (?=(?:{_IN}|to) )",
    re.I,
)
# "Move A into B and C into D"
_TWO_MOVES = re.compile(
    rf"(?P<one>\b(?P<v>{f._MOVES}) (?:(?!\b(?:and|then)\b)[^.])+? (?:to|into) (?:(?!\b(?:and|then)\b)[^.])+?)\s*,?\s+and (?=(?:(?:all )?(?:the|my)|all|everything) (?:(?!\b(?:and|then|{f._VERBS})\b)[^.,])+? (?:to|into) )",
    re.I,
)


# "In my Downloads I have test video files. Put that folder in ..."
_SCENE_BARE = re.compile(
    rf"^(?:so[\s,]+)?(?:in|on) (?P<a>(?:my|the) [^.,]{{2,40}}?),? {_HAVE} (?P<n>(?!(?:an?|some|many|lots|the|{_N}|too|this|these)\b)[^.,]{{2,60}}?)\s*[.,]+\s*(?:and |so |then |now )*(?P<rest>[^.]*\bthat {f._FOLDER}\b.*)$",
    re.I,
)
# "Two folders in Media, one called Before and one called After"
_ONE_EACH = re.compile(
    rf"(?P<h>\b(?:sub)?folders(?: {_IN} (?:(?!\bone\b)[^,.])+?)?)\s*[,:]?\s+(?P<o>(?:the first(?: one)?|one) (?:{_NAMED}|for) .+?,?(?: and|,)(?: then)? (?:the (?:second|other|last)(?: one)?|one|another(?: one)?|the other) (?:{_NAMED}|for) [^.]+)",
    re.I,
)
_ONE_OF = re.compile(
    rf"(?P<s>\s*,\s*(?:and )?|\s+and |^)(?:the (?:first|second|third|fourth|fifth|other|last)(?: one)?|one|another(?: one)?) (?:{_NAMED}|for) ",
    re.I,
)
# "... and a Labs folder inside it", "with a Labs folder in it"
_X_FOLDER = re.compile(
    rf"(?P<b>(?:\bwith|\bcontaining|\band|,) )(?P<a>an?|another) (?:new )?(?!(?:{_NOT_A_NAME})\b)(?P<x>(?:(?!(?:{_NAMED[3:-1]}|in|on|for|of|with|and|from|to|new|empty|separate|sub|folder|file)\b)[\w'&-]+ ){{1,3}}?)folder\b(?=\s*(?:$|[,.])| {_IN} {_IT}| and\b)",
    re.I,
)


def _spread(said: str) -> str:
    """ "Put A in B, C on D and E in F": a verb for each."""
    m = re.match(rf"({f._MOVES}) (.+)$", said, re.I)
    if m is None or re.search(rf"\b(?:then|{f._VERBS}|{_NAMED[3:-1]})\b", m[2], re.I):
        return said
    parts = re.split(r"\s*,\s*(?:and\s+)?|\s+and\s+", m[2])
    each = re.compile(
        r"(?:(?:all|everything) |(?:the|my|this) )(?:(?!\b(?:in|on|to|into)\b).)+ (?:in|on|to|into|onto) \S.*", re.I
    )
    if len(parts) < 2 or not all(each.fullmatch(p) for p in parts):
        return said
    return " and ".join(f"{m[1]} {p}" for p in parts)


def _wanted(said: str) -> str:
    said = _WANTED.sub(lambda m: f"move {m['w'] or m['w2']} into ", said)
    if (m := _BELONGS.match(said)) and re.search(
        rf"\beverything\b|\b(?:{f._KIND}|{f._KINDS_MANY}|{_FOLDERS})\b", m["w"], re.I
    ):
        said = f"move {m['w']} into {said[m.end() :]}"
    return _IT_GOES.sub(r"move \g<w> ", _WANT_ONE.sub("make ", said))


def _in_scene(rest: str, where: str) -> str:
    """`rest` with "those files inside of it" and "it" said in full."""

    def files(m: re.Match) -> str:
        kind = (m.groupdict().get("k") or "").lower()
        whole = m.groupdict().get("all") or re.fullmatch(r"stuff|things?|contents?", kind)
        return f"{'everything' if whole else f'all the {kind}'} in {where}"

    out, n = _THOSE.subn(files, rest, count=1)
    if not n:
        out, n = _THAT.subn(where, rest, count=1) if _THAT.search(rest[:60]) else (rest, 0)
    if not n:
        out, n = _THOSE_BARE.subn(files, rest, count=1)
    return out if n else ""


_A_SHOOT = r"(?:most recent|recent|latest|newest|last) (?:photo |video |film )?shoot"
_SHOOT_FOLDER = re.compile(rf"(?<!called )(?<!named )\b(?:the |my |that )?(?P<n>{_A_SHOOT}) {f._FOLDER}\b", re.I)
_IN_SHOOT = re.compile(rf"\b(?P<i>in(?:side)?(?: of)?|within) (?:the )?(?P<n>{_A_SHOOT})\b", re.I)


def shoot_folder(said: str) -> tuple[str, bool] | None:
    """A folder called Most Recent Shoot, and not the shoot on the card (21
    December: "the files inside of most recent shoot" copied the whole card).
    The request with the folder said in full, and whether it is one for sure."""
    out, n = _SHOOT_FOLDER.subn(r"the \g<n> folder", said)
    if n:
        return _IN_SHOOT.sub(
            lambda m: (
                m[0] if re.match(rf" {f._FOLDER}\b", m.string[m.end() :], re.I) else f"{m['i']} the {m['n']} folder"
            ),
            out,
        ), True
    said = re.sub(
        rf"^(open(?: up)?|go to|rename|delete) (?:the )?({_A_SHOOT})(?=$| to )", r"\1 the \2 folder", said, flags=re.I
    )
    if _SHOOT_FOLDER.search(said):
        return said, True
    out, n = _IN_SHOOT.subn(r"\g<i> the \g<n> folder", said)
    return (out, False) if n else None


_INTO = r"(?:into|inside(?: of)?|in|to|under|within)"
_INTO_CHAIN = re.compile(
    rf"(?:\s*[,.?!]+\s*|\s+)(?:(?:and|then)\s+)*(?:(?:{f._MOVES}|stick) (?:it|them|those|these|that|everything)(?: all)? )?{_INTO} (?=(?:an?|another|one|the|my) )",
    re.I,
)
_NEXT_IN = re.compile(
    rf"\s*[,.?!]*\s+(?:(?:and|then|also)\s+)*(?:{f._MOVES}|stick) (?:it|(?:that|this)(?: whole| entire| new)?(?: {f._FOLDER})?|the (?P<n>[^,.?!]{{1,60}}?)(?: {f._FOLDER})?) {_INTO} ",
    re.I,
)
_UNDER = re.compile(
    rf"^(?P<p>(?:the |my )?(?:media|downloads|documents|desktop|[\w' ]{{1,40}}? folder)) (?:under|in|inside(?: of)?|within) (?P<f>(?:an?|another) {_NEW}{f._FOLDER} {_NAMED} .+)$",
    re.I,
)


_MORE_THAN_FILES = re.compile(
    rf"\b(?:called|named|into|then)\b|[.?!]|\band (?:{f._MOVES}|{f._MAKES}|call|name|open|rename)\b", re.I
)
_INTO_LATER = re.compile(
    rf"(?<!^)\binto\b|\b(?:{f._MOVES}|stick) (?:them|those|these)\b|^(?:(?!\b(?:called|named)\b).)*\b(?:{f._MOVES}|stick) it\b",
    re.I,
)


def chained(said: str) -> tuple[str, f.Place] | None:
    """ "WHAT and put it into a folder called A which is inside of a folder
    called B, and then put B in Media": (WHAT, A in B in Media), or None when it
    is not two folders deep or says more than that."""
    said = said.strip(" ,.!?")
    said = re.sub(
        r"\s*,?\s+(?:which|that) (?:is|are|will be|should be|goes|go)(?: right)? (?=(?:in|inside|into|under)\b)",
        " ",
        said,
        flags=re.I,
    )
    for m in _INTO_CHAIN.finditer(said):
        place, what, rest = None, said[: m.start()].strip(" ,.!?"), said[m.end() :]
        if _MORE_THAN_FILES.search(what):
            return None
        if re.fullmatch(r"(?:in|inside|inside of|under|within|to)", m[0].strip(), re.I) and _INTO_LATER.search(rest):
            continue  # "in the X folder" is where they are
        links = [*_NEXT_IN.finditer(rest), None]
        start, called = 0, None  # `called`: the folder that is put in the next one, by its name
        for link in links:
            piece = rest[start : link.start() if link else None].strip(" ,.!?")
            if place is not None and called is not None and f.likeness(called, _outer(place).name, True) < 4:
                break  # another folder than the one all of it is in
            if u := _UNDER.match(piece):  # "the media folder under a folder called X": X is in it
                piece = f"{u['f']} in {u['p']}"
            inner = f._place(piece, True) or f._place(piece)
            if (
                inner is None
                or not _simple(inner)
                or place is not None
                and not (_outer(place).new or _outer(place).maybe)
            ):
                break
            place = f._innermost(place, inner)
            if link:
                start, called = link.end(), link["n"]
        else:
            if place.inside is not None and (place.new or place.maybe):
                return what, place
    return None


def _outer(place: f.Place) -> f.Place:
    return _outer(place.inside) if place.inside else place


def _simple(place: f.Place) -> bool:
    if place.here or place.there or place.disk or place.known is None and not place.name:
        return False
    if re.search(rf"\b(?:and|then|with|which|{f._MOVES}|{f._MAKES}|open|rename)\b|[.?!]", place.name, re.I):
        return False
    return place.inside is None or _simple(place.inside)


def in_place(place: f.Place, where: f.Place) -> f.Place:
    """`place`, in `where` when it does not say where its outer folder goes."""
    outer = _outer(place)
    return f._innermost(place, where) if outer.new or outer.maybe else place


def plain(said: str) -> str:
    said = re.sub(rf"\bfile (?={f._FOLDER}s?\b)", "", said, flags=re.I)  # "my downloads file folder"
    said = re.sub(
        r"(?<=[\w]) (?:that(?:'s| is| are)|which (?:is|are)|located|sitting)(?= (?:in(?:side)?(?: of)?|on) (?!there\b|it\b))",
        "",
        said,
        flags=re.I,
    )
    said = re.sub(rf"\banother one(?= (?:{_IN}|{_NAMED})\b)", "another folder", said, flags=re.I)
    if re.search(rf"\b{_FOLDERS}\b", said, re.I):  # "make one called Stills"
        said = re.sub(rf"\b({f._MAKES}(?: me)?) one(?= {_NAMED}\b)", r"\1 a folder", said, flags=re.I)
    # "Put the files inside of Shoot inside of a folder called Media": the first is where they are
    said = re.sub(
        rf"^(?P<v>{f._MOVES}) (?P<w>everything|(?:all )?(?:of )?(?:the |my |those |these )?{f._KINDS_MANY}) (?:in|inside(?: of)?|within) (?P<x>(?!(?:an?|another|it|there)\b)(?:(?!\b(?:in|into|inside|to|and|then|called|named)\b)[^,.])+?) (?:in|into|inside(?: of)?) (?=(?:an?|another) {_NEW}{f._FOLDER}\b)",
        r"\g<v> \g<w> from \g<x> into ", said, flags=re.I,
    )  # fmt: skip
    said = re.sub(rf"\bset up (?=(?:an?|the|some|{_N}) (?:[\w']+ ){{0,3}}{_THING}\b)", "make ", said, flags=re.I)
    said = re.sub(
        r"\s*,?\s+(?:which|that|and it|and that) (?:should |needs to |has to |will |can )?(?:goes|go|be|belongs?|is)(?: right)? (?=(?:in|inside|into)\b)",
        " ",
        said,
        flags=re.I,
    )
    said = re.sub(
        r"\s+(?:up|over|down|back down)(?= (?:in|on)?to )|\b(?:\w+) (?:folders|levels) deep,?\s+", "", said, flags=re.I
    )
    said = re.sub(rf"\b(?:and )?inside(?= (?:also )?{f._MAKES}\b)", "and inside of it", said, flags=re.I)
    said = re.sub(r"\s+for (?:me|us)$", "", said, flags=re.I)
    said = _wanted(said)
    said = re.sub(
        rf"\b(?:an?|one) ((?:sub)?folder)s? (?:for|{_NAMED}) each(?: one)? of(?: the following)?:? ",
        r"\1s called ",
        said,
        flags=re.I,
    )
    said = re.sub(rf"\b({f._FOLDER}) for (?:my|the|our|all) [^,.]+? (?={_NAMED} )", r"\1 ", said, flags=re.I)
    said = re.sub(
        r"\badd (?P<n>(?-i:(?!an? ))(?!(?:the|my)\b)[^.,]+(?:,[^.,]+)*?,? and [^,.]+?) folders to (?=\w)",
        r"make folders called \g<n> in ",
        said,
        flags=re.I,
    )
    said = re.sub(
        rf"^({f._MAKES}) (?:the )?(?:path )?(?=[\w .'-]+(?:/[\w .'-]+)+$)(?![^/]*\b{_FOLDERS}|[^/]*\b(?:cop(?:y|ies)|duplicate) of\b)",
        r"\1 folder ",
        said,
        flags=re.I,
    )
    said = re.sub(r"\b(in|on|from|of|to|into) (the|my|that) (same )?(?=(?:the|my) )", r"\1 ", said, flags=re.I)
    if (m := _SCENE.match(said)) and (rest := _ASKS.sub("", m["rest"])):
        # "I have a folder called X in my downloads"
        name, at = m["n"].strip(), m["a"] or m["b"]
        if (
            at is None
            and (cut := re.search(r" (?:in|on|inside(?: of)?) ((?:my |the )?[\w' ]+)$", name, re.I))
            and f._place(cut[1], True)
        ):
            name, at = name[: cut.start()], cut[1]
        where = f"the {name} folder" + (f" in {at}" if at else "")
        if told := _in_scene(_wanted(rest), where):
            said = told
    elif m := _SCENE_BARE.match(said):
        if f._place(m["a"], True) and (told := _in_scene(_ASKS.sub("", m["rest"]), f"the {m['n']} folder in {m['a']}")):
            said = told
    said = _ONE_EACH.sub(lambda m: f"{m['h']} called {_ONE_OF.sub(lambda o: ', ' if o['s'] else '', m['o'])}", said)
    said = _spread(said)
    if re.search(rf"\b{f._MAKES}\b", said, re.I):
        said = _X_FOLDER.sub(lambda m: f"{m['b']}{m['a']} folder called {m['x'].strip()}", said)
    said = _AGAIN.sub(r"\g<w>", said)
    said = re.sub(r"\s+inside(?=$|\s*[,.]|\s+(?:and|then)\b)", " in it", said, flags=re.I)
    said = _PUT_IN_IT.sub(lambda m: f"move {m['w']} into {_a(m['f'])}{m['n'] or ''}", said)
    said = _CALL_IT.sub(lambda m: f"{m['f']} called {m['n']}{m['p'] or ''}", said)
    # "Make a folder in Media called Film with the files from X in it"
    said = re.sub(
        rf"^{f._MAKES}(?: me)? (?P<a>an?|another|the|one)? ?(?:new )?(?P<f>{f._FOLDER})(?P<p> {_IN} (?:(?!\b(?:with|and|{_NAMED[3:-1]})\b)[^,.])+?)?(?P<n> {_NAMED} (?:(?!\b(?:with|and)\b)[^,.])+?)?(?P<p2> {_IN} (?:(?!\b(?:with|and)\b)[^,.])+?)? (?:with|out of|from) (?P<w>(?:all|everything|the|these|those|my) (?!(?:following|folders?|names?)\b)(?:(?!\b(?:and then|then)\b)[^.,])+?)(?: (?:in|inside)(?: of)? it)?(?=$|[,.]| and then\b)",
        lambda m: f"move {m['w']} into a new folder{m['n'] or ''}{m['p'] or m['p2'] or ''}" if m["p"] or m["p2"] else m[0],
        said, flags=re.I,
    )  # fmt: skip
    said = _PUT_FOLDERS.sub(r"make \g<w> ", said)

    def inside(m: re.Match) -> str:
        place = m["p"] or m["p2"]
        if m["p"] and m["v"] is None and not m["j"]:
            return m[0]
        return f"{' and ' if m['j'] else ''}make {m['w']} in {'it first' if re.fullmatch(_IT, place, re.I) and not m['also'] else place}{m['t']}"

    # "... with a folder called 2026, and inside 2026 a folder called Receipts"
    said = re.sub(
        rf"(?P<j>{_JOIN})(?P<i>{_IN}) (?P<p>[^,.]{{1,50}}?),? (?=(?:an?|another) {_NEW}{_THING} (?:{_NAMED}|for)\b)",
        lambda m: f"{m['j']}{m['i']} {m['p']} make " if re.search(rf"(?:{_NAMED}|,|\band) {re.escape(m['p'])}\b", said[: m.start()], re.I) else m[0],
        said, flags=re.I,
    )  # fmt: skip
    for _ in range(8):
        if (now := _INSIDE_MAKE.sub(inside, said, count=1)) == said:
            break
        said = now
    if re.search(rf"\b{f._MAKES} [^.]*{_FOLDERS}", said, re.I):
        for _ in range(8):
            if (
                now := _INSIDE_NAMES.sub(
                    lambda m: (
                        f" and make folders called {m['n']} in {'it first' if re.fullmatch(_IT, m['p'], re.I) else m['p']}"
                    ),
                    said,
                    count=1,
                )
            ) == said:
                break
            said = now
        said = _NAMES_FOLDERS.sub(r"\g<v> folders called \g<n>", said)
    # "... in a folder called A, inside a folder called B, inside Media"
    said = re.sub(
        rf"(?P<b>\b(?:{f._FOLDER}|{_NAMED} [^,.]{{1,50}}?)),\s+(?=(?:inside(?: of)?|in|within) (?!{_IT}\b|{_EACH}\b))",
        r"\g<b> ",
        said,
        flags=re.I,
    )
    # "... into Media, into a new folder called Film"
    said = re.sub(
        rf"\b(?:to|into|in) (?P<p>[^,.]{{2,50}}?),\s+(?:in|into|inside(?: of)?) (?P<f>(?:an?|another) {_NEW}{f._FOLDER}(?: {_NAMED} (?:(?!\band\b)[^,.])+?)?)(?=$|[,.]|\s+(?:and|then)\b)",
        r"into \g<f> in \g<p>",
        said,
        flags=re.I,
    )
    # "... in Media in a new folder called Film"
    said = re.sub(
        rf"(?:\b(?:to|into)|(?<=\bit )in|(?<=\bthem )in|(?<=\bthat )in) (?P<p>(?:the |my )?(?:media|downloads|documents|desktop|(?:(?!(?:in|to|and|a|an|new)\b)[\w']+ ){{1,4}}folder)) (?:in|into|inside(?: of)?) (?P<f>(?:an?|another) {_NEW}{f._FOLDER} {_NAMED} (?:(?!\b(?:and|in)\b)[^,.])+?)(?=$|[,.]|\s+(?:and|then)\b)",
        r"into \g<f> in \g<p>",
        said,
        flags=re.I,
    )
    if re.search(rf"\b{f._MAKES}\b", said, re.I):
        said = _AND_ONE.sub(" and make also ", said)
    for _ in range(6):
        if (now := _TWO_MOVES.sub(r"\g<one> and \g<v> ", said, count=1)) == said:
            break
        said = now
    return said


def _a(folder: str) -> str:
    return folder if re.match(r"(?:an?|another|one) ", folder, re.I) else f"a {folder.strip()}"


# ------------------------------------------------------------------ whole trees

_KIDS = re.compile(
    rf",?\s+(?:with|containing|that (?:has|contains|have)|which (?:has|contains)|and (?:it|that) (?:has|should have))\s+(?=(?:(?:an?|another|one|{_N}|some|the)\s+)?{_NEW}{_THING}\b)",
    re.I,
)
_KIDS_BARE = re.compile(
    rf",?\s+(?:with|containing)\s+(?P<t>(?!(?:all|every|everything|my|the|these|those|this|that|selection|them)\b).+?) (?:{_IN} (?:it|there)|as (?:sub)?folders)$",
    re.I,
)
_EACH_WITH = re.compile(
    r",?\s+(?:and )?(?:each|all|both)(?: (?:one|of (?:them|those|these)))? (?:with|containing|having|has|have)\s+", re.I
)
_RANGE = re.compile(
    r"(?P<w>.*?)\s*(?P<a>\d{1,3}) ?(?:through|to|thru|until|till|-|\u2013) ?(?:(?P<w2>\D*?)\s*)?(?P<b>\d{1,3})", re.I
)
_BAD_NAME = re.compile(
    rf"\b(?:that says|saying|which says|with (?:all|my|the|some)|for all|and then|{f._FOLDER}s?)\b|[\n?]|^(?:it|them|that|this|there|me|my|the)$|^(?:each|every)\b", re.I
)  # fmt: skip
MAX_MADE = 60


class Bad(Exception):
    """It makes folders, in words that are not read here."""


_DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()


def _row(words: str) -> list[str]:
    """ "January through March", "each day of the week"."""
    for row, all_of in (
        (f._MONTHS, r"(?:each|every|all)(?: of)?(?: the)?(?: (?:twelve|12))? months?(?: (?:of|in) the year)?"),
        (_DAYS, r"(?:each|every) day(?: of the week)?|all (?:seven |7 )?days(?: of the week)?"),
    ):
        names = [n.capitalize() for n in row]
        if re.fullmatch(all_of, words, re.I):
            return names
        if (
            (m := re.fullmatch(r"(\w+) (?:through|to|thru|until|till) (\w+)", words, re.I))
            and m[1].capitalize() in names
            and m[2].capitalize() in names
        ):
            a, b = names.index(m[1].capitalize()), names.index(m[2].capitalize())
            return names[a : b + 1] if a < b else []
    return []


def _digits(words: str) -> str:
    return re.sub(
        rf"\b(?:{'|'.join(f._NUMBERS)})\b(?=$|\s+(?:through|to|thru)\b)",
        lambda m: str(f._NUMBERS[m[0].lower()]),
        words,
        flags=re.I,
    )


def _names(words: str, many: bool, count: int = 0) -> list[str]:
    words = words.strip(" ,.:;!?\"'\u201c\u201d")
    if many and (row := _row(words)):
        names = row
    elif not many:
        if re.search(r"\band\b", words, re.I):
            raise Bad
        names = [words]
    elif m := _RANGE.fullmatch(_digits(words)):
        a, b = int(m["a"]), int(m["b"])
        if not a < b <= a + MAX_MADE or (m["w2"] or "").strip().lower() not in ("", m["w"].strip().lower()):
            raise Bad
        names = [f"{m['w']} {i}".strip() for i in range(a, b + 1)]
    else:
        names = [
            f._name(re.sub(r"^(?:one (?:called|named|for)|and|also) ", "", n.strip(), flags=re.I))
            for n in re.split(r"\s*,\s*(?:and\s+)?|\s+and\s+|\s*;\s*|\s+&\s+", words, flags=re.I)
        ]
    if not all(names) or any(_BAD_NAME.search(n) or len(n.split()) > 8 or n.startswith(".") for n in names):
        raise Bad
    if count and len(names) != count or len({n.lower() for n in names}) != len(names):
        raise Bad  # "three folders called Math and Science"
    return names


class Maker:
    """Reads one "make ..." after another into the tree they describe."""

    def __init__(self):
        self.paths: list[tuple[str, ...]] = []
        self.blank: set[tuple[str, ...]] = set()
        self.last: list[tuple[str, ...]] = []  # what the last words made
        self.topic: tuple[str, ...] | None = None  # "it", in "... inside it and ... inside it"
        self.to: f.Place | None = None
        self.open = False  # the step before was one of these
        self.follows = False  # something was done before it, so there is an "it"

    def it(self) -> tuple[str, ...]:
        folders = [p for p in self.last if p not in self.blank]
        return folders[0] if len(folders) == 1 else self.last[0][:-1]

    def step(self) -> f.Step:
        root = self.paths[0]
        single = len(self.paths) == 1 and not self.blank
        return f.Step(
            "create", to=self.to, name=root[0], paths=() if single else tuple(self.paths),
            blank=tuple(p for p in self.paths if p in self.blank), at=self.it(),
        )  # fmt: skip

    def read(self, part: str) -> f.Step | None:
        """The tree with this part in it, or None when `part` makes nothing.
        Raises Bad when it makes something that cannot be read."""
        part = re.sub(
            rf"^({f._MAKES}(?: me)?(?: also)? (?:an? |some |{_N} )?)(?:empty|blank) (?={_THING}\b)",
            r"\1",
            part,
            flags=re.I,
        )
        part = re.sub(
            rf"^({f._MAKES}(?: me)?(?: also)?) (an?|another|the) (?:new )?(?!{_NEW[:-1]}?{_THING}\b|(?:{_NOT_A_NAME})\b)((?:(?!(?:{_NAMED[3:-1]}|in|on|for|of|with|and|from|to|folder|file)\b)[\w'&-]+ ){{1,4}}?)folder\b(?P<t>.*)$",
            lambda m: (
                f"{m[1]} {m[2]} folder{m[4]}"
                if re.search(_NAMED, _KIDS.split(m[4])[0], re.I)
                else f"{m[1]} {m[2]} folder{m[4]} called {m[3].strip()}"
                if re.match(rf"\s+(?:{_IN}|on)\b", m[4], re.I) and not _KIDS.search(m[4]) and "," not in m[4]
                else f"{m[1]} {m[2]} folder{_KIDS.split(m[4])[0]} called {m[3].strip()}{m[4][len(_KIDS.split(m[4])[0]) :]}"
                if re.match(rf"\s+(?:{_IN}|on)\b", m[4], re.I) and _KIDS.search(m[4])
                else f"{m[1]} {m[2]} folder called {m[3].strip()}{m[4]}"
            ),
            part,
            flags=re.I,
        )  # "a Math folder in Documents"
        m = re.match(rf"{f._MAKES}(?: me)?(?P<also> also)? {_HEAD}", part, re.I)
        if m is None:
            self.open = False
            return None
        tail = part[m.end() :]
        if re.match(
            rf"\s+(?:(?:with|out of|from) (?:all|every|these|this|those|the|my|selection)\b|{_NAMED} .+? (?:with|out of|from) (?:all|every|these|this|those|the|my)\b)",
            tail,
            re.I,
        ):
            self.open = False
            return None  # "a folder with the vibe test files in it"
        kept = (list(self.paths), set(self.blank), list(self.last), self.topic, self.to, self.open)
        try:
            return self._read(m, tail)
        except Bad:
            self.paths, self.blank, self.last, self.topic, self.to, self.open = kept
            raise

    def _read(self, m: re.Match, tail: str) -> f.Step | None:
        kids = ""
        if (cut := _EACH_WITH.search(tail)) and (_MANY.fullmatch(m["k"]) or not _KIDS.search(tail[: cut.start()])):
            tail, kids = tail[: cut.start()], tail[cut.end() :]
        elif cut := _KIDS.search(tail):
            tail, kids = tail[: cut.start()], tail[cut.end() :]
        elif cut := _KIDS_BARE.search(tail):
            tail, kids = tail[: cut.start()], f"folders called {cut['t']}"
        place, names = self._where(tail, m)
        if m["k"].lower().endswith("s") is False and re.match(
            r"\s*,?\s*for (?:my|the|our|all|this|these|those|every|each|you|us)\b", tail, re.I
        ):
            raise Bad  # "a new folder for my photos app"
        if not names:
            if isinstance(place, f.Place) and not (self.open or kids or place.there or _MANY.fullmatch(m["k"]) or re.fullmatch(_BLANK, m["k"], re.I)):
                return None  # "make a new folder on the desktop": an untitled one
            if self.open or kids or _MANY.fullmatch(m["k"]) or re.fullmatch(_BLANK, m["k"], re.I) or place:
                raise Bad
            self.open = False
            return None  # "make a new folder": as before
        if isinstance(place, list):  # in what was just made
            parents = place
        elif place is None and self.open and m["also"]:
            parents = list(dict.fromkeys(p[:-1] for p in self.last))
        elif place is None and self.open:  # beside the first, not in it
            parents = [()]
        else:
            if self.open and place != self.to or not self.open:
                if self.open and (inner := self._known(place)) is not None:
                    parents = [inner]
                else:
                    self.paths, self.blank, self.last, self.topic, self.to = [], set(), [], None, place
                    parents = [()]
            else:
                parents = [()]
        self._add(parents, names)
        if kids:
            self._children(kids)
        if len(self.paths) > MAX_MADE:
            raise Bad
        self.open = True
        return self.step()

    def _known(self, place: f.Place | None) -> tuple[str, ...] | None:
        """A folder of this tree, by its name: "inside of Math"."""
        if place is None or not place.name or place.new or place.inside:
            return None
        found = [p for p in self.paths if p not in self.blank and f.likeness(place.name, p[-1], True) >= 4]
        return found[-1] if found else None

    def _add(self, parents: list[tuple[str, ...]], names: list[str]) -> None:
        self.last = [(*p, *n.split("/")) for p in parents for n in names]
        for path in [
            q[: i + 1] for q in self.last for i in range(len(q) - 1) if q[: i + 1] not in self.paths
        ] + self.last:
            if len(path) > 10:
                raise Bad
            if path not in self.paths:
                self.paths.append(path)
            if re.search(r"\.\w{1,5}$", path[-1]) and path[-1] in self.files:
                self.blank.add(path)

    files: frozenset = frozenset()

    def _titled(self, names: list[str], kind: str) -> list[str]:
        """The names of what is made; a file gets its ending."""
        if not re.fullmatch(_BLANK, kind, re.I):
            self.files = frozenset()
            return names
        end = _BLANKS[kind.split()[0].lower() if " " in kind else ""]
        names = [re.sub(rf"\s+dot\s+({end})$", r".\1", n, flags=re.I) for n in names]
        names = [re.sub(r"\s+dot\s+(txt|md|csv|html|json|py)$", r".\1", n, flags=re.I) for n in names]
        names = [n if re.search(r"\.(?:txt|md|csv|html|json|py)$", n, re.I) else f"{n}.{end}" for n in names]
        if not end and any(n.endswith(".") for n in names):
            raise Bad  # "a file called X": which kind?
        self.files = frozenset(names)
        return names

    def _children(self, kids: str) -> None:
        deeper = ""
        if cut := _EACH_WITH.search(kids):
            kids, deeper = kids[: cut.start()], kids[cut.end() :]
        elif cut := _KIDS.search(kids):  # "... a folder called Math that has a folder called Homework"
            kids, deeper = kids[: cut.start()], kids[cut.end() :]
        m = re.match(_HEAD, kids, re.I)
        if m is None:
            raise Bad
        tail = re.sub(rf"\s+(?:{_IN} (?:it|there|that)|inside)$", "", kids[m.end() :], flags=re.I)
        tail = re.sub(rf"^\s+(?:{_IN} (?:it|there|that)|inside)(?: of it)?\b", "", tail, flags=re.I)
        tail = re.sub(rf"^\s*[,:]?\s*(?:{_NAMED}|for)?[\s,:]+", "", tail, flags=re.I)
        many = _MANY.fullmatch(m["k"]) is not None
        names = self._titled(_names(tail, many, self._count(m)), m["k"])
        self._add([p for p in self.last if p not in self.blank], names)
        if deeper:
            self._children(deeper)

    @staticmethod
    def _count(m: re.Match) -> int:
        n = (m["n"] or "").lower()
        return int(n) if n.isdigit() else f._NUMBERS.get(n, 0) if n != "one" else 0

    def _where(self, tail: str, m: re.Match) -> tuple[f.Place | list[tuple[str, ...]] | None, list[str]]:
        """(the place or the folders of this tree that it goes in, the names)."""
        many, count = _MANY.fullmatch(m["k"]) is not None, self._count(m)
        if not many and count > 1:
            raise Bad
        tail = tail.strip(" ,.")
        at, name = "", ""
        if re.search(r"\w ?[/>] ?\w", tail) and not re.search(_NAMED, tail, re.I):  # "Documents/School/Math"
            if re.search(r"(?:^|[/>])\s*\.", tail):
                raise Bad  # "..", and hidden folders
            path = [f._name(p) for p in re.split(r"\s*[/>]\s*", tail) if p.strip()]
            place = self._place(path[0]) if f._place(path[0], True) or self.open else None
            path = path[1:] if place is not None else path
            if place is None and path and (c := re.fullmatch(rf"(.+?) (?:{_IN}|on) (.+)", path[-1], re.I)) and (place := f._place(c[2], True)):
                path[-1] = c[1]  # "School/Biology/Notes in Documents"
            if not path or any(_BAD_NAME.search(p) for p in path):
                raise Bad
            return place, ["/".join(path)]
        if c := re.match(
            rf"(?:(?P<p>{_IN}|on|at) (?P<a>.+?))?\s*[,:]?\s*(?:{_NAMED}|\bfor\b(?! (?:me|it|them|that|this)\b)|:)[\s:]*(?P<n>.+)$",
            tail,
            re.I,
        ):
            at, name = c["a"] or "", c["n"]
        elif (many or not m["n"]) and not re.match(rf"(?:{_IN}|on|at)\b", tail, re.I):
            name = tail  # "with folders Raw, Audio and Exports"
        elif tail:
            at = re.sub(rf"^(?:{_IN}|on|at) ", "", tail, flags=re.I)
        place = self._place(at) if at else None
        if at and place is None:
            raise Bad
        if not at and name:
            for c in re.finditer(rf",? (?:{_IN}|on|at) ", name, re.I):
                after = name[c.end() :]
                sure = (
                    f._place(after, True) or f._bare(after)
                    if not re.search(rf",|\band\b(?! {_NAMED})", after) or re.search(_NAMED, after, re.I)
                    else None
                )
                if (
                    (known := self._place(after, only=True)) is not None
                    or sure is not None
                    and not (sure.there and not (self.open or self.follows))
                ):
                    place, name = known if known is not None else sure, name[: c.start()]
                    break
        if place is None and re.search(r"\b(?:in|inside|into)(?: of)? (?:it|there|that|them)$", name, re.I):
            raise Bad  # 23 December: a folder "Day 1 in it"
        if "/" in name:
            name = name.replace("/", "-")
        return place, self._titled(_names(name, many, count), m["k"]) if name else []

    def _place(self, words: str, only: bool = False) -> f.Place | list[tuple[str, ...]] | None:
        """`only`: just what is in the tree."""
        words = words.strip(" ,.")
        first = re.fullmatch(r"it first", words, re.I)
        if self.open:
            if first:  # "inside of that make ...": one further down
                self.topic = self.it()
                return [self.topic]
            if re.fullmatch(r"that(?: one| folder)?", words, re.I):
                self.topic = self.it()
                return [self.topic]
            if re.fullmatch(_IT, words, re.I):
                # "... Raw inside it and ... Audio inside it": both in the same one
                if self.topic is None or not any(p[:-1] == self.topic for p in self.last):
                    self.topic = self.it()
                return [self.topic]
            if re.fullmatch(_EACH, words, re.I):
                return [p for p in self.last if p not in self.blank] or None
            bare = re.sub(rf"^(?:the|that|my) | {f._FOLDER}$", "", words, flags=re.I)
            if (known := self._known(f.Place(name=bare))) is not None:
                self.topic = known
                return [known]
        if only:
            return None
        if first:
            return f.Place(there=True)
        if (
            "/" in words and (place := f._place(words)) is not None
        ):  # "at Documents/Classes/Math": made when it is not there
            return _maybe(place)
        return f._place(words, True) or (f._place(words) if not re.search(r",|\band\b", words) else None)


def _maybe(place: f.Place) -> f.Place:
    inside = _maybe(place.inside) if place.inside else None
    return replace(place, maybe=inside is not None and bool(place.name), inside=inside)


def joined(steps: list[f.Step]) -> list[f.Step]:
    """ "... into a new folder, put that folder in Media, and put that folder in
    another folder in Media": read as the place where it all ends up. The files
    move once, and nothing has moved yet when there is no Media."""
    out: list[f.Step] = []
    depth = 0  # which of the folders that `out[-1]` makes "that folder" is
    for step in steps:
        last = out[-1] if out else None
        follows = (
            last is not None and last.do == "move" and (last.to.new or last.to.maybe) and step.do == "move" and step.what.container
            and not (step.to.there or step.to.here or step.to.disk)
        )  # fmt: skip
        if not follows:
            out.append(step)
            depth = 0
            continue
        to = step.to
        if (to.new or to.maybe and last.to.new) and to.inside is None:  # beside it: where it would have been
            to = replace(to, inside=_at(last.to, depth).inside)
        out[-1] = replace(last, to=_set(last.to, depth, to))
        if step.to.new or step.to.maybe:
            depth += 1
    return out


def _at(place: f.Place, depth: int) -> f.Place:
    return _at(place.inside, depth - 1) if depth and place.inside else place


def _set(place: f.Place, depth: int, inside: f.Place) -> f.Place:
    if depth and place.inside:
        return replace(place, inside=_set(place.inside, depth - 1, inside))
    return replace(place, inside=inside)
