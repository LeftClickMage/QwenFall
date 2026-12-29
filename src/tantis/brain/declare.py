"""The last page of an application: long declarations, each with a box "Yes, I certify" under it, and a name to sign with.

25 December, the owner, with pictures of such a page: "please make tantis be able to do it". One of them lets the company
ask courts and credit bureaus about the applicant and releases everybody from liability, so a "yes" to privacy notices is no
"yes" to these. They are asked about once for each company, and where they were ticked, the last button is always the user's.
"""

from __future__ import annotations

import re

from ..commands import quote
from .forms import Field

_SAYS = re.compile(r"\W*(?:(?:yes|ok),? )?i (?:hereby )?(?:certify|authori[sz]e|agree|consent|acknowledge|understand|accept|confirm|attest)(?: (?:and|&) \w+)?\W*", re.I)
_DECLARES = re.compile(r"\b(?:certif\w*|authori[sz]\w*|signature|signing|true and (?:complete|correct|accurate)|legally b(?:ound|inding)|background|investigat\w*|liability|falsif\w*)\b", re.I)
_OFFERS = re.compile(r"\b(?:marketing|newsletters?|text messag\w*|sms|talent (?:community|pool|network)|promotion\w*)\b", re.I)
_YOURS = re.compile(r"\barbitrat\w*|\bclass action|\bwaiv(?:e|er|ing)\b|\bnon-?compet\w*", re.I)
_ABOUT = (("background checks", r"\bbackground (?:check|investigation|screening)s?\b|\binvestigations?\b"), ("your credit", r"\bcredit (?:bureau|report|check)s?\b"), ("a release from liability", r"\bliabilit"),
          ("your signature", r"\bsignature\b"))  # fmt: skip


def question(company: str) -> str:
    return f"Tick the declarations on the last page for {company} and sign with my name"


class Declarations:
    """Part of Application (apply.py)."""

    @staticmethod
    def declares(f: Field) -> bool:
        """A box "Yes, I authorize" under a long declaration, and not under an offer."""
        return f.kind == "check" and _SAYS.fullmatch(f.name) is not None and len(f.hint) > 60 and _DECLARES.search(f.hint) is not None and _OFFERS.search(f.hint) is None

    def may_sign(self) -> str:
        """What they said to it for this company: "Yes", "No", or "" when they were not asked."""
        asks = question(self.left.company).lower() if self.left.company else ""
        return next((v for k in (f"{asks} ({self.left.company.lower()})", asks) if asks and (v := self.known.get(k, ""))), "")

    def signs(self, f: Field) -> bool:
        """Whether this one is to be ticked now."""
        return not f.value and not f.cut and _YOURS.search(f.hint) is None and self.may_sign().lower().startswith("y")

    def left_to_them(self, f: Field) -> None:
        """A declaration that is not ticked: asked about, or theirs."""
        self.unsigned = True
        if (own := _YOURS.search(f.hint)) is not None or f.cut or not self.left.company:
            why = f"it speaks of {quote(own[0])}, so " if own else "I can read only the beginning of it, so " if f.cut else ""
            self.open[f.hint[:150]] = (f"{why}this box is yours: read it and tick it yourself, then say: go on", [], True)
        elif not self.may_sign():
            about = [n for n, rx in _ABOUT if re.search(rx, " ".join([f.hint, *self.declared]), re.I)]
            self.declared.append(f.hint)
            self.open[question(self.left.company)] = ("each has a box under it" + (f", and they are about {', '.join(about)}" if about else "") + ". Read them first. The last button stays yours.", ["Yes", "No"], True)

    def left_to_sign(self, said: str) -> None:
        """A box for their name under a declaration, with no box to tick: the same question (anyform.signatures)."""
        self.unsigned = True
        if _YOURS.search(said) is None and self.left.company and not self.may_sign():
            self.open[question(self.left.company)] = ("the box for your name there is a signature. Read what is over it first. The last button stays yours.", ["Yes", "No"], True)
        else:
            self.open[said[:150]] = ("this signature is yours: read it and sign it yourself, then say: go on", [], True)

    declared: list[str] = []
    unsigned = False  # a declaration of this page is open: the application is not sent like that

    def signed(self, name: str) -> str:
        """What to say at the last button, when declarations were ticked."""
        rows = "\n".join(f"- {quote(t if len(t) < 130 else t[:130].rsplit(' ', 1)[0] + ' ...')}" for t in dict.fromkeys(self.left.signed))
        many = "one declaration" if len(self.left.signed) == 1 else f"{len(self.left.signed)} declarations"
        # 28 December, Taleo: a text and a box for the name, and "I ticked one declaration" was said of it.
        did = "typed your name as the signature under" if set(self.left.signed) <= set(self.left.named) else "ticked"
        return f"Everything is filled in. I {did} {many} for you:\n\n{rows}\n\nRead them and the rest over. {quote(name)} is yours, as it signs them."
