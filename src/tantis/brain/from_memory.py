"""What may be answered "from what I know", when nothing was read on the web:
general knowledge, never what goes out of date or has to be looked up.
27 December: asked for a maker's watches with their names and prices, the 4B
made up both, and added that "as an AI" it could not make the document."""

from __future__ import annotations

import re

# The request asks for something that changes, or that only its own source knows.
_ASKS = re.compile(
    r"\b(?:pric(?:e|es|ed|ing)|costs?|how much (?:is|are|for)|cheap(?:er|est)?|deals?|for sale|where to buy|in stock|sold out|availab(?:le|ility)"
    r"|models|line-?up|products|catalog(?:ue)?|each (?:watch|phone|car|model|product|laptop|item|one)\b.{0,60}\bprices?"
    r"|scores?|standings|who (?:won|wins|is winning)|schedule|tickets?|release date|comes? out|coming out|when (?:is|are|does|do|will)\b.{0,60}\b(?:next|open|close|start|release|happen|air|launch)\w*"
    r"|(?:opening|closing|store|business) hours|hours (?:of|for)|open (?:now|today|tonight|until|on)"
    r"|news|headlines?|latest|newest|recent(?:ly)?|currently|(?:the|its|their) current\b|today|tonight|yesterday|tomorrow|this (?:week|weekend|month|year|season)"
    r"|versions?|updates?|address (?:of|for)|(?:'s|street|email|e-mail|web) address|phone numbers?|weather|forecast|exchange rate"
    r"|near (?:me|here|by)|nearby|restaurants|hotels|places to (?:eat|stay)"
    r"|who(?:'s| is| are) (?:the )?(?:[\w']+ ){0,3}?(?:president|ceo|prime minister|mayor|governor|champions?))\b",
    re.I,
)
# What an answer must not hold unless it was read, or the user said it.
_FACT = re.compile(
    r"(?:[$€£¥]\s?\d[\d,.]*"
    r"|\b\d[\d,.]*\s?(?:dollars|euros|pounds|USD|EUR|GBP)\b"
    r"|\b(?-i:[A-Z]{1,6}-?\d{3,}[A-Z0-9-]*)"  # a model number: X-300, BN0150-28E
    r"|\(?\b\d{3}\)?[-. ]\d{3}[-. ]\d{4}\b"  # a phone number
    r"|\b(?:version |v)\d+\.\d+(?:\.\d+)*"
    r"|\b\d{1,2}(?::\d\d)?\s?[ap]\.?m\b\.?"
    r"|\b\d{1,5} (?-i:(?:[A-Z]\w+ ){1,3}(?:Street|St\.|Avenue|Ave\b|Road|Rd\.|Boulevard|Blvd\b|Drive|Lane))"
    r"|\b(?:in|out of) stock\b)",
    re.I,
)
# About the assistant and what it could do, not about the question.
_ABOUT_ITSELF = re.compile(
    r"\bas an? (?:AI|artificial intelligence|(?:large )?language model|text[- ]based|virtual assistant)\b"
    r"|\bI(?:'m| am) (?:just )?an? (?:AI|language model)\b"
    r"|\bI (?:cannot|can't|can not|am unable to|am not able to|do not have|don't have)\b.{0,60}\b(?:creat|export|sav|open|access|brows|send|generat|display|show|provid|direct|real[- ]time|ability|capabilit|file|image|photo|picture)\w*"
    r"|\byou (?:can|could|may|might) (?:copy (?:and paste )?(?:the|this) (?:text|list|information|content|above)|use an? (?:image|AI)[- ])"
    r"|\b(?:would you like|let me know|feel free|if you(?:'d| would) like|I can (?:also )?(?:help|draft|provide|create|format|write))\b",
    re.I,
)


def _plain(text: str) -> str:
    return re.sub(r"[\s,]+", "", text.lower()).rstrip(".")


def looked_up(task: str) -> bool:
    """What is asked for has to be read somewhere."""
    return bool(_ASKS.search(task))


def unread(answer: str, read: str) -> list[str]:
    """The prices, model numbers and the like of the answer that stand in nothing of `read`."""
    seen = _plain(read)
    return [m.group() for m in _FACT.finditer(answer) if _plain(m.group()) not in seen]


def without_notes(answer: str) -> str:
    """The answer without what it says about itself, and its offers."""
    rows = []
    for row in answer.splitlines():
        kept = [s for s in re.split(r"(?<=[.!?])(?<!approx\.)[*_)\]]*\s+", row) if not _ABOUT_ITSELF.search(s)]
        if not row.strip() or kept:
            rows.append(" ".join(kept))
    return "\n".join(rows).strip()
