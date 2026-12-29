"""What other application systems do, and the one that the script was first built on does not (28 December): two buttons
"Yes" and "No" under a question, a box called only "Number" beside the kind of phone, and a box for a name under
"I certify ...". By what a page says and where it stands; no list of sites."""

from __future__ import annotations

import re

from .. import details
from .cards import name_of
from .forms import _STARS, Field, _text
from .sheet import _mid, _same_row, is_on

_PLAIN = re.compile(r"\W*(yes|no)\W*", re.I)
_ASKS = re.compile(r"\?|[*\u2731\uff0a]\s*$|\(required\)", re.I)
_DECLARES = re.compile(r"\bi (?:hereby )?(?:certify|attest|declare|affirm|authori[sz]e|swear|acknowledge)\b|\bby (?:signing|typing (?:your|my) (?:full )?name)\b|\belectronic signature\b", re.I)


def yes_no_buttons(fields: list[Field], controls: list[dict]) -> list[Field]:
    """The pairs of buttons as questions with two choices. Which one is pressed the page may not tell Accessibility at all."""
    here = [el for el in controls if all(isinstance(el.get(k), int) for k in ("x", "y", "w", "h")) and not el.get("layer")]
    buttons = sorted((el for el in here if el.get("role") in ("AXButton", "AXCheckBox") and _PLAIN.fullmatch(name_of({**el, "value": ""}))), key=lambda el: (el["y"], el["x"]))
    out: list[Field] = []
    for yes, no in zip(buttons, buttons[1:], strict=False):
        names = [_PLAIN.fullmatch(name_of({**el, "value": ""}))[1].capitalize() for el in (yes, no)]
        if names != ["Yes", "No"] or yes["role"] != no["role"] or not _same_row(yes, no) or not -4 <= no["x"] - yes["x"] - yes["w"] < 60:
            continue
        over = [t for t in here if t.get("role") == "AXStaticText" and 0 <= yes["y"] - t["y"] - t["h"] < 60 and -30 <= t["x"] - yes["x"] < 60 and _text(t) not in _STARS]
        asked = _text(max(over, key=lambda t: t["y"])) if over else ""
        if len(asked) < 8 or not _ASKS.search(asked):
            continue
        value = next((n for n, el in zip(names, (yes, no), strict=True) if is_on(el)), "")
        starred = any(_text(t) in _STARS and any(_same_row(t, o) and 0 <= t["x"] - o["x"] - o["w"] < 30 for o in over) for t in here)
        out.append(Field(asked, "radio", {**yes, "blind": True, "role": yes["role"]}, value, bool(re.search(r"[*\u2731\uff0a]|\brequired\b", asked, re.I)) or starred, [("Yes", yes), ("No", no)]))
    if not out:
        return fields
    taken = {id(el) for f in out for _, el in f.options}
    return sorted([*(f for f in fields if id(f.el) not in taken), *out], key=lambda f: (f.el["y"], f.el["x"]))


def phone_numbers(fields: list[Field]) -> None:
    """ "Number" beside "Phone Type" is the phone number."""
    phones = [f.el for f in fields if details.kind_of(f.label) in ("phone type", "phone country", "phone extension")]
    for f in fields:
        if f.kind == "text" and not f.others and re.fullmatch(r"(?:phone )?(?:number|no\.?)", details.clean_label(f.label), re.I) and any(-60 < f.el["y"] - el["y"] < 160 for el in phones):
            f.asks = "Phone number"


def signatures(fields: list[Field], controls: list[dict]) -> None:
    """A box for the user's name under "I certify ..." is their signature: marked, so that it is filled in only when they
    said so for this company, as with the boxes to tick (declare.py). A box that says "signature" is one wherever it stands,
    also beside a newsletter's box or an e-mail field, where the name was typed into it."""
    plain = any(f.kind == "check" for f in fields) or any(details.kind_of(f.label) in ("first name", "last name", "email") for f in fields)
    said = [el for el in controls if el.get("role") == "AXStaticText" and isinstance(el.get("y"), int) and _DECLARES.search(str(el.get("full") or _text(el)))]
    for f in fields:
        name = details.clean_label(f.label)
        if f.kind == "text" and not f.value and (re.search(r"\bsignature\b|\be-?sign", name, re.I) or not plain and details.kind_of(name) == "full name" and any(0 < _mid(f.el)[1] - t["y"] < 500 for t in said)):
            f.el = {**f.el, "signature": str(next((t.get("full") or _text(t) for t in said), name))}


_ROBOT = re.compile(r"\b(?:i'?m not a robot|i am (?:not a robot|human)|verify (?:that )?you(?: are|'re) (?:a )?human|captcha)\b", re.I)


def without_captcha(fields: list[Field]) -> list[Field]:
    """A box that says its user is a person is the user's: never ticked, never asked about."""
    return [f for f in fields if f.kind != "check" or not _ROBOT.search(f.label.replace("\u2019", "'"))]


def more(fields: list[Field], controls: list[dict], pressed: dict[str, str]) -> list[Field]:
    """All of the above, over the fields that `_fields_of` found. `pressed`: what was pressed of buttons that keep it to
    themselves."""
    fields = yes_no_buttons(without_captcha(fields), controls)
    phone_numbers(fields)
    signatures(fields, controls)
    for f in fields:
        if f.el.get("blind") and not f.value:
            f.value = pressed.get(f.key, "")
    return fields
