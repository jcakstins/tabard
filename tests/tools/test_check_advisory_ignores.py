"""An advisory ignored in deny.toml states the condition it relies on, and `tools/check_advisory_ignores.py` (in
`poe check`) fails when that condition stops holding: the crate left the dependency graph, a build-time crate became
linked code, the guard's test is gone, or tabard's code now calls what the ignore says it never does.

Each kind has a known-good and a known-bad row over a made-up `cargo metadata` and project folder; the project's own
deny.toml is checked against its real graph.
"""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load():
    spec = importlib.util.spec_from_file_location(
        "check_advisory_ignores", ROOT / "tools" / "check_advisory_ignores.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


checker = _load()


def package(name: str, version: str, *kinds: str) -> dict:
    return {
        "id": f"{name} {version}",
        "name": name,
        "version": version,
        "targets": [{"kind": [kind]} for kind in kinds],
    }


PACKAGES = [
    package("quick-xml", "0.38.4", "lib", "test"),
    package("quick-xml", "0.42.0", "lib"),
    package("paste", "1.0.15", "proc-macro", "test"),
    package("bincode", "1.3.3", "lib"),
    package("linked-macro", "1.0.0", "proc-macro", "lib"),
]


def metadata(*gone: str) -> dict:
    """The graph of PACKAGES, without the packages named in `gone` (present as packages, absent from the graph)."""
    return {
        "packages": PACKAGES,
        "resolve": {"nodes": [{"id": p["id"]} for p in PACKAGES if p["name"] not in gone]},
    }


@pytest.fixture
def project(tmp_path) -> Path:
    (tmp_path / "crates/core/src").mkdir(parents=True)
    (tmp_path / "crates/core/tests/it").mkdir(parents=True)
    (tmp_path / "crates/core/src/lib.rs").write_text("pub fn read() {}\n", encoding="utf-8")
    (tmp_path / "crates/core/tests/it/guard.rs").write_text("#[test]\nfn the_guard() {}\n", encoding="utf-8")
    return tmp_path


def reasons(*reasons: str) -> list[dict]:
    return [{"id": f"RUSTSEC-0000-{number:04}", "reason": reason} for number, reason in enumerate(reasons)]


GOOD = [  # one per kind
    pytest.param("unmaintained(bincode): a notice", id="an unmaintained crate in the graph"),
    pytest.param("build-only(paste): a proc-macro", id="a proc-macro, whose own tests do not link"),
    pytest.param("guarded(quick-xml 0.38; the_guard): refused first", id="a guarded version in the graph"),
    pytest.param("unused(bincode; from_yaml_str, serde_yaml): never read", id="a call tabard's code never makes"),
]


@pytest.mark.parametrize("reason", GOOD)
def test_a_condition_that_holds_passes(project, reason):
    assert checker.problems(reasons(reason), metadata(), project) == []


def test_a_condition_that_holds_for_every_kind_at_once_passes(project):
    every = [str(case.values[0]) for case in GOOD]
    assert checker.problems(reasons(*every), metadata(), project) == []


BAD = [
    pytest.param(
        "unmaintained(gone): a notice",
        metadata("bincode"),
        "not in the dependency graph",
        id="a crate that left the graph",
    ),
    pytest.param(
        "unmaintained(bincode): a notice",
        metadata("bincode"),
        "bincode is not in the dependency graph",
        id="its crate named",
    ),
    pytest.param(
        "build-only(bincode): a proc-macro", metadata(), "not build-time only", id="a linked crate called build-time"
    ),
    pytest.param(
        "build-only(linked-macro): a proc-macro", metadata(), "lib target", id="a proc-macro crate that also links"
    ),
    pytest.param(
        "guarded(quick-xml 0.41; the_guard): refused",
        metadata(),
        "not in the dependency graph",
        id="a version that is not locked",
    ),
    pytest.param(
        "guarded(quick-xml 0.38; no_such_test): refused", metadata(), "no_such_test", id="a guard whose test is gone"
    ),
    pytest.param(
        "unused(bincode; read): never", metadata(), "crates/core/src/lib.rs uses read", id="a call tabard's code makes"
    ),
    pytest.param(
        "an unmaintained crate", metadata(), "does not start with a checked condition", id="prose with no condition"
    ),
    pytest.param(
        "typo(bincode): a notice", metadata(), "does not start with a checked condition", id="an unknown kind"
    ),
]


@pytest.mark.parametrize(("reason", "graph", "named"), BAD)
def test_a_condition_that_fails_is_reported_naming_the_ignore(project, reason, graph, named):
    [found] = checker.problems(reasons(reason), graph, project)
    assert found.startswith("RUSTSEC-0000-0000: ")
    assert named in found


def test_an_ignore_given_by_its_id_alone_has_no_condition(project):
    [found] = checker.problems(["RUSTSEC-2024-0001"], metadata(), project)
    assert "does not start with a checked condition" in found


def test_the_projects_ignores_hold_in_its_real_dependency_graph(capsys):
    assert checker.main([str(ROOT)]) == 0
    assert capsys.readouterr().err == ""
