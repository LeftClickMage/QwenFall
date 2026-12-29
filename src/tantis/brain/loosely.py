"""What was said, whatever the words around it: "yo can u, uh, toss that resume and upload the right one instead?"

28 December: gemma4:26b wrote 1,800 wordings of three commands. Patterns of whole sentences knew 38% of the joined video
commands, 13% of "replace the resume" and 3% of "the mail is open". People say the same few words in any order. So a sentence
counts when what matters is in it and it has no word that belongs to something else: "update my resume with my new job" has
"job" where the file should be, and "replace the cover letter" its letter."""

from __future__ import annotations

import re

_ASKING = re.compile(
    r"\b(?:(?:do you think )?(?:can|could|would|will|may|might) (?:you|u|we|i)(?: (?:please|be able to|be so kind as to|mind|possibly|like to|get to))*|u can|you can(?= (?:delete|replace|swap))"
    r"|(?:would|is) it (?:be )?possible (?:for you )?to|(?:do )?(?:you|u) mind|i(?:'d| would) (?:like|love|want) (?:you |u |for you )?to|i(?:'d| would) like(?: for)? (?:you|u) to|i (?:want|need) (?:you|u) to|i'?m gonna need (?:you|u) to"
    r"|you (?:should|need to|have to|gotta)|go ahead and|let'?s|if (?:you|u) (?:can|could|don'?t mind|would|want)|if (?:it'?s )?possible|for me|real quick|right quick|right now|thank(?:s| you)(?: (?:so much|a lot))?|you know|i mean|i guess|kind of|sort of|my bad|no worries)\b",
    re.I,
)
_FILL = re.compile(r"\b(?:u+m+|u+h+|e+r+m*|h+m+|a+h+|o+h+|yo+|hey+|hi|hello|ok(?:ay)?|alright|so|well|please|pls|plz|just|like|actually|basically|kindly|quickly|shoot|oops|whoops|dude|man|bro|yeah|yep|yes|sorry|tantis)\b", re.I)


def bare(text: str) -> str:
    """The words that say something, small and without commas: no "um", "please", "can you", "would it be possible to"."""
    said = " ".join(str(text).replace("\u2019", "'").replace("\u00e9", "e").lower().split())
    return " ".join(_FILL.sub(" ", _ASKING.sub(" ", re.sub(r"[^\w'.:%/-]+|\.(?!\d)", " ", said))).split())


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text)
