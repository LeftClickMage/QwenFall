"""LaTeX in an answer is shown as plain symbols (plain_maths.py)."""

import pytest

from qwenfall.commands import parse_line, tidy_answer
from qwenfall.plain_maths import plain_maths


@pytest.mark.parametrize(
    "latex, plain",
    [
        (r"$\int_0^2 \int_0^1 (x + 3y^2) \, dy \, dx$", "∫₀² ∫₀¹ (x + 3y²) dy dx"),
        (r"\int_{0}^{2\pi} \sin\phi \, d\phi", "∫₀^(2π) sinφ dφ"),
        (r"\[ \iiint_B \sqrt{x^2 + y^2} \, dV = \frac{4\pi}{3} \]", " ∭_B √(x² + y²) dV = 4π/3 "),
        (r"$$\frac{x+1}{2} \cdot \left(3\right)$$", "(x+1)/2 · (3)"),
        (r"\\rho^2 \\cdot \\frac{1}{\\sqrt{2}}", "ρ² · 1/√2"),
        (r"\boxed{\pi}", "π"),
        ("It costs $5, not $6.", "It costs $5, not $6."),
        ("x^2 and a_1", "x^2 and a_1"),
    ],
)
def test_latex_becomes_plain(latex, plain):
    assert plain_maths(latex) == plain


def test_code_keeps_its_backslashes():
    code = 'Use $\\pi$:\n```\nprintf("\\\\pi $x$\\n");\n```'
    assert plain_maths(code) == code.replace("$\\pi$", "π")


def test_an_answer_line_is_converted_before_its_escapes_are_read():
    c = parse_line(tidy_answer(r'answer "Take $\nabla f$.\nThen $\theta = \pi$."'))
    assert c.args["text"] == "Take ∇ f.\nThen θ = π."
