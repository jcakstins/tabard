"""The CI split: `ci.yml` (the one required check, `ci-ok`) runs the reference systems only; `platforms.yml` runs every
other system and the builds and reports on its own; a release needs both.

An architecture test of the workflows: it reads them as YAML and states the rules of the split, so a change that
quietly moves a system back into the gate, drops a cell of the grid or lets a release publish without
`platforms` fails here, not on a Tuesday after a tag.
"""

import copy
import itertools
import json
import re
from pathlib import Path
from typing import Any

import pytest
import yaml

pytestmark = pytest.mark.tooling

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
SYSTEMS = ("ubuntu-latest", "macos-latest", "windows-latest")
PYTHONS = ("3.12", "3.13", "3.14")


def load(name: str) -> dict[str, Any]:
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def calls(workflow: dict[str, Any], file: str) -> list[str]:
    """The jobs of `workflow` that call the reusable workflow `file`."""
    return [name for name, job in workflow["jobs"].items() if job.get("uses", "").endswith(f"/{file}")]


def grids(test_yml: dict[str, Any]) -> tuple[set[tuple[str, str]], set[tuple[str, str]]]:
    """The (system, Python) cells of the `reference` and the `rest` grid: the two JSON literals test.yml's matrix
    expression chooses between."""
    expression = test_yml["jobs"]["test"]["strategy"]["matrix"]
    rest, reference = (json.loads(blob)["include"] for blob in re.findall(r"'(\{.*?\})'", expression))
    return (
        {(cell["os"], cell["python"]) for cell in reference},
        {(cell["os"], cell["python"]) for cell in rest},
    )


def test_the_gate_waits_for_the_reference_grid_and_no_build():
    ci = load("ci.yml")
    [test_job] = calls(ci, "test.yml")
    assert ci["jobs"][test_job]["with"] == {"grid": "reference"}
    assert calls(ci, "build.yml") == []
    assert calls(ci, "platforms.yml") == []
    assert set(ci["jobs"]["ci-ok"]["needs"]) >= {test_job}


def test_the_required_gate_runs_the_tests_of_the_tooling_the_local_gate_leaves_out():
    """`poe check` leaves the gate proofs and the tools' own tests to CI, so ci-ok must run them: test.yml (which ci.yml
    calls on the reference grid) runs `poe gate-tests` on a cell of that grid."""
    reference, _ = grids(load("test.yml"))
    [step] = [step for step in load("test.yml")["jobs"]["test"]["steps"] if "poe gate-tests" in step.get("run", "")]
    cell = re.findall(r"matrix\.os == '([^']+)' && matrix\.python == '([^']+)'", step.get("if", ""))
    assert cell, step.get("if")
    assert set(cell) <= reference, step.get("if")


def test_platforms_runs_the_rest_grid_and_the_build_and_reports_one_result():
    platforms = load("platforms.yml")
    [test_job] = calls(platforms, "test.yml")
    [build_job] = calls(platforms, "build.yml")
    assert platforms["jobs"][test_job]["with"] == {"grid": "rest"}
    assert set(platforms["jobs"]["platforms-ok"]["needs"]) == {test_job, build_job}


def test_the_two_grids_together_are_every_system_and_python_once():
    reference, rest = grids(load("test.yml"))
    assert reference.isdisjoint(rest)
    assert reference | rest == set(itertools.product(SYSTEMS, PYTHONS))
    assert {system for system, _ in reference} == {"ubuntu-latest", "macos-latest"}  # Linux x86-64, macOS arm64


def jobs_needed(workflow: dict[str, Any], job: str) -> set[str]:
    """Every job `job` waits for, directly or through another job."""
    direct = workflow["jobs"][job].get("needs", [])
    direct = [direct] if isinstance(direct, str) else direct
    return set(direct).union(*(jobs_needed(workflow, other) for other in direct))


DRY_RUN_JOBS = {"dry-run-prepare", "dry-run-build", "publish-testpypi"}  # the rehearsal: nothing is released


def unguarded_publishers(release: dict[str, Any]) -> list[str]:
    """The jobs that push the release, publish or release files and do not wait, directly or not, for `ci` and for
    `platforms`. The dry run's own jobs are not among them: they release nothing (see the tests below)."""
    publishers = [
        name
        for name in release["jobs"]
        if name not in DRY_RUN_JOBS and (name.startswith("publish-") or name in {"release", "github-release"})
    ]
    assert publishers, "no job publishes, so this test would check nothing"
    return [name for name in publishers if not {"ci", "platforms"} <= jobs_needed(release, name)]


def test_a_release_publishes_only_after_ci_and_platforms():
    release = load("release.yml")
    assert calls(release, "ci.yml") == ["ci"]
    assert calls(release, "platforms.yml") == ["platforms"]
    assert unguarded_publishers(release) == []


def test_a_publish_job_that_does_not_wait_for_platforms_is_found():
    release = copy.deepcopy(load("release.yml"))
    release["jobs"]["release"]["needs"] = ["ci"]
    # every job after it waits for platforms only through it
    assert unguarded_publishers(release) == ["release", "github-release", "publish-pypi"]


def skipped_by_a_dry_run(release: dict[str, Any]) -> set[str]:
    """The jobs that do not run when `dry-run` is true: those with a condition of `!inputs.dry-run`, and every job that
    waits for one of them (GitHub skips a job whose need was skipped)."""
    skipped = {name for name, job in release["jobs"].items() if "!inputs.dry-run" in str(job.get("if", ""))}
    return {name for name in release["jobs"] if name in skipped or skipped & jobs_needed(release, name)}


def test_a_dry_run_skips_every_job_that_releases_and_runs_only_its_own():
    release = load("release.yml")
    trigger = next(value for key, value in release.items() if key in {"on", True})  # YAML 1.1 reads `on` as True
    assert trigger["workflow_dispatch"]["inputs"]["dry-run"]["default"] is False
    skipped = skipped_by_a_dry_run(release)
    assert {"ci", "platforms", "release", "build", "github-release", "publish-pypi"} <= skipped
    assert not skipped & DRY_RUN_JOBS
    assert release["jobs"]["dry-run-prepare"]["if"] == "${{ inputs.dry-run }}"  # the others wait for it
    assert jobs_needed(release, "publish-testpypi") == {"main-only", "dry-run-prepare", "dry-run-build"}


def test_a_job_that_a_dry_run_skips_is_the_only_one_with_the_release_key_or_a_pypi_upload():
    release = load("release.yml")
    text = {name: json.dumps(job) for name, job in release["jobs"].items()}
    assert [name for name, job in text.items() if "RELEASE_DEPLOY_KEY" in job] == ["release"]
    uploads_to = {
        name: step["with"].get("repository-url")
        for name, job in release["jobs"].items()
        for step in job.get("steps", [])
        if "with" in step and "repository-url" in step["with"]
    }
    assert uploads_to == {"publish-testpypi": "https://test.pypi.org/legacy/"}
    assert release["jobs"]["publish-testpypi"]["environment"]["name"] == "testpypi"
    assert release["jobs"]["publish-testpypi"]["permissions"] == {"id-token": "write"}
    assert "id-token" not in release["jobs"]["dry-run-prepare"]["permissions"]


def test_a_release_job_that_a_dry_run_does_not_skip_is_found():
    release = copy.deepcopy(load("release.yml"))
    for name in ("ci", "platforms"):
        del release["jobs"][name]["if"]
    assert skipped_by_a_dry_run(release) == set()
