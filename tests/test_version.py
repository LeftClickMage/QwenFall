"""scripts/bump_version.py: every commit raises the version, a big one the middle number."""

import importlib.util
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("bump_version", ROOT / "scripts" / "bump_version.py")
bump = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bump)


def versions(read):
    return {bump.number(read(p), p)[1] for p in bump.SPOTS}


def test_the_same_version_everywhere():
    assert len(versions(lambda p: (ROOT / p).read_text(encoding="utf-8"))) == 1


@pytest.mark.parametrize(
    "version, lines, by, want",
    [
        ("0.0.1", 5, "", "0.0.2"),
        ("0.0.9", 299, "", "0.0.10"),
        ("0.0.7", 300, "", "0.1.0"),
        ("0.3.7", 5, "middle", "0.4.0"),
        ("0.3.7", 900, "right", "0.3.8"),
    ],
)
def test_which_number(version, lines, by, want):
    assert bump.after(version, lines, by) == want


@pytest.fixture
def repo(tmp_path):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "VERSION_BUMP"))}
    env |= dict(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")

    def git(*args, **more):
        cmd = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args]
        return subprocess.run(cmd, cwd=tmp_path, env=env | more, check=True, capture_output=True, text=True).stdout

    for path in [*bump.SPOTS, "scripts/bump_version.py", ".githooks/pre-commit"]:
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / path, tmp_path / path)
    for path in bump.SPOTS:
        f = tmp_path / path
        f.write_text(bump.put(f.read_text(encoding="utf-8"), path, "0.0.1"), encoding="utf-8")
    git("init", "-q")
    git("add", "-A")
    git("commit", "-q", "-m", "first")
    git("config", "core.hooksPath", ".githooks")
    git.folder = tmp_path
    git.version = lambda: versions(lambda p: git("show", f"HEAD:{p}"))
    return git


@pytest.mark.skipif(os.name == "nt", reason="the hook is a shell script")
def test_each_commit_raises_it(repo):
    note = repo.folder / "note.txt"
    for text, want in (("a\n", "0.0.2"), ("a\nb\n", "0.0.3"), ("x\n" * 300, "0.1.0"), ("x\n", "0.1.1")):
        note.write_text(text)
        repo("add", "note.txt")
        repo("commit", "-q", "-m", "x")
        assert repo.version() == {want} and repo("status", "--porcelain") == ""
    note.write_text("y\n")
    repo("commit", "-q", "-a", "-m", "x", VERSION_BUMP="none")
    assert repo.version() == {"0.1.1"}
    for path in bump.SPOTS:
        f = repo.folder / path
        f.write_text(bump.put(f.read_text(encoding="utf-8"), path, "1.0.0"), encoding="utf-8")
    repo("commit", "-q", "-a", "-m", "set by hand")
    assert repo.version() == {"1.0.0"}


@pytest.mark.skipif(os.name == "nt", reason="the hook is a shell script")
def test_what_is_not_staged_stays_out(repo):
    toml = repo.folder / "pyproject.toml"
    toml.write_text(toml.read_text() + "# not ready\n")
    (repo.folder / "note.txt").write_text("a\n")
    repo("add", "note.txt")
    repo("commit", "-q", "-m", "x")
    assert repo.version() == {"0.0.2"} and "not ready" not in repo("show", "HEAD:pyproject.toml")
    assert toml.read_text().endswith("# not ready\n") and re.search(r'^version = "0\.0\.2"', toml.read_text(), re.M)
    (repo.folder / "note.txt").write_text("b\n")
    repo("commit", "-q", "-m", "only this file", "note.txt")
    assert repo.version() == {"0.0.2"} and repo("diff", "--cached") == ""
