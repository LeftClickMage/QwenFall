"""What the Mac knows by itself: the time and the date, how long until a day, sums, percentages and units (29 December: "what day is
it today" opened the Calendar and scrolled in it for 9 s, "what is 17 times 23" took the model 3.6 s).

Read by rule, no model. The whole request has to match and every word has to be known, so "what time is the game" and "5 dollars in
euros" (a rate that changes) go on as before.
"""

from __future__ import annotations

import ast
import calendar as months_of
import math
import operator
import re
from datetime import date, datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo, available_timezones

_ONES = dict(zip("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(), range(20), strict=True))
_TENS = dict(zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10), strict=True))
_BIG = {"hundred": 100, "thousand": 1000, "million": 10**6, "billion": 10**9, "trillion": 10**12}
_TO_99 = rf"(?:(?:{'|'.join(_TENS)})(?:[\s-]+(?:{'|'.join(list(_ONES)[1:10])}))?|{'|'.join(sorted(_ONES, key=len, reverse=True))})\b"
_TO_999 = rf"(?:(?:{_TO_99}[\s-]+)?hundred\b(?:[\s-]+(?:and[\s-]+)?{_TO_99})?|{_TO_99})"
_LARGE = r"(?:thousand|million|billion|trillion)\b"
# One number each: "forty-two and thirteen" are two, "one hundred and five" is one.
_SPELLED = re.compile(rf"\b(?:(?:{_TO_999}[\s-]+)?{_LARGE}(?:[\s,]+(?:and\s+)?{_TO_999}[\s-]+{_LARGE})*(?:[\s,]+(?:and\s+)?{_TO_999})?|{_TO_999})", re.I)
_YEAR_SAID = re.compile(rf"\b(nineteen|twenty)[\s-]+((?:{'|'.join(_TENS)})(?:[\s-]+(?:{'|'.join(list(_ONES)[1:10])}))?|{'|'.join(list(_ONES)[10:])})\b(?!\s+(?:days?|weeks?))", re.I)


def _value(words: str) -> int:
    total = part = 0
    for w in re.findall(r"[a-z]+", words.lower()):
        if w == "and":
            continue
        if w == "hundred":
            part = (part or 1) * 100
        elif w in _BIG:
            total, part = total + (part or 1) * _BIG[w], 0
        else:
            part += _ONES.get(w, _TENS.get(w, 0))
    return total + part


_ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10, "eleventh": 11, "twelfth": 12, "thirteenth": 13, "fourteenth": 14, "fifteenth": 15, "sixteenth": 16, "seventeenth": 17, "eighteenth": 18, "nineteenth": 19, "twentieth": 20, "thirtieth": 30}
_NTH_WORD = re.compile(rf"\b(?:(twenty|thirty)[\s-]+)?({'|'.join(_ORDINALS)})\b", re.I)


def _days(said: str) -> str:
    """ "November twenty-fifth" as "November 25th", "ten days" as "10 days"."""
    said = _YEAR_SAID.sub(lambda m: f"{_ONES.get(m[1].lower(), 20)}{_value(m[2])}", said)
    return _digits(_NTH_WORD.sub(lambda m: f"{_TENS.get((m[1] or '').lower(), 0) + _ORDINALS[m[2].lower()]}th", said))


def _digits(said: str) -> str:
    """ "Twenty three", "a hundred" and "1,200" as digits."""
    said = re.sub(r"\b(?:a\s+)?(quarter|half)\s+(?=(?:cup|gallon|pound|mile|liter|teaspoon|tablespoon|hour|inch)\b)", lambda m: "0.25 " if m[1].lower() == "quarter" else "0.5 ", said, flags=re.I)
    said = re.sub(r"\ban?\s+(?=(?:hundred|thousand|million|billion|dozen)\b)", "one ", said, flags=re.I)
    said = re.sub(r"(\d+(?:\.\d+)?)\s+(hundred|thousand|million|billion|trillion)\b", lambda m: _plain(float(m[1]) * _BIG[m[2].lower()]).replace(",", ""), said, flags=re.I)
    said = _SPELLED.sub(lambda m: str(_value(m[0])), said)
    return re.sub(r"(?<=\d),(?=\d{3}\b)", "", said)


def _plain(x: float, places: int = 0) -> str:
    """12,000; 0.3333; 8.05. `places`: how many digits behind the point are kept at most (0: as many as are worth it)."""
    if x != x or abs(x) == math.inf:
        return ""
    if abs(x - round(x)) < 1e-9 * max(1.0, abs(x)):
        return f"{round(x):,}"
    if abs(x) >= 1e15 or abs(x) < 1e-6:
        return f"{x:.6g}"
    keep = places or max(2, 4 - max(0, math.floor(math.log10(abs(x)))) if abs(x) >= 1 else 3 - math.floor(math.log10(abs(x))))
    out = f"{x:,.{keep}f}"
    return out.rstrip("0").rstrip(".") if "." in out else out


# "Uh, could you, like, please tell me what twelve times five is, real quick?": what is asked is "what twelve times five is".
_FILLER = re.compile(r"\b(?:u+m+|u+h+|e+r+m*|h+m+|like|well|so|oh|ah|wait|hey|yo|okay|ok|alright|right|actually|basically|anyway|i\s+mean|you\s+know|let'?s\s+see|let\s+me\s+(?:see|think)|let'?s\s+(?:try|do|go\s+with)|how\s+about|what\s+about|dude|bro|man|tantis|just|also|now|quick(?:\s+question)?|and|then|maybe|please|kindly)\b[\s,.:]*", re.I)
_POLITE = re.compile(
    r"(?:(?:can|could|would|will|do)\s+you(?:\s+(?:mind|be\s+able\s+to|happen\s+to|possibly))?|are\s+you\s+able\s+to|(?:is\s+it|would\s+it\s+be)\s+possible\s+(?:for\s+you\s+)?to|i(?:'d|\s+would)?\s+(?:need|want|like|love|have)\s+(?:you\s+)?to|i(?:'m|\s+am)\s+trying\s+to|help\s+me(?:\s+to)?|i\s+need\s+help)[\s,]+", re.I
)
_VERB = re.compile(
    r"(?:(?:(?:tell|telling|give|giving|remind|reminding|let|letting|inform|informing)\s+me(?:\s+(?:know|(?:of|about)(?=\s+(?:the|what|how|today))))?|(?:display(?:ing)?|announce|report|provide|read(?:\s+(?:out|me))?|mention|relay|declare|specify|list|show|get(?:\s+me)?|(?:can|could|may)\s+i\s+(?:get|have|check|see))(?=\s+(?:the\s+|today's\s+)(?:(?:current|exact)\s+)?(?:time|date|day)\b)|count(?:\s+down|\s+up)?(?=\s+(?:the\s+)?(?:days|weeks|months)\b)|show(?:ing)?\s+me(?=\s+(?:how|what|which|when|the\s+(?:current\s+)?(?:time|date|day))\b)|identify|verify|confirm|state|say|name(?=\s+(?:the|what|which))|(?:check|checking|calculate|calculating|compute|computing|work(?:ing)?\s+out|figur(?:e|ing)\s+out|find(?:ing)?(?:\s+out)?|solve|solving|see|know|double[\s-]?check|look(?:ing)?(?:\s+up)?|do|doing|run|evaluate|determine|ask(?:ing)?|wonder(?:ing)?|curious)(?:\s+(?:for|about|if)(?=\s+(?:the|what|how|my)\b))?)(?:\s+(?:for\s+me|quickly|real\s+quick|the\s+math\s+(?:on|for)))?)[\s,:]+", re.I
)
_BEHIND = re.compile(r"(?:[\s,]+(?:for\s+me|please|okay|ok|right\s+now|quickly|quick|real\s+quick(?:ly)?|really\s+quick(?:ly)?|actually|exactly|again|in\s+total|total|altogether|i\s+mean|you\s+know|thanks|thank\s+you|if\s+you\s+can|would\s+you|could\s+you|can\s+you|like|yeah|yo|uh+|um+|then|real\s+fast|man|dude|bro))+[\s?.!,]*$", re.I)


def core(said: str) -> str:
    """The question itself, without what is said around it."""
    said = re.sub(r"(?:[\s,]+|^)(?:u+m+|u+h+|e+r+m*|h+m+)\b[\s,.]*|(?:,\s*|\b)(?:like|you\s+know|i\s+mean)\s*,\s*", " ", said, flags=re.I)
    said = " ".join(re.sub(r"\s+,", ",", said).split()).strip(" ,")
    for _ in range(8):
        before = said
        for rx in (_FILLER, _POLITE, _VERB):
            if (m := rx.match(said)) and len(said) > m.end():
                said = said[m.end() :].lstrip(" ,")
        if said == before:
            break
    return _BEHIND.sub("", re.sub(r"\s+like\s+(?=(?:gallons?|\d|twelve|two|celsius|in|the|a|right|how)\b)|(?<=\bin)\s+like\b", " ", said, flags=re.I)).strip(" ,?!.")


# ---------------------------------------------------------------- sums
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Mod: operator.mod, ast.Pow: operator.pow}


def _worked_out(node) -> float:
    if isinstance(node, ast.Expression):
        return _worked_out(node.body)
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub | ast.UAdd):
        return -_worked_out(node.operand) if isinstance(node.op, ast.USub) else _worked_out(node.operand)
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        a, b = _worked_out(node.left), _worked_out(node.right)
        if isinstance(node.op, ast.Pow) and (abs(b) > 1000 or abs(a) > 1 and abs(b) * math.log10(abs(a)) > 30):
            raise ValueError("too large")
        return _OPS[type(node.op)](a, b)
    raise ValueError("no sum")


_ASKS_SUM = re.compile(
    r"^(?:(?:and|so|ok|okay|hey|um|uh|please|quick(?:ly)?|tantis)[\s,]+)*(?:(?:can|could|will|would)\s+you\s+)?(?:please\s+)?"
    r"(?:what(?:'s|\s+is|\s+are|\s+does|s)?|how\s+much(?:\s+is|\s+are|'s)?|calculate|compute|solve|work\s+out|figure\s+out|add\s+up|evaluate|tell\s+me|give\s+me|do\s+the\s+math\s+(?:on|for))?\s*"
    r"(?:the\s+(?:result|answer|value)\s+(?:of|to|for)\s+)?(?P<sum>.+?)"
    r"(?:\s*=\s*\??|\s+(?:is|are|equal(?:s)?(?:\s+to)?|come\s+(?:out\s+)?to|make|give\s+me|be|for\s+me|please|again|quickly|real\s+quick|right\s+now))*[\s?.!=]*$",
    re.I,
)
_WORDS_OF_SUMS = [
    (r"\bthe\s+(?:sum|total)\s+of\s+(\S+)\s+and\s+(?=\S+$)", r"\1+"), (r"\bthe\s+product\s+of\s+(\S+)\s+and\s+(?=\S+$)", r"\1*"), (r"\bthe\s+difference\s+(?:between|of)\s+(\S+)\s+and\s+(?=\S+$)", r"\1-"),
    (r"\badd\s+(\S+)\s+(?:and|to|with)\s+(?=\S+$)", r"\1+"), (r"\bsubtract\s+(\S+)\s+from\s+(\S+)$", r"\2-\1"), (r"\bmultiply\s+(\S+)\s+(?:by|and|with|times)\s+(?=\S+$)", r"\1*"), (r"\bdivide\s+(\S+)\s+(?:by|into)\s+(?=\S+$)", r"\1/"),
    (r"\b(?:to\s+the\s+)?(?:power\s+of|raised\s+to(?:\s+the)?(?:\s+power(?:\s+of)?)?)\b", "**"), (r"\bto\s+the\s+(?=\d+(?:st|nd|rd|th)?\b)", "**"), (r"(?<=\*\*)\s*(\d+)(?:st|nd|rd|th)?(?:\s+power)?", r"\1"),
    (r"\bdivided\s+by\b|\bover\b|\u00f7", "/"), (r"\b(?:multiplied\s+by|times)\b|\u00d7|(?<=\d)\s*x\s*(?=\d)", "*"), (r"\bplus\b|\badded\s+to\b", "+"), (r"\bminus\b|\bless\b|\btake\s+away\b|\u2212|\u2013", "-"),
    (r"\bmod(?:ulo)?\b", "%m"), (r"\bsquared\b", "**2"), (r"\bcubed\b", "**3"), (r"\bdozen\b", "*12"), (r"(?<=\d)\s*\^\s*(?=[\d(-])", "**"), (r"\bpi\b", str(math.pi)), (r"\bhalf\s+(?:of\s+)?(?=\d)", "0.5*"), (r"\bdouble\b|\btwice\b", "2*"),
]  # fmt: skip
_N = r"(?:\d+(?:\.\d+)?|\.\d+)"
_MONEY = r"(?:\s*(?:dollars?|bucks?))?"
_ROOT = re.compile(rf"(?:the\s+)?(?P<kind>square|cube|cubic)\s+root\s+of\s+(?P<n>{_N})", re.I)
_PERCENT_OF = re.compile(rf"(?P<p>{_N})\s*(?:%|per\s?cent)\s+(?:of|on|from)\s+\$?(?P<n>{_N}){_MONEY}", re.I)
_OFF = re.compile(rf"(?:(?P<p>{_N})\s*(?:%|per\s?cent)\s+off(?:\s+of)?\s+\$?(?P<n>{_N})|\$?(?P<n2>{_N}){_MONEY}\s+(?:with\s+|at\s+)?(?P<p2>{_N})\s*(?:%|per\s?cent)\s+off){_MONEY}", re.I)
_TIP = re.compile(rf"(?:an?\s+|the\s+)?(?P<p>{_N})\s*(?:%|per\s?cent)\s+tip\s+(?:on|for|of)\s+(?:an?\s+)?\$?(?P<n>{_N}){_MONEY}(?:\s+(?:bill|check|meal|dinner|lunch))?", re.I)
_SHARE = re.compile(rf"(?:what\s+)?(?:per\s?cent(?:age)?\s+(?:of\s+(?P<n>{_N})\s+is\s+(?P<p>{_N})|is\s+(?P<p2>{_N})\s+(?:out\s+)?of\s+(?P<n2>{_N}))|(?P<p3>{_N})\s+is\s+what\s+per\s?cent(?:age)?\s+of\s+(?P<n3>{_N}))", re.I)
_SIGNS = {"**": "^", "*": " \u00d7 ", "/": " \u00f7 ", "+": " + ", "-": " \u2212 ", "%": " mod "}


def sums(said: str) -> str | None:
    said = _digits(said)
    if (m := _SHARE.fullmatch(re.sub(r"^\W*(?:(?:so|and|hey|ok|okay|tell\s+me)[\s,]+)*|[\s?.!]+$", "", said, flags=re.I))) is not None:
        part, whole = (float(next(g for g in m.group(*names) if g)) for names in (("p", "p2", "p3"), ("n", "n2", "n3")))
        return f"{_plain(part)} is {_plain(100 * part / whole)}% of {_plain(whole)}." if whole else None
    if (asked := _ASKS_SUM.match(said)) is None:
        return None
    what = asked["sum"].strip(" ,")
    if m := _ROOT.fullmatch(what):
        n = float(m["n"])
        return f"The {'square' if m['kind'].lower() == 'square' else 'cube'} root of {_plain(n)} is {_plain(math.sqrt(n) if m['kind'].lower() == 'square' else math.cbrt(n))}."
    dollars = "$" if re.search(r"\$|\b(?:dollars?|bucks?)\b", what, re.I) else ""
    money = lambda x: f"${x:,.2f}".removesuffix(".00") if dollars else _plain(x, 2 if abs(x) >= 1 else 0)  # noqa: E731
    if m := _TIP.fullmatch(what):
        bill, tip = float(m["n"]), float(m["p"]) * float(m["n"]) / 100
        return f"A {_plain(float(m['p']))}% tip on ${bill:,.2f} is ${tip:,.2f}, so ${bill + tip:,.2f} in all."
    if m := _OFF.fullmatch(what):
        p, n = float(m["p"] or m["p2"]), float(m["n"] or m["n2"])
        return f"{money(n)} with {_plain(p)}% off is {money(n * (1 - p / 100))}."
    if m := _PERCENT_OF.fullmatch(what):
        p, n = float(m["p"]), float(m["n"])
        return f"{_plain(p)}% of {money(n)} is {money(p * n / 100)}."
    if m := re.fullmatch(rf"(?:the\s+)?(?:sum|total)\s+of\s+(?P<all>{_N}(?:(?:\s*,\s*(?:and\s+)?|\s+and\s+){_N})+)|add(?:\s+up)?\s+(?P<add>{_N}(?:(?:\s*,\s*(?:and\s+)?|\s+and\s+){_N})+)(?:\s+together)?", what, re.I):
        what = "+".join(re.findall(_N, m["all"] or m["add"]))
    for words, sign in _WORDS_OF_SUMS:
        what = re.sub(words, sign, what, flags=re.I)
    what = re.sub(rf"({_N})\s*(?:%(?!m)|per\s?cent)", r"(\1/100)", what).replace("%m", "%")
    what = re.sub(r"(?<=[\d)])\s*(?=\()", "*", re.sub(r"\s+", "", what))
    # One number is no sum, and "555-1234" or "3/4" may be a number, a date or a fraction: those want more than one sign or a word for it.
    if not re.fullmatch(r"[\d.+\-*/%()]+", what) or len(re.findall(r"\d+(?:\.\d+)?", what)) < 2 or len(what) > 120:
        return None
    if re.fullmatch(r"\d+(?:[-/]\d+)+", what) and re.search(r"\d[-/]\d", said):
        return None  # "9/11", "what is 3/4", a phone number
    try:
        x = _worked_out(ast.parse(what, mode="eval"))
    except ZeroDivisionError:
        return "That is a division by zero, so it has no answer."
    except (ValueError, SyntaxError, TypeError, OverflowError, MemoryError, RecursionError):
        return None
    if isinstance(x, complex) or not (answer := _plain(x)):
        return None
    shown = re.sub(r"\*\*|[*/+%]|(?<=[\d)])-", lambda s: _SIGNS[s[0]], what)
    shown = re.sub(r"(?<![\d.])\d{4,}(?![\d.])", lambda n: f"{int(n[0]):,}", re.sub(r"\((\d+(?:\.\d+)?) \u00f7 100\)", r"\1%", shown)).replace(str(math.pi), "\u03c0")
    shown = re.sub(r"^0\.5 \u00d7 ", "\u00bd \u00d7 ", shown) if re.search(r"\bhalf\b", said, re.I) else shown
    return f"{shown} = {answer}" if abs(x - float(answer.replace(",", ""))) <= 1e-9 * max(1.0, abs(x)) else f"{shown} \u2248 {answer}"


# ---------------------------------------------------------------- units
_UNITS: dict[str, tuple[str, float, str, str]] = {}  # word: (what it measures, how many of the base unit, one, several)


def _unit(kind: str, size: float, one: str, several: str, *names: str) -> None:
    for name in (one, several, *names):
        _UNITS[name.lower()] = (kind, size, one, several)


for _row in [
    ("length", 1.0, "meter", "meters", "m", "metre", "metres"), ("length", 1000.0, "kilometer", "kilometers", "km", "kms", "kilometre", "kilometres", "k"), ("length", 0.01, "centimeter", "centimeters", "cm", "cms", "centimetre", "centimetres"),
    ("length", 0.001, "millimeter", "millimeters", "mm", "millimetre", "millimetres"), ("length", 1609.344, "mile", "miles", "mi"), ("length", 0.3048, "foot", "feet", "ft"), ("length", 0.0254, "inch", "inches", "in", '"'),
    ("length", 0.9144, "yard", "yards", "yd", "yds"), ("length", 1852.0, "nautical mile", "nautical miles"), ("length", 9.4607304725808e15, "light year", "light years"),
    ("weight", 1.0, "gram", "grams", "g", "gm", "grammes"), ("weight", 1000.0, "kilogram", "kilograms", "kg", "kgs", "kilo", "kilos"), ("weight", 0.001, "milligram", "milligrams", "mg"),
    ("weight", 453.59237, "pound", "pounds", "lb", "lbs"), ("weight", 28.349523125, "ounce", "ounces", "oz"), ("weight", 907184.74, "ton", "tons", "short ton", "short tons"), ("weight", 1e6, "metric ton", "metric tons", "tonne", "tonnes"), ("weight", 6350.29318, "stone", "stone"),
    ("volume", 1.0, "liter", "liters", "l", "litre", "litres"), ("volume", 0.001, "milliliter", "milliliters", "ml", "mls", "millilitre", "millilitres"), ("volume", 3.785411784, "gallon", "gallons", "gal"), ("volume", 0.946352946, "quart", "quarts", "qt"),
    ("volume", 0.473176473, "pint", "pints", "pt"), ("volume", 0.2365882365, "cup", "cups"), ("volume", 0.0295735295625, "fluid ounce", "fluid ounces", "fl oz"), ("volume", 0.01478676478125, "tablespoon", "tablespoons", "tbsp", "tbsps"), ("volume", 0.00492892159375, "teaspoon", "teaspoons", "tsp", "tsps"),
    ("time", 1.0, "second", "seconds", "sec", "secs"), ("time", 60.0, "minute", "minutes", "min", "mins"), ("time", 3600.0, "hour", "hours", "hr", "hrs"), ("time", 86400.0, "day", "days"), ("time", 604800.0, "week", "weeks"), ("time", 31557600.0, "year", "years"),
    ("speed", 1.0, "meter per second", "meters per second", "m/s"), ("speed", 1 / 3.6, "kilometer per hour", "kilometers per hour", "km/h", "kph", "kmh", "kilometres per hour"), ("speed", 0.44704, "mile per hour", "miles per hour", "mph"), ("speed", 1852 / 3600, "knot", "knots"),
    ("area", 1.0, "square meter", "square meters", "square metres"), ("area", 0.09290304, "square foot", "square feet", "sq ft"), ("area", 4046.8564224, "acre", "acres"), ("area", 10000.0, "hectare", "hectares"), ("area", 1e6, "square kilometer", "square kilometers"), ("area", 2589988.110336, "square mile", "square miles"),
    ("data", 1.0, "byte", "bytes"), ("data", 1e3, "kilobyte", "kilobytes", "kb"), ("data", 1e6, "megabyte", "megabytes", "mb", "megs"), ("data", 1e9, "gigabyte", "gigabytes", "gb", "gigs", "gig"), ("data", 1e12, "terabyte", "terabytes", "tb"),
    ("heat", 1.0, "degree Celsius", "degrees Celsius", "celsius", "c", "\u00b0c", "degrees c", "centigrade", "degrees centigrade"), ("heat", 2.0, "degree Fahrenheit", "degrees Fahrenheit", "fahrenheit", "f", "\u00b0f", "degrees f"), ("heat", 3.0, "kelvin", "kelvin", "k", "degrees kelvin"),
]:  # fmt: skip
    _unit(*_row)
_UNITS["k"] = _UNITS["kilometer"]  # "a 5K in miles"
_U = "(?:" + "|".join(sorted((re.escape(n).replace(r"\ ", r"\s+") for n in _UNITS), key=len, reverse=True)) + ")"
_MANY = rf"(?:{_N}|an?|one|half\s+an?|(?:{_N}|one)\s+and\s+a\s+half)"
_LEADS = r"(?:(?:and|so|ok|okay|hey|um|uh|please|tantis)[\s,]+)*(?:(?:can|could|will|would)\s+you\s+)?(?:please\s+)?"
_ENDS = r"(?:\s+(?:for\s+me|please|again|quickly|real\s+quick))*[\s?.!]*"
_CONVERTS = [
    re.compile(rf"^{_LEADS}(?:convert|change|turn|translate|what(?:'s|\s+is|\s+are|s)?|how\s+(?:much|long|far|hot|cold|fast|heavy|tall|big)\s+(?:is|are)|calculate|tell\s+me|give\s+me|show\s+me)?\s*(?:the\s+)?(?P<n>-?{_MANY})[\s-]*(?P<a>{_U})\s*(?:equals?|is|in|into|to|as|=)\s*(?:(?:how\s+many|what\s+in)\s+)?(?P<b>{_U}){_ENDS}$", re.I),
    re.compile(rf"^{_LEADS}how\s+(?:many|much)\s+(?P<b>{_U})\s+(?:(?:are|is)\s+)?(?:(?:there|in|to|make(?:s)?(?:\s+up)?|are|is|equals?|per|does)\s+)+(?P<n>{_MANY})?\s*(?P<a>{_U})(?:\s+(?:have|equal|contain|hold))?{_ENDS}$", re.I),
]  # fmt: skip


def _to(n: float, a: tuple, b: tuple) -> float:
    if a[0] != "heat":
        return n * a[1] / b[1]
    celsius = {1.0: n, 2.0: (n - 32) / 1.8, 3.0: n - 273.15}[a[1]]
    return {1.0: celsius, 2.0: celsius * 1.8 + 32, 3.0: celsius + 273.15}[b[1]]


def _how_many(words: str) -> float:
    words = (words or "one").lower()
    if m := re.match(rf"({_N}|one)\s+and\s+a\s+half", words):
        return (1.0 if m[1] == "one" else float(m[1])) + 0.5
    return 0.5 if words.startswith("half") else 1.0 if words in ("a", "an", "one") else float(words)


def units(said: str) -> str | None:
    feet = re.search(r"\b(\d+)\s*(?:'|\u2032|foot|feet)\s*(\d+)(?=[^\d.])", said)
    tall = f"{feet[1]} feet {feet[2]} inches" if feet else ""
    said = _digits(re.sub(r"(\d+)\s*(?:'|\u2032|foot|feet)\s*(\d+)(?:\s*(?:\"|\u2033|inch(?:es)?))?(?=\s+(?:in|to|into)\b)", lambda m: f"{int(m[1]) * 12 + int(m[2])} inches", said))
    said = re.sub(r"(?<=\d)\s*\u00b0(?=\s*(?:c|f|celsius|fahrenheit)\b)", " degrees ", said, flags=re.I)
    m = next((m for rx in _CONVERTS if (m := rx.match(said))), None)
    if m is None:
        return None
    a, b = (_UNITS[" ".join(m[x].lower().split())] for x in "ab")
    if {a[0], b[0]} == {"length", "heat"}:  # "300 K in Celsius"
        a, b = (_UNITS["kelvin"] if u == _UNITS["k"] else u for u in (a, b))
    if {a[0], b[0]} == {"volume", "weight"}:  # "How many ounces in a cup"
        a, b = (_UNITS["fluid ounce"] if u == _UNITS["ounce"] else u for u in (a, b))
    if a[0] != b[0] or a == b:
        return None
    n = _how_many(m["n"])
    x = _to(n, a, b)
    answer = _plain(x, 1 if a[0] == "heat" else 2 if abs(x) >= 1 else 0)
    exact = abs(x - float(answer.replace(",", ""))) <= 1e-9 * max(1.0, abs(x)) if answer else False
    return f"{tall or _plain(n) + ' ' + (a[2] if n == 1 else a[3])} is {'' if exact else 'about '}{answer} {b[2] if answer == '1' else b[3]}." if answer else None


# ---------------------------------------------------------------- the time and the date
_CITY = {
    "new york city": "America/New_York", "nyc": "America/New_York", "boston": "America/New_York", "miami": "America/New_York", "atlanta": "America/New_York", "philadelphia": "America/New_York", "washington": "America/New_York", "washington dc": "America/New_York", "florida": "America/New_York",
    "dallas": "America/Chicago", "houston": "America/Chicago", "austin": "America/Chicago", "texas": "America/Chicago", "la": "America/Los_Angeles", "san francisco": "America/Los_Angeles", "seattle": "America/Los_Angeles", "san diego": "America/Los_Angeles", "las vegas": "America/Los_Angeles", "california": "America/Los_Angeles", "portland": "America/Los_Angeles",
    "hawaii": "Pacific/Honolulu", "alaska": "America/Anchorage", "arizona": "America/Phoenix", "japan": "Asia/Tokyo", "china": "Asia/Shanghai", "beijing": "Asia/Shanghai", "taiwan": "Asia/Taipei", "korea": "Asia/Seoul", "south korea": "Asia/Seoul", "india": "Asia/Kolkata", "mumbai": "Asia/Kolkata", "delhi": "Asia/Kolkata", "new delhi": "Asia/Kolkata", "bangalore": "Asia/Kolkata",
    "uk": "Europe/London", "the uk": "Europe/London", "england": "Europe/London", "france": "Europe/Paris", "germany": "Europe/Berlin", "munich": "Europe/Berlin", "italy": "Europe/Rome", "milan": "Europe/Rome", "barcelona": "Europe/Madrid", "sweden": "Europe/Stockholm", "norway": "Europe/Oslo", "switzerland": "Europe/Zurich", "geneva": "Europe/Zurich", "greece": "Europe/Athens",
    "thailand": "Asia/Bangkok", "vietnam": "Asia/Ho_Chi_Minh", "philippines": "Asia/Manila", "the philippines": "Asia/Manila", "abu dhabi": "Asia/Dubai", "new zealand": "Pacific/Auckland", "nigeria": "Africa/Lagos", "kenya": "Africa/Nairobi", "south africa": "Africa/Johannesburg", "cape town": "Africa/Johannesburg", "rio de janeiro": "America/Sao_Paulo", "utc": "UTC", "gmt": "Etc/GMT",
    "eastern time": "America/New_York", "central time": "America/Chicago", "mountain time": "America/Denver", "pacific time": "America/Los_Angeles",
}  # fmt: skip


@lru_cache(maxsize=1)
def _zones() -> dict[str, str]:
    """ "tokyo": "Asia/Tokyo", for each city that the time zones are named after. A name that two of them have is left out."""
    out: dict[str, str] = {}
    for zone in sorted(available_timezones()):
        if zone.split("/")[0] in ("America", "Europe", "Asia", "Africa", "Australia", "Pacific", "Atlantic", "Indian"):
            name = zone.rsplit("/", 1)[-1].replace("_", " ").lower()
            out[name] = "" if name in out else zone
    return {**{k: v for k, v in out.items() if v}, **_CITY}


_MONTHS = {name.lower(): i for i, name in enumerate(months_of.month_name) if name} | {name.lower(): i for i, name in enumerate(months_of.month_abbr) if name} | {"sept": 9}
_WEEKDAYS = {name.lower(): i for i, name in enumerate(months_of.day_name)}
_MONTH = "(?:" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r")\.?"
_SOFT = r"(?:(?:and|so|ok|okay|hey|um|uh|yo|please|tantis|quick\s+question|like)[\s,]+)*(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?(?:tell|give|remind|show)\s+me\s+|(?:please\s+)?(?:tell|remind|give|show)\s+me\s+|do\s+you\s+(?:happen\s+to\s+)?know\s+|i\s+(?:need|want)\s+to\s+know\s+|(?:i\s+)?(?:wonder(?:ing)?|forgot|forget)\s+)?"
_NOW = r"(?:\s+(?:is\s+it|it\s+is|now|right\s+now|today|currently|at\s+the\s+moment|again|please|exactly|here|for\s+me|on\s+you|rn|on\s+(?:my|this)\s+(?:mac|computer)))*[\s?.!]*"
_TIME = re.compile(rf"^{_SOFT}(?:what\s+time\s+(?:is\s+it|it\s+is|(?:are\s+we|we\s+are|we're)\s+(?:at|on))|what(?:'s|\s+is)\s+(?:the\s+|our\s+)(?:current\s+|exact\s+|local\s+)?time|(?:tell\s+)?(?:the\s+)?(?:current\s+|exact\s+)?time|(?:(?:do\s+)?you\s+)?(?:(?:have|got|know)\s+the\s+time|know\s+what\s+time\s+it\s+is)|what\s+time\s+(?:do\s+)?you\s+(?:got|have)|how\s+late|(?:the\s+)?time\s+check|the\s+time|what(?:'s|\s+is)\s+the\s+(?:hour|clock)(?:\s+say)?){_NOW}$", re.I)
_TIME_THERE = re.compile(rf"^{_SOFT}(?:what(?:'s|\s+is)?\s+(?:the\s+)?(?:current\s+|local\s+|exact\s+)?time|(?:the\s+)?(?:current\s+|local\s+|exact\s+)?time)(?:\s+(?:is(?:\s+it)?|it's|it\s+is|now|right\s+now|currently))*\s+(?:over\s+)?(?:in|for)\s+(?P<where>[^?!,]+?)(?:\s+(?:now|right\s+now|currently|at\s+the\s+moment|please|today))*[\s?.!]*$", re.I)
_TIME_THERE_2 = re.compile(r"^(?i:(?:what(?:'s|\s+is)\s+(?:the\s+)?|the\s+)?(?:current\s+)?(?:clock|hour)\s+(?:in|for)\s+(?P<where>[\w .]+?)|how\s+late\s+is\s+it\s+in\s+(?P<where3>[\w .]+?)|(?:what(?:'s|\s+is)\s+)?(?:the\s+)?(?P<where2>[\w .]+?)\s+time|what\s+time\s+is\s+it\s+(?P<where4>[a-z][\w .]+?))(?i:\s+(?:now|right\s+now|currently))*[\s?.!]*$")
_DATE = re.compile(
    rf"^{_SOFT}(?:(?:what|which)(?:'s|\s+is|\s+was|\s+will)?\s+)?(?:(?:the\s+)?(?:current\s+|exact\s+)?(?P<what>date|day\s+of\s+the\s+week|weekday|day|month|year)(?:\s+of\s+the\s+week)?|(?P<whose>today|tomorrow|yesterday)(?:'s|s)\s+(?:the\s+)?(?:(?P<what2>date|day)))"
    rf"(?:\s+(?:is\s+it|it\s+is|is|was|be|will\s+be|of|it\s+be|(?:are\s+we|we\s+are|we're)(?:\s+(?:on|in|at))?|falls?\s+on))*(?:\s+(?P<when>today|tomorrow|yesterday|the\s+day\s+(?:after\s+tomorrow|before\s+yesterday)))?{_NOW}$",
    re.I,
)
_ON_DAY = rf"(?:(?:the\s+)?(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<mo>{_MONTH})|(?P<mo2>{_MONTH})\s+(?:the\s+)?(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?)(?:[\s,]+(?P<y>(?:19|20|21)\d\d|this\s+year|next\s+year))?"
_FEASTS = {
    "christmas": (12, 25), "christmas day": (12, 25), "christmas eve": (12, 24), "new year": (1, 1), "new years": (1, 1), "new year's": (1, 1), "new year's day": (1, 1), "new years day": (1, 1), "new year's eve": (12, 31), "new years eve": (12, 31),
    "halloween": (10, 31), "valentine's day": (2, 14), "valentines day": (2, 14), "saint patrick's day": (3, 17), "st patrick's day": (3, 17), "independence day": (7, 4), "the fourth of july": (7, 4), "fourth of july": (7, 4), "juneteenth": (6, 19), "veterans day": (11, 11), "earth day": (4, 22), "pi day": (3, 14),
}  # fmt: skip


def _nth(year: int, month: int, weekday: int, n: int) -> date:
    days = [d for d in months_of.Calendar().itermonthdates(year, month) if d.month == month and d.weekday() == weekday]
    return days[n if n < 0 else n - 1]


def _easter(y: int) -> date:
    a, b, c = y % 19, y // 100, y % 100
    d = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    e = (32 + 2 * (b % 4) + 2 * (c // 4) - d - c % 4) % 7
    f = d + e - 7 * ((a + 11 * d + 22 * e) // 451) + 114
    return date(y, f // 31, f % 31 + 1)


_MOVES = {
    "thanksgiving": lambda y: _nth(y, 11, 3, 4), "thanksgiving day": lambda y: _nth(y, 11, 3, 4), "black friday": lambda y: _nth(y, 11, 3, 4) + timedelta(1), "easter": _easter, "easter sunday": _easter, "good friday": lambda y: _easter(y) - timedelta(2),
    "mother's day": lambda y: _nth(y, 5, 6, 2), "mothers day": lambda y: _nth(y, 5, 6, 2), "father's day": lambda y: _nth(y, 6, 6, 3), "fathers day": lambda y: _nth(y, 6, 6, 3), "labor day": lambda y: _nth(y, 9, 0, 1), "memorial day": lambda y: _nth(y, 5, 0, -1),
    "mlk day": lambda y: _nth(y, 1, 0, 3), "martin luther king day": lambda y: _nth(y, 1, 0, 3), "presidents day": lambda y: _nth(y, 2, 0, 3), "presidents' day": lambda y: _nth(y, 2, 0, 3),
}  # fmt: skip
_FEAST = "(?:" + "|".join(sorted((re.escape(n).replace(r"\ ", r"\s+") for n in (*_FEASTS, *_MOVES)), key=len, reverse=True)) + ")"
_IN_DAYS = r"(?:in\s+(?P<in>\d+)\s+(?P<in_u>days?|weeks?)(?:\s+from\s+now)?|(?P<in2>\d+)\s+(?P<in_u2>days?|weeks?)\s+(?:(?:from|after)\s+(?:now|today)|away|out|later|ahead))"
_NAMES_DAY = rf"(?:{_ON_DAY}|{_IN_DAYS}|the\s+(?P<nth>\d{{1,2}})(?:st|nd|rd|th)|(?P<feast>{_FEAST})(?:\s+(?P<fy>(?:19|20|21)\d\d|this\s+year|next\s+year))?|(?:(?:this|next|on|the\s+next)\s+)?(?P<wd>{'|'.join(_WEEKDAYS)})|(?P<rel>tomorrow|the\s+weekend|(?:the\s+)?(?:month|year)'?s?\s+end|(?:the\s+)?end\s+of\s+(?:the\s+|this\s+)?(?:month|year)|(?:the\s+)?(?:new|next)\s+(?:month|year)))"
_WHICH_DAY = re.compile(
    rf"^{_SOFT}(?:(?:what|which)\s+(?:day(?:\s+of\s+the\s+week)?|weekday|date)\s+(?:is|was|will|does|did|do)\s+(?:be\s+)?{_NAMES_DAY}(?:\s+(?:be|fall|land|on|this\s+year))*|(?:when(?:'s|\s+is|\s+was|\s+does|\s+will)|(?:the\s+)?(?:day|date|weekday)\s+(?:for|of|on))\s+(?:the\s+next\s+)?(?P<when>{_FEAST})(?:\s+(?P<wy>(?:19|20|21)\d\d|this\s+year|next\s+year))?(?:\s+(?:be|fall|arrive|come|land|on))*)[\s?.!]*$",
    re.I,
)
_WHICH_DAY_2 = re.compile(rf"^(?:(?:what|which)\s+(?:day(?:\s+of\s+the\s+week)?|weekday|date)(?:\s+(?:is|will|it|be|falls?|lands?|on|it's|gonna|going\s+to))*|what(?:'s|\s+is|\s+will)\s+(?:be\s+)?the\s+(?:day(?:\s+of\s+the\s+week)?|date|weekday)(?:\s+(?:be|for|of|on|in(?!\s+\d)))*|when(?:'s|\s+(?:is|does|will))|(?:the\s+)?(?:day|date|weekday)\s+(?:for|of|on))\s+(?:(?:is\s+)?(?:it\s+)?(?:on\s+)?)?{_NAMES_DAY}(?:\s+(?:be|fall|arrive|come|land|on))*[\s?.!]*$", re.I)
_UNTIL_2 = re.compile(
    rf"^(?:(?:the\s+)?(?:number\s+of\s+)?(?:time|(?P<unit>days|weeks|months))(?:\s+(?:left|remaining|to\s+go|are\s+left|is\s+left|remains|there\s+are))*\s+(?:until|till?|before|to)|(?:the\s+|a\s+)?countdown\s+(?:to|until|for)|how\s+(?:far|soon|close|long)(?:\s+(?:away|out|off|is|are|we|it|from|until|till?|to))+|(?P<unit2>days|weeks)\s+(?:left\s+)?(?:in|of)(?=\s+(?:this|the)\s+(?:month|year)))\s+(?:the\s+)?(?:next\s+)?(?:{_NAMES_DAY}|(?P<rest>this\s+(?:month|year)))[\s?.!]*$"
    rf"|^{_NAMES_DAY.replace('?P<', '?P<z_')}\s+is\s+how\s+(?:many\s+(?:days|weeks)|far|long)(?:\s+(?:away|out|off|from\s+(?:now|today)))*[\s?.!]*$",
    re.I,
)
_UNTIL = re.compile(
    rf"^{_SOFT}how\s+(?:many\s+(?:more\s+)?(?P<unit>days|weeks|months)|long|far\s+away)(?:\s+(?:are|is|do|have|we|it|there|left|to\s+go|remain(?:ing)?|got|away|out))*\s+(?:until|till?|til|'til|before|to|from\s+now\s+(?:until|to))\s+(?:it(?:'s|\s+is)\s+)?{_NAMES_DAY}[\s?.!]*$",
    re.I,
)


_IS_IT = re.compile(rf"^(?:is|was)\s+(?:(?P<now>it|today)|{_NAMES_DAY})\s+(?:on\s+)?(?:an?\s+)?(?P<day>{'|'.join(_WEEKDAYS)})(?:\s+(?:today|already|or\s+(?:something|what|not)))*[\s?.!]*$", re.I)
_IS_IT_2 = re.compile(rf"^(?:is|was|will)\s+it\s+(?:be\s+)?(?:on\s+)?(?:an?\s+)?(?P<day>{'|'.join(_WEEKDAYS)})\s+(?:on\s+)?{_NAMES_DAY}[\s?.!]*$", re.I)
_TODAY_IS = re.compile(r"^(?:today|it)(?:'s|\s+is)\s+(?:what|which)\s+(?:day|date|weekday)(?:\s+today)?[\s?.!]*$", re.I)


def _year(said: str | None, today: date) -> int | None:
    said = " ".join((said or "").lower().split())
    return today.year if said == "this year" else today.year + 1 if said == "next year" else int(said) if said else None


def _of_feast(name: str, year: int) -> date:
    name = " ".join(name.lower().split())
    return _MOVES[name](year) if name in _MOVES else date(year, *_FEASTS[name])


def _named_day(m: re.Match, today: date) -> tuple[date, str] | None:
    """(the day that is named, whether its year was said); the next one to come where no year is said."""
    g = m.groupdict()
    if any(k.startswith("z_") and v for k, v in g.items()):
        g = {**{k: None for k in g if not k.startswith("z_")}, **{k[2:]: v for k, v in g.items() if k.startswith("z_")}}
    if many := g.get("in") or g.get("in2"):
        days = int(many) * (7 if (g.get("in_u") or g.get("in_u2")).lower().startswith("week") else 1)
        return (today + timedelta(days), "") if days < 100_000 else None
    if nth := g.get("nth"):
        for ahead in range(12):  # the next month that has one
            year, month = today.year + (today.month - 1 + ahead) // 12, (today.month - 1 + ahead) % 12 + 1
            if 0 < int(nth) <= months_of.monthrange(year, month)[1] and date(year, month, int(nth)) >= today:
                return date(year, month, int(nth)), ""
        return None
    if rest := g.get("rest"):
        return _named_rel("end " + rest, today), ""
    feast = g.get("feast") or g.get("when")
    try:
        if feast:
            year = _year(g.get("fy") or g.get("wy"), today)
            day = _of_feast(feast, year or today.year)
            return (_of_feast(feast, today.year + 1) if year is None and day < today else day), feast
        if month := g.get("mo") or g.get("mo2"):
            number, n, year = _MONTHS[month.lower().rstrip(".")], int(g["d"] or g["d2"]), _year(g.get("y"), today)
            day = date(year or today.year, number, n)
            return (date(today.year + 1, number, n) if year is None and day < today else day), ""
    except ValueError:
        return None  # "February 30"
    if wd := g.get("wd"):
        return today + timedelta((_WEEKDAYS[wd.lower()] - today.weekday()) % 7 or 7), ""
    rel = " ".join((g.get("rel") or "").lower().split())
    if not rel:
        return None
    return _named_rel(rel, today), ""


def _named_rel(rel: str, today: date) -> date:
    if rel == "tomorrow":
        return today + timedelta(1)
    if rel == "the weekend":
        return today + timedelta((5 - today.weekday()) % 7)
    if "month" in rel:
        first = (today.replace(day=1) + timedelta(32)).replace(day=1)
        return first - timedelta(1) if "end" in rel else first
    return date(today.year, 12, 31) if "end" in rel else date(today.year + 1, 1, 1)


def _full(day: date) -> str:
    return f"{day:%A}, {day:%B} {day.day}, {day.year}"


def _clock(t: datetime) -> str:
    return f"{t.hour % 12 or 12}:{t.minute:02d} {'AM' if t.hour < 12 else 'PM'}"


def moment(said: str, now: datetime) -> str | None:
    today, said = now.date(), _days(said)
    if _TODAY_IS.match(said):
        return f"Today is {_full(today)}."
    if m := _IS_IT.match(said) or _IS_IT_2.match(said):
        found = (today, "") if m.groupdict().get("now") else _named_day(m, today)
        if found:
            right = found[0].weekday() == _WEEKDAYS[m["day"].lower()]
            return f"{'Yes' if right else 'No'}, {'today' if found[0] == today else 'that'} is {_full(found[0])}."
    if _TIME.match(said):
        return f"It is {_clock(now)}."
    if (m := _TIME_THERE.match(said) or _TIME_THERE_2.match(said)) and (place := next(g for g in m.groups() if g)) and (zone := _zones().get(" ".join(place.lower().strip(" .").split()))):
        there = (now if now.tzinfo else now.astimezone()).astimezone(ZoneInfo(zone))
        away = (there.date() - today).days
        where = " ".join(w if w.lower() in ("the", "de") else w.upper() if len(w) <= 3 and w.lower() in ("uk", "la", "nyc", "utc", "gmt", "dc") else w[:1].upper() + w[1:] for w in place.split())
        return f"It is {_clock(there)} in {where}{', tomorrow' if away > 0 else ', yesterday' if away < 0 else ''}."
    if m := _DATE.match(said):
        what = " ".join((m["what"] or m["what2"]).lower().split())
        when = " ".join((m["when"] or m["whose"] or "today").lower().split())
        day = today + timedelta({"today": 0, "tomorrow": 1, "yesterday": -1, "the day after tomorrow": 2, "the day before yesterday": -2}[when])
        if what in ("month", "year"):
            return f"It is {day.year}." if what == "year" else f"It is {day:%B} {day.year}."
        return f"{when[0].upper() + when[1:]} {'was' if day < today else 'is'} {_full(day)}."
    if m := _WHICH_DAY.match(said) or _WHICH_DAY_2.match(said):
        if found := _named_day(m, today):
            day, name = found
            name = re.sub(r"(?:^|(?<=\s))(?!the\b|of\b)[a-z]", lambda c: c[0].upper(), name) if name else ""
            return f"{name + ' ' if name else 'That '}{'was' if day < today else 'is'} {'on ' if name else ''}{_full(day)}."
    if (m := _UNTIL.match(said) or _UNTIL_2.match(said)) and (found := _named_day(m, today)):
        day, days = found[0], (found[0] - today).days
        if days < 0:
            return f"{_full(day)} was {-days} days ago."
        if days == 0:
            return "That is today."
        weeks, rest = divmod(days, 7)
        in_weeks = f"{weeks} week{'s' if weeks != 1 else ''}" + (f" and {rest} day{'s' if rest != 1 else ''}" if rest else "")
        return f"{days} day{'s' if days != 1 else ''}{f', or {in_weeks},' if weeks and (m['unit'] or '').lower() != 'days' else ''} until {_full(day)}."
    return None


def answer(text: str, now: datetime | None = None) -> str | None:
    """What the Mac says by itself, or None: then the request goes on as before."""
    said = re.sub(r"\bwhat(?:s|re)\b", "what's", " ".join((text or "").replace("\u2019", "'").split()), flags=re.I)
    if not 2 < len(said) <= 160:
        return None
    said = re.sub(r"\bu\b(?=\s+(?:know|got|have|tell)\b|[\s?.!]*$)", "you", said, flags=re.I)
    said = re.sub(r"\bday's(?=\s+(?:it|today|tomorrow|christmas|the\s+\d)\b)", "day is", said, flags=re.I)
    said = re.sub(r"\bdays'\s+time\b", "days from now", re.sub(r"^((?:do\s+you\s+know\s+)?what(?:'s|\s+is)?)\s+today(?:\s+is)?(?=[\s?.!]*$)", "what day is it today", said, flags=re.I), flags=re.I)
    now = now or datetime.now()
    bare = core(said)
    turned = re.sub(r"^(what|which|when|how\s+(?:many|much)\s+\w+)\s+(.+?)\s+(is|are|was)(\s+in\s+.+)?$", r"\1 \3 \2\4", bare, flags=re.I)  # "what the time is in Paris"
    for words in dict.fromkeys((said, bare, turned)):
        if len(words) > 2 and (told := (moment(words, now) if " " in words else None) or units(words) or sums(words)):
            return told
    return None
