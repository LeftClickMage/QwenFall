"""LaTeX in an answer as plain text: the answer card shows words, not formulas.

Models are told to write ∫ and x², and mostly do, but one that thinks first
often writes LaTeX all the same."""

from __future__ import annotations

import re

_SYMBOLS = {
    "iiint": "∭", "iint": "∬", "oint": "∮", "int": "∫", "sum": "∑", "prod": "∏", "infty": "∞", "partial": "∂",
    "nabla": "∇", "cdots": "⋯", "ldots": "…", "dots": "…", "cdot": "·", "times": "×", "div": "÷", "pm": "±",
    "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥", "neq": "≠", "approx": "≈", "equiv": "≡", "implies": "⟹",
    "Rightarrow": "⇒", "rightarrow": "→", "to": "→", "in": "∈", "circ": "°", "langle": "⟨", "rangle": "⟩",
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε", "theta": "θ",
    "lambda": "λ", "mu": "μ", "pi": "π", "rho": "ρ", "sigma": "σ", "tau": "τ", "phi": "φ", "varphi": "φ",
    "omega": "ω", "Delta": "Δ", "Sigma": "Σ", "Omega": "Ω", "Phi": "Φ", "quad": " ", "qquad": " ",
    "left": "", "right": "", "big": "", "Big": "", "bigg": "", "Bigg": "", "displaystyle": "", "limits": "",
    "sin": "sin", "cos": "cos", "tan": "tan", "sec": "sec", "csc": "csc", "cot": "cot", "arctan": "arctan",
    "arcsin": "arcsin", "arccos": "arccos", "ln": "ln", "log": "log", "exp": "exp", "lim": "lim", "max": "max",
    "min": "min", "det": "det",
}  # fmt: skip
# One backslash, or two where the model escaped it in the quoted answer.
_B = r"\\{1,2}"
_SYMBOL = re.compile(_B + "(" + "|".join(sorted(_SYMBOLS, key=len, reverse=True)) + r")(?![A-Za-z])")
_GROUP = r"\{((?:[^{}]|\{[^{}]*\})*)\}"
_FRAC = re.compile(_B + r"[dt]?frac\s*" + _GROUP + r"\s*" + _GROUP)
_SQRT = re.compile(_B + r"sqrt\s*" + _GROUP)
_WRAP = re.compile(_B + r"(?:text|mathrm|mathbf|mathit|operatorname|boxed|vec|hat|bar)\s*" + _GROUP)
_LATEX = re.compile(f"(?:{_SYMBOL.pattern}|{_FRAC.pattern}|{_SQRT.pattern}|{_WRAP.pattern})")
_UP = str.maketrans("0123456789+-n", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ⁿ")
_DOWN = str.maketrans("0123456789+-", "₀₁₂₃₄₅₆₇₈₉₊₋")


def _part(text: str) -> str:
    """One side of a fraction, in brackets when it needs them."""
    text = text.strip()
    return text if re.fullmatch(r"[\w.²³√π]+|\([^()]*\)", text) else f"({text})"


def _raised(table, mark):
    def change(m: re.Match) -> str:
        text = m[1] if m[1] is not None else m[2]
        small = text.translate(table)
        if all(ord(c) not in table for c in small) and all(ord(c) in table for c in text):
            return small
        return f"{mark}({text})" if len(text) > 1 else mark + text

    return change


def _plain(text: str) -> str:
    if not _LATEX.search(text):
        return text
    text = _SYMBOL.sub(lambda m: _SYMBOLS[m[1]], text)
    for _ in range(4):  # from the inside out
        before = text
        text = _WRAP.sub(lambda m: m[1], text)
        text = _SQRT.sub(lambda m: f"√({m[1].strip()})" if len(m[1].strip()) > 1 else "√" + m[1].strip(), text)
        text = _FRAC.sub(lambda m: f"{_part(m[1])}/{_part(m[2])}", text)
        if text == before:
            break
    text = re.sub(_B + r"[,;:! ]", " ", text)
    text = re.sub(_B + r"[()\[\]]", "", text)
    text = re.sub(r"\^\{([^{}]*)\}|\^([0-9n])", _raised(_UP, "^"), text)
    text = re.sub(r"_\{([^{}]*)\}|(?<=[∫∬∭∮∑∏\]])_([0-9])", _raised(_DOWN, "_"), text)
    text = text.replace("$$", "")
    text = re.sub(r"\$([^$\n]+?)\$", r"\1", text)
    return re.sub(r"(?<=\S) {2,}", " ", text)


def plain_maths(text: str) -> str:
    """`text` with its LaTeX as plain symbols. Code blocks stay as they are."""
    parts = text.split("```")
    parts[::2] = [_plain(p) for p in parts[::2]]
    return "```".join(parts)
