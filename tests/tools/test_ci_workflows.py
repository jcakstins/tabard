"""The CI tiers: `ci.yml` (the one required check, `ci-ok`) runs the reference systems only, once per tree;
`nightly.yml` runs everything else on a schedule and reports on its own; a release needs `ci`, only reads the nightly.

An architecture test of the workflows: it reads them as YAML and states the rules of the tiers, so a change that
quietly moves a system back into the gate, drops a cell of the grid, forgets to schedule a check that left the gate or
lets a release publish without `ci` fails here, not on a Tuesday after a tag.
"""

import copy
import importlib.util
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


def test_the_gate_waits_for_the_reference_grid_and_no_scheduled_check():
    ci = load("ci.yml")
    [test_job] = calls(ci, "test.yml")
    assert ci["jobs"][test_job]["with"] == {"grid": "reference"}
    for scheduled in ("build.yml", "min-deps.yml", "coverage.yml", "fuzz.yml", "nightly.yml"):
        assert calls(ci, scheduled) == [], scheduled
    assert set(ci["jobs"]["ci-ok"]["needs"]) >= {test_job}


def test_the_gate_builds_and_checks_the_distributions_once_on_linux():
    ci = load("ci.yml")
    [package_job] = calls(ci, "package.yml")
    assert package_job in ci["jobs"]["ci-ok"]["needs"]
    steps = " ".join(step.get("run", "") for step in load("package.yml")["jobs"]["package"]["steps"])
    assert "poe build-check" in steps


def test_every_job_ci_ok_waits_for_is_a_job_of_ci():
    ci = load("ci.yml")
    assert set(ci["jobs"]["ci-ok"]["needs"]) == set(ci["jobs"]) - {"ci-ok"}


def test_the_gate_proofs_run_in_the_gate_only_for_a_change_to_a_gate_and_every_night():
    ci, nightly = load("ci.yml"), load("nightly.yml")
    [proofs_job] = calls(ci, "proofs.yml")
    assert ci["jobs"][proofs_job]["if"] == "needs.plan.outputs.proofs == 'true'"
    assert calls(nightly, "proofs.yml") != []
    [step] = [step for step in load("proofs.yml")["jobs"]["proofs"]["steps"] if "poe gate-tests" in step.get("run", "")]
    assert "if" not in step
    test_steps = load("test.yml")["jobs"]["test"]["steps"]
    assert not [step for step in test_steps if "gate-tests" in step.get("run", "")], "the test grid runs no proof"


def test_nightly_runs_every_check_that_left_the_gate_and_reports_one_result():
    nightly = load("nightly.yml")
    [test_job] = calls(nightly, "test.yml")
    assert nightly["jobs"][test_job]["with"] == {"grid": "rest"}
    for file in ("build.yml", "proofs.yml", "min-deps.yml", "project.yml", "security.yml", "coverage.yml", "fuzz.yml"):
        [job] = calls(nightly, file)
        assert "if" not in nightly["jobs"][job], f"{file} must run every night"
    waited = set(nightly["jobs"]["report"]["needs"])
    assert waited == set(nightly["jobs"]) - {"report"}


def test_nightly_runs_on_a_schedule_and_by_hand_and_only_it_may_write_issues():
    nightly = load("nightly.yml")
    trigger = next(value for key, value in nightly.items() if key in {"on", True})
    assert set(trigger) == {"schedule", "workflow_dispatch"}
    assert nightly["permissions"] == {"contents": "read"}
    writers = [name for name, job in nightly["jobs"].items() if job.get("permissions", {}).get("issues") == "write"]
    assert writers == ["report"]
    assert "always()" in nightly["jobs"]["report"]["if"]


def test_every_check_workflow_is_called_by_a_tier():
    """A reusable workflow nobody calls checks nothing: each is reached from the gate, the nightly or a release."""
    callers = [load(name) for name in ("ci.yml", "nightly.yml", "release.yml")]
    called = {
        job["uses"].rsplit("/", 1)[1] for workflow in callers for job in workflow["jobs"].values() if "uses" in job
    }
    reusable = {
        path.name
        for path in WORKFLOWS.glob("*.yml")
        if "workflow_call" in next(value for key, value in load(path.name).items() if key in {"on", True})
    } - {"ci.yml"}
    assert reusable - called == set()


def test_the_scheduled_checks_have_no_schedule_of_their_own():
    """They run from nightly.yml, so a failure reaches its issue; a schedule of their own would report to no one."""
    for name in ("coverage.yml", "fuzz.yml", "security.yml", "min-deps.yml", "test.yml"):
        trigger = next(value for key, value in load(name).items() if key in {"on", True})
        assert "schedule" not in trigger, name


# the skip logic: one run per tree


def test_a_pass_is_recorded_under_the_name_the_lookup_asks_for():
    """ci-ok uploads `ci-passed-tree-<tree>` once everything passed; tools/ci_tree.py looks for exactly that name."""
    spec = importlib.util.spec_from_file_location("ci_tree", WORKFLOWS.parents[1] / "tools" / "ci_tree.py")
    assert spec is not None
    assert spec.loader is not None
    ci_tree = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ci_tree)
    steps = load("ci.yml")["jobs"]["ci-ok"]["steps"]
    [upload] = [step for step in steps if step.get("uses", "").startswith("actions/upload-artifact@")]
    assert upload["with"]["name"] == ci_tree.passed_name("${{ needs.plan.outputs.tree }}")
    [note] = [step for step in steps if step.get("name") == "Note the tree that passed"]
    assert upload["if"] == note["if"] == "needs.plan.outputs.tested != 'true'"
    assert steps.index(upload) > 0, "the record comes after the step that fails ci-ok when a job failed"
    assert steps[0]["name"] == "No needed job failed"


def test_plan_asks_whether_the_tree_passed_before_anything_else_decides_what_runs():
    plan = load("ci.yml")["jobs"]["plan"]
    commands = [step.get("run", "") for step in plan["steps"]]
    assert "python3 tools/ci_tree.py lookup" in commands
    assert plan["permissions"]["actions"] == "read"
    assert plan["outputs"]["tested"] == "${{ steps.tree.outputs.tested }}"
    assert plan["outputs"]["tree"] == "${{ steps.tree.outputs.tree }}"
    assert all(
        plan["outputs"][name].count("steps.tree.outputs.tested != 'true'") == 1 for name in ("code", "render", "proofs")
    )


def test_every_heavy_job_of_the_gate_waits_for_plan_and_is_switched_off_by_it():
    ci = load("ci.yml")
    cheap = {"plan", "pre-commit", "changelog", "ci-ok"}  # no cost worth a skip, or a check of commits, not of the tree
    for name, job in ci["jobs"].items():
        if name in cheap:
            continue
        assert "plan" in ([job["needs"]] if isinstance(job["needs"], str) else job["needs"]), name
        assert "needs.plan.outputs." in job["if"], name


def test_a_tree_that_passed_skips_every_heavy_job_and_ci_ok_still_passes():
    """Evaluate the `if` of every heavy job with what `plan` outputs for a tree that passed, and for one that did not
    (a push, so no path filter): the first switches every job off, the second none."""
    ci = load("ci.yml")
    heavy = {
        name: job["if"] for name, job in ci["jobs"].items() if name not in {"plan", "pre-commit", "changelog", "ci-ok"}
    }

    def runs(condition: str, outputs: dict[str, str]) -> bool:
        match = re.fullmatch(r"needs\.plan\.outputs\.(\w+) == 'true'", condition)
        assert match, condition
        return outputs[match.group(1)] == "true"

    tested = {"code": "false", "render": "false", "proofs": "false"}
    untested = {"code": "true", "render": "true", "proofs": "true"}
    assert not any(runs(condition, tested) for condition in heavy.values())
    assert all(runs(condition, untested) for condition in heavy.values())
    # a skipped job passes ci-ok, a failed one does not
    check = next(step["run"] for step in ci["jobs"]["ci-ok"]["steps"] if step.get("name") == "No needed job failed")
    assert 'result == "success" or .result == "skipped"' in check


def test_every_path_the_plan_filters_on_exists():
    """A renamed folder would leave a filter that matches nothing, and a check that never runs for a pull request."""
    root = WORKFLOWS.parents[1]
    [step] = [step for step in load("ci.yml")["jobs"]["plan"]["steps"] if step.get("id") == "filter"]
    filters = yaml.safe_load(step["with"]["filters"])
    assert {"render", "proofs"} <= set(filters)
    for name in ("render", "proofs"):
        for pattern in filters[name]:
            assert list(root.glob(pattern)), f"{name}: nothing matches {pattern}"


def test_a_release_runs_the_gate_without_force_so_a_tree_that_passed_is_not_checked_again():
    release, ci = load("release.yml"), load("ci.yml")
    [ci_job] = calls(release, "ci.yml")
    assert "with" not in release["jobs"][ci_job]
    for trigger in ("workflow_call", "workflow_dispatch"):
        spec = next(value for key, value in ci.items() if key in {"on", True})[trigger]["inputs"]["force"]
        assert spec["default"] is False
    assert release["jobs"][ci_job]["permissions"]["actions"] == "read"


def test_the_release_prints_the_nightly_result_and_does_not_wait_for_it():
    release = load("release.yml")
    [step] = [step for step in release["jobs"]["release"]["steps"] if "nightly.py status" in step.get("run", "")]
    assert step["continue-on-error"] is True
    assert "nightly" not in " ".join(jobs_needed(release, "release"))
    assert calls(release, "nightly.yml") == []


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
    """The jobs that push the release, publish or release files and do not wait, directly or not, for `ci`. The dry
    run's own jobs are not among them: they release nothing (see the tests below)."""
    publishers = [
        name
        for name in release["jobs"]
        if name not in DRY_RUN_JOBS and (name.startswith("publish-") or name in {"release", "github-release"})
    ]
    assert publishers, "no job publishes, so this test would check nothing"
    return [name for name in publishers if "ci" not in jobs_needed(release, name)]


def test_a_release_publishes_only_after_ci():
    release = load("release.yml")
    assert calls(release, "ci.yml") == ["ci"]
    assert unguarded_publishers(release) == []


def test_a_publish_job_that_does_not_wait_for_ci_is_found():
    release = copy.deepcopy(load("release.yml"))
    release["jobs"]["release"]["needs"] = []
    # every job after it waits for ci only through it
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
    assert {"ci", "release", "build", "github-release", "publish-pypi"} <= skipped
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
    del release["jobs"]["ci"]["if"]
    assert skipped_by_a_dry_run(release) == set()
