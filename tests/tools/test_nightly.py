"""tools/nightly.py: what the nightly workflow tells people. One issue while it fails, and a sentence for a release."""

import importlib.util
from pathlib import Path

import pytest

pytestmark = pytest.mark.tooling

ROOT = Path(__file__).resolve().parents[2]


def _load():
    spec = importlib.util.spec_from_file_location("nightly", ROOT / "tools" / "nightly.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


nightly = _load()


def needs(**results):
    return {name: {"result": result} for name, result in results.items()}


@pytest.mark.parametrize(
    ("results", "failed"),
    [
        pytest.param({"test": "success", "fuzz": "success"}, [], id="all-green"),
        pytest.param({"test": "success", "build": "skipped"}, [], id="a-skipped-job-did-not-fail"),
        pytest.param({"test": "failure", "fuzz": "success"}, ["test"], id="failure"),
        pytest.param({"test": "cancelled", "fuzz": "failure"}, ["fuzz", "test"], id="cancelled-counts-as-failed"),
    ],
)
def test_a_job_that_did_not_succeed_is_a_failure_and_a_skipped_one_is_not(results, failed):
    assert nightly.failed_jobs(needs(**results)) == failed


def test_the_issue_names_each_failed_job_every_result_and_the_run():
    body = nightly.issue_body(needs(test="failure", fuzz="success", build="skipped"), "https://run/1")
    assert "`test`" in body.splitlines()[0]
    assert "`fuzz`" not in body.splitlines()[0]
    for line in ("- `build`: skipped", "- `fuzz`: success", "- `test`: failure"):
        assert line in body
    assert "https://run/1" in body


def test_a_release_is_told_the_latest_finished_nightly_and_that_it_does_not_gate():
    run = {"conclusion": "failure", "createdAt": "2026-12-25T02:17:00Z", "headSha": "f" * 40, "url": "https://run/9"}
    said = nightly.describe(run, "e" * 40)
    assert "failure" in said
    assert "https://run/9" in said
    assert "f" * 12 in said
    assert "do not gate" in said


def test_a_nightly_on_the_commit_being_released_says_so():
    run = {"conclusion": "success", "createdAt": "2026-12-25T02:17:00Z", "headSha": "e" * 40, "url": "https://run/9"}
    assert "this commit" in nightly.describe(run, "e" * 40)


def test_before_the_first_nightly_the_release_is_told_there_is_none():
    assert "No nightly run" in nightly.describe(None, "e" * 40)
