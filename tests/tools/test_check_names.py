"""The name guard fails on a blocked token in a tracked file, naming file and line, and passes everywhere else.

The blocked token here is made up for the test; the real blocklist is only checked against this repository."""

import hashlib
import importlib.util
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load_checker():
    spec = importlib.util.spec_from_file_location("check_names", ROOT / "tools" / "check_names.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


checker = _load_checker()
MADE_UP = frozenset({hashlib.sha256(b"zorblax").hexdigest()})


@pytest.fixture
def repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    return tmp_path


def track(repo: Path, name: str, content: str | bytes) -> None:
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    subprocess.run(["git", "add", name], cwd=repo, check=True)


def test_the_repository_holds_no_blocked_name():
    assert checker.find_hits(ROOT) == []


def test_the_blocklist_is_sha256_hex_only():
    assert checker.BLOCKED
    assert all(re.fullmatch(r"[0-9a-f]{64}", digest) for digest in checker.BLOCKED)


@pytest.mark.parametrize("line", ["zorblax", "Made by ZORBLAX.", "colour: #Zorblax;", "a_zorblax-2 b"])
def test_a_blocked_token_is_found_in_any_case_and_between_any_separators(repo, line):
    track(repo, "docs/note.md", f"first line\n{line}\n")
    assert checker.find_hits(repo, MADE_UP) == [(Path("docs/note.md"), 2)]


@pytest.mark.parametrize("line", ["zorblaxes", "xzorblax", "zorbla x", "zorblax2"])
def test_a_token_that_only_contains_the_word_is_not_blocked(repo, line):
    track(repo, "a.txt", line)
    assert checker.find_hits(repo, MADE_UP) == []


def test_untracked_and_binary_files_are_not_read(repo):
    (repo / "notes.md").write_text("zorblax", encoding="utf-8")
    track(repo, "logo.bin", b"\xff\xfezorblax")
    assert checker.find_hits(repo, MADE_UP) == []


def test_every_hit_is_reported_with_file_and_line(repo):
    track(repo, "a.py", "x = 1\n# zorblax\n")
    track(repo, "b/c.md", "zorblax\n\nzorblax zorblax\n")
    assert checker.find_hits(repo, MADE_UP) == [(Path("a.py"), 2), (Path("b/c.md"), 1), (Path("b/c.md"), 3)]


def test_main_names_file_and_line_but_not_the_token(repo, capsys, monkeypatch):
    track(repo, "a.md", "zorblax\n")
    monkeypatch.setattr(checker, "BLOCKED", MADE_UP)
    assert checker.main([str(repo)]) == 1
    err = capsys.readouterr().err
    assert "a.md:1" in err
    assert "zorblax" not in err


def test_main_is_silent_and_succeeds_on_a_clean_tree(repo, capsys):
    track(repo, "a.md", "nothing to see\n")
    assert checker.main([str(repo)]) == 0
    assert capsys.readouterr() == ("", "")
