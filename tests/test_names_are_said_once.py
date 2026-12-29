"""A name of a module that is given twice: the second one wins, also for the lines that meant the first. 29 December: "delete my
comment that says great video" ended in "no such group", as `_SAYS` of steps.py was two things."""

import ast
from pathlib import Path

SOURCE = Path(__file__).parents[1] / "src" / "tantis"


def twice(path: Path) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for node in ast.parse(path.read_text()).body:
        names = [node.name] if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) else [t.id for t in node.targets if isinstance(t, ast.Name)] if isinstance(node, ast.Assign) else []
        for name in names:
            used = {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
            if name in seen and name not in used:  # `X = X | more` builds on it
                out.append(f"{path.relative_to(SOURCE)}:{node.lineno} {name}, first at {seen[name]}")
            seen[name] = node.lineno
    for cls in (n for n in ast.parse(path.read_text()).body if isinstance(n, ast.ClassDef)):
        had: dict[str, int] = {}
        for f in cls.body:
            if isinstance(f, ast.FunctionDef | ast.AsyncFunctionDef) and not f.decorator_list:
                if f.name in had:
                    out.append(f"{path.relative_to(SOURCE)}:{f.lineno} {cls.name}.{f.name}, first at {had[f.name]}")
                had[f.name] = f.lineno
    return out


def test_no_name_is_given_twice():
    assert not [t for p in SOURCE.rglob("*.py") for t in twice(p)]
