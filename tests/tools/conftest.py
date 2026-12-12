"""What the tests of the tooling share: a throwaway git repository with a local bare `origin` (`git_repo`).

The repository is isolated from the developer's git configuration (no global or system config, so no signing, hooks or
default branch of theirs leaks in), and the tools run with this environment's executables first on PATH, as under
`uv run`.
"""

import hashlib
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

if sys.platform != "win32":
    import fcntl

ROOT = Path(__file__).resolve().parents[2]
# where the proofs' Cargo build folders live between runs (in the git-ignored `target/`; deleting it only makes the
# next run compile the dependencies again)
GATE_BUILDS = ROOT / "target" / "gate-proofs"
# held by the module whose proofs build, so the xdist workers run one Cargo build at a time
BUILD_LOCK = GATE_BUILDS / "one-build-at-a-time.lock"
# what decides how every dependency is compiled: a change to any of them starts a build folder of its own
BUILD_INPUTS = ("Cargo.lock", "Cargo.toml", "rust-toolchain.toml")


class GitRepo:
    """A working repository on `main` whose `origin` is a bare repository next to it."""

    def __init__(self, base: Path, uv_run_path: str) -> None:
        self.path = base / "work"
        self.origin = base / "origin.git"
        empty_config = base / "gitconfig"
        empty_config.write_text("", encoding="utf-8")
        self.env = {
            **os.environ,
            "GIT_CONFIG_GLOBAL": str(empty_config),
            "GIT_CONFIG_NOSYSTEM": "1",
            "PATH": uv_run_path,
            "UV_OFFLINE": "1",  # nothing here may need the network
            "NO_COLOR": "1",
        }
        self.path.mkdir()
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.origin)], check=True, env=self.env)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Test Author")
        self.git("config", "user.email", "author@example.com")
        self.git("remote", "add", "origin", str(self.origin))

    def git(self, *args: str) -> str:
        """Run git in the working repository and return its output (stripped); fail the test if git fails."""
        result = subprocess.run(
            ["git", *args], cwd=self.path, env=self.env, capture_output=True, encoding="utf-8", check=False
        )
        assert result.returncode == 0, f"git {' '.join(args)}: {result.stderr}"
        return result.stdout.strip()

    def write(self, name: str, text: str) -> None:
        (self.path / name).parent.mkdir(parents=True, exist_ok=True)
        (self.path / name).write_text(text, encoding="utf-8")

    def read(self, name: str) -> str:
        return (self.path / name).read_text(encoding="utf-8")

    def commit(self, message: str, files: dict[str, str] | None = None) -> str:
        """Write `files` (default: one new file named after the commit count), commit everything, return the hash."""
        for name, text in (files or {f"file{self.git('rev-list', '--all', '--count')}.txt": message}).items():
            self.write(name, text)
        self.git("add", "--all")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def push(self) -> None:
        self.git("push", "-q", "origin", "main")

    def add_remote(self, name: str) -> None:
        """Add a remote `name`: a new empty bare repository next to the working one."""
        bare = self.path.parent / f"{name}.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True, env=self.env)
        self.git("remote", "add", name, str(bare))

    def run_uv(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["uv", *args], cwd=self.path, env=self.env, capture_output=True, encoding="utf-8", check=False
        )

    def run_tool(self, script: str, *args: str) -> subprocess.CompletedProcess:
        """Run `tools/<script>` from this checkout with the repository as its working directory, its input closed."""
        return subprocess.run(
            [sys.executable, str(ROOT / "tools" / script), *args],
            cwd=self.path,
            env=self.env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )


@pytest.fixture
def git_repo(tmp_path, uv_run_env) -> GitRepo:
    return GitRepo(tmp_path, uv_run_env["PATH"])


@pytest.fixture
def copy_env(uv_run_env) -> dict[str, str]:
    """The environment for running a poe task in a copy of the project: its `uv run` uses this environment as it is
    (`UV_PROJECT_ENVIRONMENT`, `UV_NO_SYNC`) instead of making one for the copy and building the copy's package."""
    return {**uv_run_env, "UV_PROJECT_ENVIRONMENT": str(Path(sys.executable).parents[1]), "UV_NO_SYNC": "1"}


@pytest.fixture(scope="session")
def copy_tree() -> Callable[..., Path]:
    """`copy_tree(source, destination, **options)`: `shutil.copytree` that gives every copied file the time of the copy,
    where `copytree` keeps the original's. Cargo calls a build fresh when its artifacts are newer than the sources, so a
    copy that kept an old time could be taken for the edited sources an earlier proof built in the same folder."""

    def copy(source: Path, destination: Path, **options) -> Path:
        return Path(shutil.copytree(source, destination, copy_function=shutil.copy, **options))

    return copy


@pytest.fixture(scope="module")
def build_folder(request) -> Iterator[Path]:
    """The Cargo build folder of this module's proofs, shared by all its copies of the workspace and kept between runs
    in `target/gate-proofs/`, so the dependencies are compiled once, not on every run. One folder per module and per
    state of `BUILD_INPUTS`: a module runs on one xdist worker (`--dist=loadfile`), so no two cargo runs share it.

    While the module runs it holds `BUILD_LOCK`, so a module of another worker that builds waits for it: two cold
    builds at once passed the memory cap (`[tool.run-capped]`) where one stays under it."""
    digest = hashlib.sha256(b"".join((ROOT / name).read_bytes() for name in BUILD_INPUTS)).hexdigest()[:12]
    GATE_BUILDS.mkdir(parents=True, exist_ok=True)
    with BUILD_LOCK.open("wb") as lock:
        # shortcut: no lock on Windows, where run_capped caps nothing either; lock it there too if it ever caps
        if sys.platform != "win32":
            fcntl.flock(lock, fcntl.LOCK_EX)  # released when the file closes, or when a killed worker's process ends
        yield GATE_BUILDS / f"{Path(request.module.__file__).stem}-{digest}"
