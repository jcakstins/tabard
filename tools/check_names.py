"""Check that no tracked file names something this repository must never name.

Every tracked text file is lowercased and split into `[a-z0-9]+` tokens; a token whose SHA-256 hex is in `BLOCKED`
fails the check. Only the hashes live here, never the words, and a failure names the file and line, not the token.
Binary files (not UTF-8) are skipped. Run by `poe check` (`project-gates`), or by hand with
`python tools/check_names.py [ROOT]`.

Interface:
    find_hits(root, blocked) -> (path, line number) of every blocked token in the files git tracks under `root`
    main(argv)               -> exit code: 0 clean, 1 blocked tokens found (listed on stderr)
"""

import argparse
import hashlib
import re
import subprocess
import sys
from pathlib import Path

BLOCKED = frozenset(
    {
        "b86c24fb6243540aa4b0c30411c3c3f521dcbaf597a61c4360382beae152acdb",
        "cc9076221841dc6cb33360b55e9f221273a1903e1ff73af04e47cf5642d1dcb4",
        "512dae18ce266b44c0d04d50bf65301a16d6a00fff52ca2785ff57a04c394801",
        "98f322e1eaf61a653b6d6f498e15c38b7fe08f4e1416c4314798adfe9d3edee7",
        "0c003bd3d4c296b8784c0d580800185bc61f99f5ab6c8e927a7ebb62df8f17ea",
        "5ac0becb675911c67a7d49fb86768b4148851041763eb39855b90f8ec21c7392",
        "87d7f9ec6debe0bc11e2bcf8fde62cf71710b505589ab780af57d1b5f7d41588",
        "b0935efd0d491e854641733eba7c358ca72c4046d9d044ab278259d1e1097a7e",
        "2701850e722307075216c73304d479174fa1c69585278a0568cfeb55241847b7",
        "f59240046409a94f90b4fedcd94fab77ac19abd8130bce646b9faa10c507fc5d",
        "86f4d19d32c316ec038200e63d45b6b508b27f9466a56167307e617f494ccd56",
        "738260f17f3050b245345b047fb6fa64079d7bbe4847c0c636886eb27096fd30",
        "e5a5663864e589b87ed6cb9c9dcde438a48412dea9fc1fe96412a28017b35dfe",
        "d24ab8e576643e02dcca6570f303f264baefc9255c63b49dcb11a8f45e85e4e3",
        "8d6e2d7fddc6fdc1a104ea6c381c943450fb2b7d880723e2d66c6f06dab907b9",
        "0cfe87d36cc82e3b0f9417fd8b9e2f947006beba97a42d17f3b6275ec725344e",
        "bd1aee3aa2c2b6132534103223ea44e9adbb5f9b1cc655c26e42dd95de266bf1",
        "c9cfc0b7808e0c7cafdf1e34f577298645b39644e2c75147058cb44d31c27cdf",
        "aedbff041537bbe72c572ddd3d2fe484085436e1bf31aa442f92a2eda628e6a7",
        "c705f93c2de69109cfc9bf7a0f48cf4a35639af4c013598ddd7acd0dd9aa5696",
        "7f9a518384f00474485cea05a55111ce78c003351cba91e6da3b584dfb957966",
        "d97a5a6c814b7ba7bc56e56bc6d693b0602697808d458fb2a96e2167a2d8c2e3",
        "29182708ba4319f9d61aaad89c0a73f59b3be8454426b213019d33bb2511aa1c",
        "bb6892f1fcbf1beced9bdf1f4969b7bb9bcb0d84df6f32b38bf039878b8a29ec",
        "596ab9ea0f04c7911581815b3555034f43dcf3d83965699b6d076e90ecd65544",
        "f0c944688bc06b17aacbb4187400cc1ef2bc46df49f9dfa163e7e4a54d912169",
        "f0e8a5a9fb97624dcfe7e3cdf1d801a394072e6082c6d362bad631d6b406bfda",
        "d8ffedf7f6965eeb3572fb2e36d5c9e45f9a96f77c9ff3a64a81b2f11e64b01a",
        "50b46f4431aa55918ede8e5a208593388794f324b56f9706d9a17388ae5a659d",
    }
)
TOKEN = re.compile(r"[a-z0-9]+")


def find_hits(root: Path, blocked: frozenset[str] | None = None) -> list[tuple[Path, int]]:
    """Return (path relative to `root`, 1-based line) for each line of a tracked file holding a token whose hash is in
    `blocked` (default: `BLOCKED`)."""
    blocked = BLOCKED if blocked is None else blocked
    listing = subprocess.run(
        ["git", "ls-files", "-z"],  # noqa: S607  git is on the PATH of any clone
        cwd=root,
        capture_output=True,
        check=True,
    ).stdout
    hits = []
    for name in sorted(listing.decode("utf-8").split("\0")):
        path = Path(root) / name
        if not name or not path.is_file():  # an empty entry after the last NUL, or a tracked file deleted in the tree
            continue
        try:
            text = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            continue
        for number, line in enumerate(text.lower().splitlines(), start=1):
            if any(hashlib.sha256(token.encode()).hexdigest() in blocked for token in TOKEN.findall(line)):
                hits.append((Path(name), number))
    return hits


def main(argv: list[str] | None = None) -> int:
    """Check the repository root given as `argv[0]` (default: the repository this script lives in)."""
    parser = argparse.ArgumentParser(description="Check that no tracked file holds a blocked name.")
    parser.add_argument("root", nargs="?", type=Path, default=Path(__file__).resolve().parent.parent)
    hits = find_hits(parser.parse_args(argv).root)
    if hits:
        listing = "\n".join(f"  {path}:{line}" for path, line in hits)
        print(f"check-names: a blocked name appears here; remove it:\n{listing}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
