"""Questions that are answered by pointing: "where is the render button?", "how do I go to the color page in Resolve?".

The words only say what is asked for and where; finding it is brain/pointing.py. Two strengths. A request that says
"point", or names a control ("button", "tab"), or an app ("in Blender"), is one of these (`sure`). "Where's the color
wheel" with DaVinci Resolve in front may be, so it is only tried: without a control or a menu by that name the request goes
on as before (28 December 2026). Look-alikes stay where they were: places in the world, files, the weather, the pointer,
clicks, edits of text and homework."""

from __future__ import annotations

import re
from dataclasses import dataclass

# name as the app calls itself -> what people call it
APPS: dict[str, tuple[str, ...]] = {
    "DaVinci Resolve": ("davinci resolve", "da vinci resolve", "davinci", "da vinci", "resolve"),
    "Blender": ("blender",),
    "Fusion 360": ("fusion 360", "fusion three sixty", "autodesk fusion", "fusion360"),
    "Fusion": ("blackmagic fusion", "fusion 20", "fusion studio"),
    "Microsoft Word": ("microsoft word", "ms word", "word"),
    "Microsoft Excel": ("microsoft excel", "ms excel", "excel"),
    "Microsoft PowerPoint": ("microsoft powerpoint", "powerpoint", "power point"),
    "Finder": ("finder",),
    "System Settings": ("system settings", "system preferences", "mac settings", "the settings app"),
    "Notes": ("apple notes", "notes app", "notes"),
    "Mail": ("apple mail", "mail app", "mail"),
    "Safari": ("safari",),
    "Zen": ("zen browser", "zen"),
}
# Apps that are worked in: a "how do I" about them is about their controls. A browser shows someone else's page.
TOOLS = frozenset(APPS) - {"Safari", "Zen"}
# Their tabs are parts of the window, not pages of the web.
_TABBED = frozenset({"Microsoft Word", "Microsoft Excel", "Microsoft PowerPoint", "Blender", "DaVinci Resolve", "Fusion 360"})
BROWSERS = frozenset({"Safari", "Zen", "Google Chrome", "Helium"})

_LEAD = re.compile(r"^(?:(?:hey|ok|okay|so|um+|uh+|hi|please|tantis|tentis|and|also|now|wait|alright|all right)\b[\s,.!-]*)+", re.I)
# sounds of someone thinking, wherever they fall
_UMS = re.compile(r"\b(?:um+|uh+|erm)\b[\s,]*|(?<=,)\s*like\s*,|^\W*(?:so[\s,]+)?like[\s,]+|(?<=\byo )|^yo\b[\s,]*", re.I)
# why it is wanted says nothing about what is wanted
_PAUSE = re.compile(r"\b(you|i|to|the|me)\s*,\s*(?:like\s*,?\s*)?", re.I)  # "can you, uh, show me"
_REASON = re.compile(r"[\s,]+(?:so (?:that )?(?:i|it|we)|because|since|cuz|and i(?:'m| am) )\b.*$", re.I)
_ON_THIS_MAC = re.compile(r"\s+(?:on|in) (?:my|the|this) (?:mac|macbook|computer|laptop|screen|display)\b", re.I)
_TAIL = re.compile(r"[\s,.!?]*(?:please|thanks|thank you|for me|right now|again|on (?:my|the) screen|on screen|tantis)?[\s.!?]*$", re.I)
_POLITE = r"(?:(?:can|could|would|will) (?:you|u) (?:be able to |mind )?(?:please |just |quickly )?|would it be possible (?:for you )?to |please |i (?:need|want) you to |(?:do|can) you know |(?:can|could) you tell me |tell me )?"

# What a control is called; "file" and "window" are not: they are also things that are looked for elsewhere.
NOUNS = (
    "button|buttons|tab|tabs|menu|menus|icon|icons|option|options|setting|settings|tool|tools|panel|panels|pane|toolbar|sidebar|"
    "toggle|checkbox|check box|slider|dropdown|drop down|drop-down|field|box|inspector|timeline|workspace|page|mode|bar|"
    "ribbon|control|controls|switch|knob|dial|viewer|viewport|outliner|palette|wheel|wheels|curve|curves|editor|"
    "preferences|modifier|node|keyframe|layer|track|marker"
)
_NOUN = re.compile(rf"\b(?:{NOUNS})\b", re.I)
_CONTROL = re.compile(r"\b(?:button|icon|tool|tools|panel|toolbar|slider|checkbox|toggle|inspector|properties|menu|command|viewer|outliner|media pool)\b", re.I)
# What is looked for elsewhere, or is no control at all.
_NOT_A_THING = re.compile(
    r"\b(?:my|our|his|her|their)\b|\b(?:weather|forecast|news|restaurant|store|shop|airport|station|hotel|tower|museum|"
    r"country|city|capital|nearest|closest|answer|answers|paragraph|sentence|essay|homework|question|questions|"
    r"email from|message from|photo of|picture of|location of my)\b",
    re.I,
)
_NOT_AN_APP_THING = re.compile(r"^(?:it|this|that|these|those|them|there|here|one|me|you|everything|something|anything|nothing)$", re.I)

_POINT = re.compile(
    _POLITE + r"(?:point (?:out|at|to)(?: to me)?|show me where|show me how to find|circle|highlight|mark|draw (?:a )?(?:circle|box|arrow) (?:around|on|to|at)|"
    r"put (?:a )?(?:circle|box|arrow) (?:around|on|at)|pointing (?:out|to|at)|showing me where|indicate where|direct my attention to|direct me to|identify|show (?=the .*\b(?:button|icon)\b)|(?:find|locate)(?= (?:the|where) ))\s+(?P<rest>(?:(?<=point to )|(?<=point at ))(?:the|a|an|me|where|my)\b.*|(?<!point to )(?<!point at ).+)$",
    re.I,
)
_SHOW = re.compile(_POLITE + r"show(?:ing)? me\s+(?P<rest>(?:the|a|an|where) .+)$", re.I)
_WHERE = re.compile(
    _POLITE + r"(?:where(?:'s| is| are| can i (?:find|get|see)| do i (?:even )?(?:find|get|see|type)| would i find| should i (?:look for|find)| exactly is| the hell is| did|(?= (?:the|i) ))|"
    r"(?:i (?:can't|cannot|can not|couldn't) (?:find|see|locate)|i'm (?:looking for|trying to find)|help me (?:find|locate))(?= the ))\s+(?P<rest>.+)$",
    re.I,
)
_WHICH = re.compile(
    _POLITE + r"(?:which|what) (?P<noun>button|icon|menu|tab|option|setting|tool|key|one|thing)(?:s)? "
    r"(?:do i|should i|would i|can i|to|is (?:the one )?(?:for|to|that)|lets me|opens|is)\s*(?:press|click|hit|use|tap|select|choose|push)?\s*"
    r"(?:on )?(?:in order )?(?:(?:to|for|if i want to) )?(?P<rest>.+)$",
    re.I,
)
_HOW = re.compile(
    _POLITE + r"(?:how (?:do|can|would|should) (?:i|you|we)|how (?:do|can) i go about|how to|what do i (?:do|click|press) to|"
    r"(?:show(?:ing)?|teach|tell) (?:me )?(?:how (?:to|i|you)|the steps (?:to|for)|the way to|where to go (?:in [\w ]{3,20}? )?to)|"
    r"(?:explain|demonstrate) (?:to me )?how (?:to|i can)|teach me to|guide me on how to|(?:walk|guide|take) me through(?: how to| the steps (?:to|for)| the process of)?|what are the steps (?:to|for)|what's the way to|i don't know how to|"
    r"i (?:need|want|would like) (?:to know|to learn|to see|help) (?:how )?to|where do i go (?:to|for)|is there(?: like)?,? a way to|how do you(?: like,)?|"
    r"(?:explain|display|show me) (?:the )?(?:steps|process|method) (?:to|for|of))\s+(?P<rest>.+)$",
    re.I,
)
# "Where do I click to choose the plot size?", "what do I press to send this?": the control for it, when one of that name is there.
_DOES = r"(?:choose|pick|select|change|set|edit|update|add|delete|remove|send|submit|save|upload|attach|download|share|sign|log|register|enter|type|write|put|fill|start|begin|finish|continue|open|close|turn|enable|disable|switch|see|view|search|post|reply|book|order|pay|buy|cancel|print|export|import|record|join|leave|mute|unmute)"
_WHERE_TO = re.compile(
    _POLITE + r"(?:where(?: exactly)?|what|which (?:button|one|field|box|link|menu|icon)) (?:do|should|would|can|must|am) i (?:have to |need to |supposed to |even )?"
    rf"(?:(?:click|press|tap|hit|push)(?: on)?(?:\s+(?:to|in order to|if i want to|for)(?:\s+(?P<verb>{_DOES}))?\b(?: up| in| out| on| off)?)|(?:type|enter|write|put|fill in|choose|pick|select|change|set|edit|update)(?: in)?|go to (?P<verb2>{_DOES})(?: up| in| out| on| off)?)\b\s*(?P<rest>.*)$",
    re.I,
)
_WRITTEN = re.compile(r"\b(?:name|surname|address|e-?mail|phone|number|code|password|username|date|birthday|text|title|comment|message|zip|city|card|answer|link|url|caption|subject|description|note|signature|discount|coupon|promo|initials|age|amount|price)s?\b", re.I)
_WHICH_DOES = re.compile(_POLITE + rf"(?:which|what) (?:button|icon|link|menu|tab|option|key) (?:here |on (?:this|the) page )?(?:will |would |does |do i (?:click|press) (?:that )?)?(?P<verb>{_DOES})(?:e?s)?(?: up| in| out| on| off)?\b\s*(?P<rest>.*)$", re.I)
# "how do I ..." about these is a question of knowledge, whatever app is in front
_KNOWLEDGE = re.compile(
    r"\b(?:cook|bake|make (?:a )?(?:cake|soup|pancakes|dinner|money|friends)|lose weight|tie|feel|sleep|study|learn (?:a )?language|"
    r"flights?|tickets?|learning|get to (?:the )?(?:airport|station)|say .+ in (?:spanish|french|german|japanese|hindi)|pronounce|spell)\b",
    re.I,
)
# words that a how-to about an app has in it, when no app is named and no control
_APP_WORK = re.compile(
    r"\b(?:export|import|render|save|open|add|insert|delete|remove|change|turn (?:on|off)|enable|disable|switch|go to|get to|"
    r"rotate|move|scale|cut|trim|split|crop|zoom|undo|redo|print|share|rename|create|make (?:a )?new|new|align|bold|indent|"
    r"color|colour|grade|animate|extrude|bevel|merge|mirror|fillet|sketch|transition|title|subtitle|caption|margin|margins|"
    r"font|spacing|table|chart|filter|sort|freeze|hide|show|select|group|ungroup|mute|fade|speed|stabili[sz]e|blur|key|"
    r"green screen|mask|track|link|unlink|duplicate|copy|paste|apply|set|adjust|resize|wrap|view|find|replace|compress|zip|connect|pair|lock|keep|"
    r"exporting|importing|rendering|freezing|adding|saving|changing|bringing|creating|producing|put|bring|load|fbx|footage|folder|dark mode|light mode)\b",
    re.I,
)
_FILLER = re.compile(r"^(?:(?:the|a|an|that|this|my own)\s+)+|^(?:where (?:the|a|an)?\s*)|\s+(?:is|are|at|go|gone|went|located|live|lives)$", re.I)


# Another program or device than the one in front, which no app of APPS was named for.
_OTHER = re.compile(r"\b(?:zoom (?:call|meeting)|on zoom|youtube|spotify|discord|instagram|tiktok|iphone|ipad|apple watch|android|chrome|firefox|slack|gmail|outlook|teams|tabs?|browser)\b", re.I)
_FINDERS = re.compile(r"\b(?:files?|folders?|desktop|sidebar|finder|disks?|drive|trash|bin|icons?|column|columns|tags?|zip|compress|archive|airdrop|downloads|documents|path bar|status bar|toolbar|view|extensions?|search (?:field|box|bar))\b", re.I)


_ANY_APP = re.compile(r"\b(?:" + "|".join(re.escape(n) for names in APPS.values() for n in names) + r")\b", re.I)


@dataclass(frozen=True)
class Ask:
    thing: str  # "color page", "render button", or for a how-to what is wanted: "export the timeline"
    app: str = ""  # an app of APPS when one is named, else ""
    how: bool = False
    sure: bool = True
    words: str = ""


def app_of(name: str | None) -> str:
    """The app of APPS that `name` (as the system calls it) is, else ""."""
    low = (name or "").casefold().strip()
    if not low:
        return ""
    for app, spoken in APPS.items():
        if low == app.casefold() or low in spoken:
            return app
    if low == "resolve":
        return "DaVinci Resolve"
    return ""


def _named_app(text: str) -> tuple[str, str]:
    """("the color page", "DaVinci Resolve") of "the color page in davinci": the app said after "in", "on" or "of"."""
    spoken = sorted(((s, app) for app, names in APPS.items() for s in names), key=lambda p: -len(p[0]))
    for said, app in spoken:
        # "of the word serendipity" and "in the notes" are no apps
        before = r"(?:in|on|inside|using)\s+" if said in ("word", "notes", "mail") else r"(?:in|on|inside|inside of|within|for|of|using|with)\s+(?:the\s+)?"
        m = re.search(rf"(?:^|\s){before}{re.escape(said)}(?:\s+app)?\b(?!\s+(?:document|file)s?\s+(?:called|named))", text, re.I)
        if m:
            return (text[: m.start()] + text[m.end() :]).strip(" ,"), app
    for said, app in spoken:  # "in Resolve, where is ..."
        m = re.match(rf"(?:in|on|inside)\s+(?:the\s+)?{re.escape(said)}\b[\s,:]+", text, re.I)
        if m:
            return text[m.end() :], app
    return text, ""


def _clean(thing: str) -> str:
    thing = thing.strip(" ,.?!\"'")
    for _ in range(3):
        thing = _FILLER.sub("", thing).strip(" ,.?!")
    return " ".join(thing.split())


def asks(text: str, front: str | None = None) -> Ask | None:
    """What `text` asks to be shown, with `front` the app in front; None for anything else."""
    said = " ".join((text or "").replace("’", "'").split())
    said = _LEAD.sub("", _PAUSE.sub(r"\1 ", " ".join(_UMS.sub("", _UMS.sub("", said)).split())))
    said = _TAIL.sub("", _REASON.sub("", said))
    if not 8 <= len(said) <= 200:
        return None
    body, named = _named_app(said)
    body = _ON_THIS_MAC.sub("", _TAIL.sub("", _LEAD.sub("", body)))
    app = named or app_of(front)
    low = body.casefold()
    # "how do I find the share button" asks where it is, not how something is done
    body = re.sub(r"^" + _POLITE + r"(?:(?:show me |tell me )?how (?:do i|can i|to) )(?:find|locate|see|get to) (?=the .*\b(?:button|icon|tool|tab|menu|panel|inspector)\b)", "where is ", body, flags=re.I)
    low = body.casefold()
    if not named and app not in TOOLS and (m := _WHERE_TO.match(body) or _WHICH_DOES.match(body)):
        verb = next((v for k, v in m.groupdict().items() if k.startswith("verb") and v), "").casefold()
        thing = re.sub(r"^(?:(?:in|for|on|to|with|up)\s+)?(?:(?:the|my|a|an|our|some)\s+)+|\s+(?:in|on|to) (?:this|the) (?:page|form|site|app|window|screen)$|\s+(?:here|there)$", "", _clean(m["rest"]), flags=re.I)
        if not thing or _NOT_AN_APP_THING.match(thing) or re.fullmatch(r"(?:this|that|the|my) (?:form|page|message|e-?mail|order|file|document|application)|form|page", thing, re.I):
            thing = verb
        if re.search(r"\bput\b", low) and not _WRITTEN.search(thing):
            return None  # "where do I put the couch", "what can I put in a salad"
        if thing and len(thing.split()) <= 6 and not re.match(r"(?:for|if|when|to|because)\b", thing, re.I) and not _KNOWLEDGE.search(low) and not _NOT_A_THING.search(thing):
            return Ask(thing, named, how=False, sure=False, words=said)
        return None
    if m := _HOW.match(body):
        thing = m["rest"].strip(" ,.?!")
        if _KNOWLEDGE.search(low) or not thing:
            return None
        if named:
            return Ask(thing, named, how=True, words=said)
        if app not in TOOLS:
            return None
        # 28 December, review: with Finder in front, the usual place of the desktop, "how do I mute myself on Zoom" and "how do I
        # close all my tabs" were looked up as questions about Finder.
        if _OTHER.search(thing) or app == "Finder" and not (_FINDERS.search(thing) or _ANY_APP.search(thing)):
            return None
        if _NOUN.search(thing) or _APP_WORK.search(thing) and not _NOT_A_THING.search(re.sub(r"\b(?:my|our)\b", "", thing)):
            return Ask(thing, how=True, sure=False, words=said)
        return None
    if m := _WHICH.match(body):
        thing = _clean(m["rest"])
        if not thing or (m["noun"].casefold() in ("one", "thing", "key") and not (named or app in TOOLS)) or re.match(r"(?:is|are|currently|playing|making)\b", thing):
            return None
        if _NOT_A_THING.search(thing) or not (named or app):
            return None
        return Ask(thing, named, how=False, sure=bool(named or m["noun"].casefold() not in ("one", "thing")), words=said)
    for kind, pattern in (("point", _POINT), ("where", _WHERE), ("show", _SHOW)):
        if not (m := pattern.match(body)):
            continue
        rest = m["rest"].strip(" ,.?!")
        low_rest = rest.casefold()
        if re.match(r"(?:the |my )?(?:cursor|mouse|pointer|camera|gun|finger)\b(?! tool\b)", low_rest):
            return None
        if low_rest.startswith(("how ", "how to ")):
            return Ask(rest.split(" to ", 1)[-1], named, how=True, words=said) if named or app in TOOLS else None
        thing = _clean(re.sub(r"^(?:where\s+)?(?:(?:i|you|we) (?:can |should |would )?(?:find|click|press|go|change)\s+(?:to\s+)?)?", "", rest, flags=re.I))
        if not thing or _NOT_AN_APP_THING.match(thing) or len(thing.split()) > 9:
            return None
        if _NOT_A_THING.search(thing):
            return None
        noun = bool(_NOUN.search(thing))
        verb = body[: m.start("rest")].casefold()
        if kind == "point" and re.match(_POLITE + r"(?:find|locate|identify|direct me to) ", verb, re.I):
            # "find the best price" is a search and "find the GitHub tab" goes there (site_tab.py)
            if re.search(r"\b(?:tabs?|page|pages|section)\b", thing, re.I) or not (_CONTROL.search(thing) and (named or app in TOOLS) or named in TOOLS):
                return None
        paints = None
        if kind == "point":
            # "highlight this text in yellow" edits; "circle the right answer" is homework
            paints = re.search(r"\b(?:circle|highlight|mark)\b", verb) and "show me" not in verb
            if paints and re.search(r"\b(?:text|word|words|line|row|column|cell|cells|sentence|paragraph|title|heading|name|date|error|mistake|selection|findings|arguments?|page \w+|in (?:yellow|red|green|blue|pink|orange))\b", thing, re.I) and not noun:
                return None
            if paints and re.search(r"\b(?:findings|arguments?)\b|\bon page\b", thing, re.I):
                return None
            if paints and re.match(r"(?:this|that|these|those|all|every)\b", low_rest):
                return None
            if not (noun or named or app and not paints):  # "mark a note saying ..." is a task
                return None
            return Ask(thing, named, sure=noun or bool(named) or "point" in verb or "where" in verb, words=said)
        if kind == "show":
            if low_rest.startswith("where"):
                return Ask(thing, named, sure=noun or bool(named), words=said) if noun or named or app else None
            # "show me the GitHub tab" goes to that tab (site_tab.py)
            # "show me the next page", "show me a page about coral reefs": that page is wanted, not a mark on it
            if re.search(r"^(?:a|an)\b.*\b(?:page|site)\b", low_rest) or not (noun and (named or app)) or re.search(r"\b(?:tabs?|page|pages)\b", thing, re.I) and (app in BROWSERS or not (named or app in _TABBED)):
                return None
            # "show me the settings page of my bank": a page on the web is opened, not pointed at
            return Ask(thing, named, sure=bool(named) or bool(re.search(r"\b(?:button|icon|tab|menu|tool|panel|toolbar|slider|checkbox|toggle)\b", thing, re.I)), words=said)
        if not (noun or named or app):
            return None
        if app in BROWSERS and not named and not noun:
            return None
        return Ask(thing, named, sure=noun or bool(named), words=said)
    return None
