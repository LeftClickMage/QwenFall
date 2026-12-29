"""A bigger model for problems only (`solver`), such as "ollama:qwen3.5:9b".

A 4B gets around the Mac about as well as a 9B, but gets more maths and code
wrong. So the planner's model does everything, and a request that must be worked
out goes to the solver, which thinks first. A solver in Ollama on this computer
is dropped from memory as soon as it has answered."""

from __future__ import annotations

import asyncio
import re
from dataclasses import replace
from urllib.parse import urlsplit

from ..config import _is_loopback, split_spec
from ..providers import get_provider
from ..providers._http import client
from ..providers.base import Message
from .answers import asks_to_act, wants_answer, wants_lookup

SOLVER_TOKENS = 6000  # thinking counts too: 700 to 1700 in the test problems
THINK_TOKENS = 2500  # now and then it thinks for minutes: past this it answers without
SOLVER_SECONDS = 300.0  # ... which took up to 35 s, and twice that at half of the GPU
CHECK_S = 20.0  # the first check may have to wait for the planner's model to load

# Surely a problem: no need to ask the model.
_PROBLEM = re.compile(
    r"\b(?:solve|integrate|differentiate|factori[sz]e|debug|derive|prove"
    r"|(?:problem|question|exercise) (?:number )?#?\d+|(?:do|answer) (?:number|no\.|#) ?\d+"
    r"|(?:double|triple|line|surface|definite|indefinite) integral|integral of|derivative of|eigenvalues?"
    r"|(?:write|give me|make) (?:me )?(?:an? |the |some )?(?:\w+\+{0,2}#? ){0,3}(?:function|program|algorithm|regex|sql query|code)\b"
    r"|(?:code|function|program|script|loop)\b.*\b(?:prints?|outputs?|returns?)\b"
    r"|critical points?|balance (?:this|the|that) (?:\w+ )?equation)",
    re.I,
)
_MOVES = re.compile(r"^(?:please )?(?:scroll|go|click|open|show me|jump|close|read)\b", re.I)

CHECK_PROMPT = """A user asks their computer assistant something. Is it a problem to work out, or not?
problem: homework or an exam question, maths beyond simple arithmetic, physics, chemistry or statistics to calculate, a logic puzzle, code to write, fix or trace
other: a fact, the news, the weather, a time, a price, simple arithmetic, what is on the screen, a summary, a translation, an explanation, advice, writing a text such as an email, an essay or a poem
Reply with one word: problem or other.

User: "{task}\""""


# "Quickly", "real quick", "fast": the user would rather have it soon than
# have it from the bigger model, so the planner's model answers.
_HURRY = re.compile(
    r"\b(?:quick(?:ly|ie)?(?! ?(?:sort|select|start|ratio|time|find|union|check|look ?up|access|fix)\b)|fast(?:er)?(?! ?(?:fourier|food|inverse|track)\b)|asap|a\.s\.a\.p|right away|in a hurry|in a rush|hurry|rush"
    r"|no time|short on time|don'?t (?:think|overthink) (?:too )?(?:much|long|hard)|just (?:a )?(?:rough|ballpark))\b",
    re.I,
)


# "Right now" is a hurry only with the answer: "the question that's on my
# screen right now" says where it is. 18 December: five of those went to the
# small model, also "use a stronger model ... on my screen right now".
_NOW = re.compile(r"\b(?:need|want|give me|tell me|do|answer)\b[^.?!]{0,40}\bright now\b", re.I)
_ON_SCREEN = re.compile(
    r"\b(?:screen|page|open|up|tab|window|looking at|see|seeing|have|here|working on)\s+right now\b", re.I
)
# "Use a better model", "are you 100% sure?": the user wants the big one.
_STRONGER = re.compile(
    r"\b(?:strong|bett|bigg|smart|larg|hard|deep|power)\w*(?: \w+)? (?:ai |thinking |language )?(?:models?|brain|thinking)\b"
    r"|\b(?:best|strongest|smartest|thinking|solver|27 ?b) model\b|\bthink (?:hard|harder|deep|deeper|deeply|carefully|longer|more)\b"
    r"|\b(?:100|a hundred|one hundred) ?(?:%|percent) (?:sure|certain|positive|correct|right)\b"
    r"|\b(?:double|triple)[- ]check\b|\bmake (?:absolutely |completely |very )?sure (?:it'?s|it is|that|you(?:'re| are)) (?:\w+ ){0,3}(?:right|correct)\b",
    re.I,
)


def wants_stronger(task: str) -> bool:
    """ "You need to use a stronger model", "be 100% positive": the solver, whatever the question."""
    return bool(_STRONGER.search(task))


def in_a_hurry(task: str) -> bool:
    """ "Quickly, what's 15% of 80?": the small model, even with the solver on."""
    if wants_stronger(task):
        return False
    return bool(_HURRY.search(task) or _NOW.search(task) and not _ON_SCREEN.search(task))


async def is_problem(provider, task: str) -> bool:
    """Whether `task` asks for the answer to something that must be worked out.
    Only for requests that are answered in words: the planner's model acts."""
    from .exam import on_screen, only_tells  # exam.py is large, and most requests end before it is needed

    if only_tells(task) and on_screen(task) and not in_a_hurry(task):
        # 23 December: in "tell me the answer to question 4, don't click anything" the word "click" passed for something
        # to do, and the small model answered by itself: 12 times 12 is 12.
        return True
    if _MOVES.match(task.strip()) or asks_to_act(task) and not wants_answer(task):
        return False
    if wants_stronger(task):
        return True
    if not (wants_answer(task) or "?" in task or _PROBLEM.search(task)):
        return False
    if _PROBLEM.search(task):
        return True
    if wants_lookup(task):
        return False  # on the web, not to work out
    said = ""
    try:
        async with asyncio.timeout(CHECK_S):
            prompt = CHECK_PROMPT.format(task=task.replace('"', "'")[:1500])
            async for chunk in provider.stream([Message("user", prompt)], max_tokens=8):
                said += chunk
    except Exception:  # the task itself reports a model that does not answer
        return False
    return re.sub(r"[^a-z]", "", said.lower()).startswith("problem")


def _ollama_api(cfg) -> str | None:
    """Ollama's own API on this computer, or None when it runs elsewhere."""
    url = cfg.base_url("ollama")
    return url.removesuffix("/v1") + "/api" if _is_loopback(urlsplit(url).hostname) else None


def specs(solver: str) -> list[str]:
    """ "ollama:qwen3.8:27b-nvfp4,ollama:qwen3.5:9b": the first one there solves."""
    return [x.strip() for x in solver.split(",") if x.strip()]


FULL_PICTURE = 2560 * 1664


async def make(cfg, eyes=None):
    """The solver, thinking; None when there is none to use, and the planner's model solves.
    `eyes`: the planner's model, which writes the screen out for a solver that
    reads no pictures (gpt-oss, brain/described.py); without it such a solver is passed over."""
    for spec in specs(cfg.solver):
        if (model := await _one(cfg, spec, eyes)) is not None:
            return model
    return None


# Thinking level by model: the deepest it offers, except these. 21 December,
# 31 questions: gpt-oss-20b from the 4B's text was right 30 times at its lowest
# level in 10 s, 29 at high in 21 s (once with no answer at all).
LEVELS = {"gpt-oss": "low"}


async def _one(cfg, spec: str, eyes=None):
    vendor, model = split_spec(spec)
    level, sees = "", True
    if vendor == "ollama":
        cfg = replace(cfg, ollama={**cfg.ollama, "think": True})
        if api := _ollama_api(cfg):
            # One that is not downloaded would fail the whole request.
            try:
                r = await client(cfg.base_url("ollama")).get(f"{api}/tags", timeout=3)
                names = {m.get("name") for m in r.json()["models"]}
            except Exception:
                return None
            if not names & {model, f"{model}:latest"}:
                return None
            level, sees = await _shown(cfg, api, model)
            if not sees and eyes is None:
                return None
    made = get_provider(spec, cfg)
    if vendor == "ollama":
        # It thinks for a minute, so the second a smaller picture saves is
        # nothing; in one, small print of a problem was read wrong ("A:0:11").
        made.look_pixels = FULL_PICTURE
        made.think_limit = THINK_TOKENS
        if level:
            # 17 December: qwen3.8:27b thought as long and was as quick and as
            # right at xhigh as at its default (medium), on 16 problems.
            made.reasoning_effort = level
    if not sees:
        from .described import Described

        return Described(made, eyes)
    return made


async def _shown(cfg, api: str, model: str) -> tuple[str, bool]:
    """(its thinking level, whether it reads pictures), from Ollama. The level
    is the highest it offers ("xhigh"), or LEVELS' when it offers that, or ""
    for on/off only. A model Ollama says nothing about is taken to read pictures."""
    try:
        r = await client(cfg.base_url("ollama")).post(f"{api}/show", json={"model": model}, timeout=3)
        shown = r.json()
        values = (shown.get("thinking") or {}).get("values") or []
        can = shown.get("capabilities")
    except Exception:
        return "", True
    levels = [v for v in values if isinstance(v, str)]
    wanted = next((v for k, v in LEVELS.items() if model.startswith(k)), "")
    level = wanted if wanted in levels else levels[-1] if levels else ""
    return level, not isinstance(can, list) or "vision" in can


async def release(cfg) -> bool:
    """Drop a solver from memory, unless it is the planner's model too. Only
    one that is loaded: asking to drop one that is not would load it first.
    True when one was dropped."""
    if not (api := _ollama_api(cfg)):
        return False
    mine = {split_spec(s)[1] for s in specs(cfg.solver) if split_spec(s)[0] == "ollama" and s != cfg.provider}
    if not mine:
        return False
    http = client(cfg.base_url("ollama"))
    loaded = {m.get("name") for m in (await http.get(f"{api}/ps", timeout=3)).json().get("models", [])}
    for model in mine & loaded:
        await http.post(f"{api}/generate", json={"model": model, "keep_alive": 0}, timeout=10)
    return bool(mine & loaded)
