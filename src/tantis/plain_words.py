"""Whether a word is ordinary English, or somebody's own name for a thing.

28 December: "Uvane", said of a watch that the answer before had called Juvane, is a name and may be put right by its sound.
An ordinary word may not: "gold" is no slip for "cold". The words of the names of things are here; the system's own list knows
the rest, where there is one.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

LISTS = ("/usr/share/dict/words", "/usr/share/dict/american-english")
_IN_NAMES = frozenset(
    "active air alpha arc arctic atlas automatic base basic best beta big black blade blue bold book box bright brown camera case chef city classic clear cloud coast comfort compact control cool copper core corner crown cube dark deep"
    " delta desk digital diver dual duo eagle earth east echo eco edge elite energy essential evolution explorer express extra eye falcon fast field fire first flash flex flight flip fold force forest frame free fresh frost full fusion"
    " future galaxy garden gear ghost glass global gold golden grand gray green grey grip ground guide hand harbor hawk heat hero high home hunter ice icon idea infinity iron island kettle kitchen lake large laser legacy legend lens life light lightning lime line lite"
    " long lotus lunar machine magic magnetic main major manual marine mark master matte max mega metal micro mini mobile model modern moon motion mountain music natural nature neo new night north nova ocean one open optical orange original"
    " outdoor over park peak pearl phone pilot pink pixel plus pocket point polar port power precision premium prime pro professional pulse pure quick quiet rain range rapid red ring river road rock rose royal runner safe sea select"
    " sense series shadow shell signal silent silver simple sky slim small smart smooth snow soft solar solid sonic south space spark speed spirit sport sports standard star steel stone storm stream street studio summit sun super"
    " supreme surf surface swift team tech titanium tool top total touch tour tower track traveler tree true turbo twin ultra union universal urban valley value vision vista voice volt voyager watch water wave west white wide wild wind"
    " window wing winter wireless wolf wood world young zero zone".split()
)


@lru_cache(maxsize=1)
def _listed() -> frozenset[str]:
    for path in LISTS:
        try:
            return frozenset(Path(path).read_text(encoding="utf-8", errors="ignore").lower().split())
        except OSError:
            continue
    return frozenset()


def ordinary(word: str) -> bool:
    low = word.lower().replace("\u2019", "'").removesuffix("'s")
    if len(low) < 3:
        return True  # a letter or two is no name to go by
    ends = {low, low.removesuffix("s"), low.removesuffix("es"), low.removesuffix("ed"), low.removesuffix("d"), low.removesuffix("ing"), low.removesuffix("ing") + "e", low.removesuffix("er"), low[:-3] + "y" if low.endswith("ies") else low}
    return any(w in _IN_NAMES or w in _listed() for w in ends)
