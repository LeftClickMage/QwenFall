#!/usr/bin/env python3
"""The next version number, at every commit. Git runs this before it commits
(.githooks/pre-commit; turn it on once with `git config core.hooksPath .githooks`).

A commit with BIG or more new lines raises the middle number (0.1.4 -> 0.2.0),
a smaller one the right number (0.1.4 -> 0.1.5). A commit that sets the version
itself keeps it. To decide by hand: `VERSION_BUMP=middle git commit ...`, or
`right`, or `none`. Stdlib only, also for the Python that comes with macOS.
"""

import os
import re
import subprocess
import sys
from pathlib import Path

BIG = 300  # new lines
SPOTS = {  # the file, and what stands before the number in it
    "src/tantis/__init__.py": r'^__version__ = "',
    "pyproject.toml": r'^version = "',
    "app/Resources/Tantis-Info.plist": r"<key>CFBundleShortVersionString</key>\s*<string>",
    "app/Sources/TantisCore/Protocol.swift": r'public static let version = "',
}


def git(*args, **kw):
    return subprocess.run(["git", *args], check=True, capture_output=True, **kw).stdout


def number(text, path):
    m = re.search("(?:" + SPOTS[path] + r")(\d+\.\d+\.\d+)", text, re.M)
    if not m:
        raise SystemExit(f"bump_version: no version in {path}")
    return m


def put(text, path, new):
    m = number(text, path)
    return text[: m.start(1)] + new + text[m.end(1) :]


def after(version, new_lines, by=""):
    left, middle, right = map(int, version.split("."))
    if by == "middle" or (not by and new_lines >= BIG):
        return f"{left}.{middle + 1}.0"
    return f"{left}.{middle}.{right + 1}"


def new_lines():
    rows = (line.split("\t") for line in git("diff", "--cached", "--numstat").decode().splitlines())
    return sum(int(r[0]) for r in rows if r[0].isdigit())


def main():
    by = os.environ.get("VERSION_BUMP", "")
    if by not in ("", "middle", "right", "none"):
        raise SystemExit("bump_version: VERSION_BUMP is middle, right or none")
    first = "pyproject.toml"  # its path stays when the package gets another name
    old = number(git("show", f"HEAD:{first}").decode(), first)[1]
    now = number(git("show", f":{first}").decode(), first)[1]
    if by == "none" or now != old:
        print(f"version {now}")
        return
    if "next-index" in os.environ.get("GIT_INDEX_FILE", ""):  # `git commit <files>`: only those may go in
        print(f"version stays {now}: only some files are committed")
        return
    new = after(old, new_lines(), by)
    root = Path(git("rev-parse", "--show-toplevel").decode().strip())
    for path in SPOTS:
        # The staged text and the file each get the number, so that changes to
        # the file that are not staged stay out of the commit.
        staged = put(git("show", f":{path}").decode(), path, new)
        blob = git("hash-object", "-w", "--stdin", input=staged.encode()).decode().strip()
        mode = git("ls-files", "-s", "--", path).decode().split()[0]
        git("update-index", "--cacheinfo", f"{mode},{blob},{path}")
        file = root / path
        file.write_text(put(file.read_text(encoding="utf-8"), path, new), encoding="utf-8")
    print(f"version {old} -> {new}")


if __name__ == "__main__":
    sys.exit(main())
