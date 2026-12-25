# Continuous integration and releasing

How a change is checked on GitHub and how a version reaches PyPI. The short rules for contributors are in
[CONTRIBUTING.md](../CONTRIBUTING.md); the commands and gates run locally are in [rules.md](rules.md).

## Continuous integration

Two tiers, so a change waits only for what can stop it, and a check that is slow or depends on the system runs on a schedule instead of on
every change. Everything that ran on every change before the split still runs: in `ci.yml` or in `nightly.yml`.

**The gate: `.github/workflows/ci.yml`.** It runs on every pull request and merge-queue entry, on every push to main, by hand (Actions
tab, *CI*, *Run workflow*) and for every release (`release.yml` calls it). `ci-ok` waits for all of its jobs and is the one required
check. The jobs run in parallel, on the two reference systems only (Linux x86-64 and macOS arm64, Python 3.12):

| Job | What it checks |
|---|---|
| `plan` | what runs, below |
| `lint` (`lint.yml`) | the Python and Rust gates: format, lint, dead code, dependencies, types, workflows |
| `test` (`test.yml`, grid `reference`) | `cargo test` and the suite on Linux and macOS |
| `package` (`package.yml`) | the sdist and the wheel as PyPI would get them: twine, check-wheel-contents (`poe build-check`) |
| `security` (`security.yml`) | pip-audit, cargo-deny advisories, CodeQL, and dependency review on pull requests |
| `pre-commit`, `changelog` | the commit hooks over every file; no commit but a release's changes CHANGELOG.md |
| `project` (`project.yml`) | the bare install, and the Office files and the live HTML (`render`, below) |
| `proofs` (`proofs.yml`) | the gate proofs and the tools' own tests, for a change to a gate, a tool or a workflow |

`plan` switches jobs off, and a skipped job counts as passed in `ci-ok`, so the merge is not blocked. A pull request that changes only
documentation skips every code job. A pull request that touches none of the paths a rendering depends on (`src/tabard/outputs`,
`pages`, `kits`, `layouts`, `fonts`, `js`, `brand.py`, the two check scripts, `crates/`, the lock files, the two workflows that run
them) skips the Office and live-HTML checks, which together are the slowest jobs; `nightly.yml` runs them in full. A pull request that
touches `tools/`, `tests/tools/`, a root `*.toml` or `.github/` runs the proofs, which copy the workspace and break each gate in turn; a
cold build each, so every night runs them too. Every other event, a push to main and a release among them, runs everything `plan`
does not find already passed (next section). The paths are `plan`'s `filters`; `tests/tools/test_ci_workflows.py` fails when one
matches nothing.

**One run per tree.** A change is checked once, on its pull request. When `plan` starts, `tools/ci_tree.py` asks GitHub for the
artifact `ci-passed-tree-<tree>`, named for the git tree of the commit the run checks out. `ci-ok` uploads it as its last step, when
every job passed. If it exists the tree already passed, `plan` switches every job off and says so in the summary, and `ci-ok` passes
at once (`pre-commit` and `changelog` still run: they are cheap, and `changelog` reads commits, not the tree). So a push to main that
brings in a tested pull request, and the `ci` of a release on that commit, check nothing again. *Run workflow* has a `force` box to
check a tree again; the artifact lasts as long as GitHub keeps artifacts (90 days), after which the tree is checked again. This holds
only while the tree on main is the tree the pull request tested, so the ruleset on `main` requires branches to be up to date before
merging (below): a merge that adds nothing the pull request did not test. GitHub's merge queue, which tests the merge result itself, is
only available to repositories owned by an organization. A tree no run recorded is checked in full, as before. The release's own
commit (the version bump and the changelog) is a new tree, so its push runs `ci` once.

**The scheduled tier: `.github/workflows/nightly.yml`.** Every night at 02:17 UTC on main, and by hand. It runs what is too slow, too
system-dependent or too measuring to gate a change, and nothing in it is required by a pull request or a release:

- `test` (grid `rest`): Linux, macOS and Windows on Python 3.12 to 3.14, less the reference cells;
- `build` (`build.yml`): the sdist and one abi3 wheel per platform ([which](template-decisions.md#platforms); built with maturin-action,
  no build cache), checked by `tools/check_dists.py` and kept as one `dist` artifact; then each wheel is installed from that artifact
  alone on its own platform and the sdist is built on Linux, `tools/check_installed.py` names the file each came from, and each runs the
  project's smoke command, so the Rust extension runs;
- `proofs`: the gate proofs and the tools' own tests (`pytest -m 'gate or tooling'`);
- `min-deps`: the suite against the lowest allowed release of each dependency;
- `project`: the Office files in LibreOffice and the live HTML in a browser, whatever the last changes touched;
- `security`: advisories appear without a change here;
- `coverage` and `fuzz`: measured and reported, with no threshold.

A failure opens one GitHub issue labelled `nightly` (`tools/nightly.py report`, with the workflow's own token and `issues: write`); each
later failing night rewrites it, and the first green night comments and closes it. A red night is noted and fixed in its own time, not
chased on the spot. Each of these workflows can also be started by hand.

## Releasing

Versions follow [Semantic Versioning](https://semver.org/). Before 1.0 a minor release may change the public API (0.2.0
may rename a function); a patch release never does. The version is written in `pyproject.toml` and changed only by a
release. A release is made on GitHub: *Actions*, *Release*, *Run workflow* on `main`, choosing the number that goes up:

| Choice | From 0.4.2 |
|---|---|
| `patch` | 0.4.3 |
| `minor` | 0.5.0 |
| `major` | 1.0.0 |

**What the run does** (`.github/workflows/release.yml`). It refuses a branch other than main, then runs `ci` on the commit, which
waits for the `ci-ok` of the tree's pull request rather than checking it again (above); a failure stops it there. The nightly checks
do not gate a release: the `release` job prints the latest finished nightly run in its summary (`tools/nightly.py status`), for
whoever approves the release, and a step that cannot read it fails alone. Look at it before you release: a red night names a system or
a wheel that may not build. Then `tools/release.py` checks, changing nothing,
that main has not moved since the run began, that the new version is greater than every `v*` tag and that no test
writes it; bumps the version with `uv version` (`pyproject.toml` and `uv.lock`); writes the changelog section; commits
`chore(release): v0.5.0`, creates the annotated tag `v0.5.0` and pushes main and the tag together with the deploy
key (`git push --atomic`: both or neither). Then every wheel and the sdist are built from the tag and checked (`build.yml`), the GitHub
Release gets the changelog section as its notes, the files and a build-provenance attestation, and the `publish-pypi`
job waits for the owner's approval: open the run, *Review deployments*, tick `pypi`, *Approve and deploy*. The same
files go to PyPI through Trusted Publishing (no token is stored anywhere), with signed attestations.

**The dry run.** Before a first release, or after a change to the release itself, rehearse the upload: start the same
workflow with *dry-run* ticked and the number that will go up. It runs `tools/release.py <bump> --dry-run` in a
throwaway checkout of `main`: the same refusals, the same new version, the same changes to `pyproject.toml`, `uv.lock`,
the changelog and whatever an `after-bump` hook writes, but no commit, tag or push. Those changes travel as a patch (the
`release-patch` artifact) that `build.yml` applies to every checkout, so every wheel and the sdist are built, checked and
installed on their own platform at the version the real run will make. `publish-testpypi` then uploads them to
[TestPyPI](https://test.pypi.org/project/tabard/) through Trusted Publishing, with attestations, in the environment
`testpypi` (no approval step). A dry run makes no GitHub Release, writes nothing to `main` and skips `ci`
(it gates a release, not a rehearsal); the real run needs it green.

TestPyPI takes a file name once, so the upload skips files already there: a second dry run of the same version (before the
real release, which does not change the number) uploads nothing new. A dry run proves that the files build and that
TestPyPI accepts them from this workflow; to see them install, `uv pip install --index-url https://test.pypi.org/simple/
--extra-index-url https://pypi.org/simple/ tabard==0.5.0` in a fresh environment.

To rehearse the pieces locally (nothing is pushed): `uv run python tools/release.py patch --dry-run` in a clean checkout of
`main` changes `pyproject.toml`, `uv.lock` and `CHANGELOG.md` as the release would; put them back with `git restore .`.

**The changelog section** is written by git-cliff from the Conventional Commits since the previous release: `feat`
under Added, `fix` under Fixed, `perf` and `revert` under Changed, a subject starting with remove, drop or delete under
Removed, the scope `security` under Security, and a breaking change (`!` or a `BREAKING CHANGE:` footer) under
Changed, marked **Breaking**; `docs`, `test`, `style`, `ci`, `build`, `chore` and `refactor` commits are left out. A
release with none of the others is refused. Only a release writes CHANGELOG.md: a commit that changes it, except the
release's own `chore(release): vX.Y.Z`, fails `poe check`, the pre-push hook and the pull request's `ci-ok`
(`tools/check_changelog.py`). So the commit subject is the changelog line, and says the change for a user. Many changes
merged together go into one release, whichever number goes up. `uv run poe changelog` prints the section the next release
would write, with each breaking change's `BREAKING CHANGE:` footer, and changes no file. A release refuses when the
changelog has a section for the new version already.

**Recovering.** A run that fails before the push changed nothing: fix what it names and run it again. If the push
fails, nothing reached GitHub. If a job after the push fails (the build, the GitHub Release, the upload to PyPI), the
release commit and tag are on main: when the cause is outside the code (a runner, PyPI's settings), fix it and choose
*Re-run failed jobs* in the same run, which publishes the same tag; when the code is at fault, fix main and release the
next patch (nothing was uploaded to PyPI, and a version is never published twice). A failed dry run changed nothing but
TestPyPI: fix and run it again.

**One-time setup, by the owner:**
- test.pypi.org, *Publishing*: add a pending publisher for the project `tabard`: owner `jcakstins`, repository `tabard`,
  workflow `release.yml`, environment `testpypi` (a separate account from pypi.org). The first dry run creates the
  project there.
- pypi.org, *Publishing*: add a pending publisher for the project `tabard`: owner `jcakstins`, repository `tabard`,
  workflow `release.yml`, environment `pypi`. The first upload creates the project.
- GitHub, *Settings > Environments*: `testpypi`, deployments limited to the branch `main`, no reviewer (a dry run uploads
  to a test index only).
- GitHub, *Settings > Environments*: `pypi`, with the owner as required reviewer and deployments limited to the branch
  `main` and the tags `v*`.
- GitHub, *Settings > Rules*: the ruleset on `main` requires a pull request and the status check `ci-ok` (the one job
  that waits for all the others, so adding a job never changes the ruleset), with *Require branches to be up to date before merging*
  ticked (`strict_required_status_checks_policy`: it is what makes the tree that lands the tree `ci-ok` passed on, so main's push and
  the release check nothing again), and allows no force-push or deletion; repository admins may bypass it. The release job pushes its commit straight to `main`, so the credential it pushes
  with must be one the ruleset lets through: a deploy key, set up once:
  1. On your own machine: `ssh-keygen -t ed25519 -N "" -C "tabard release" -f tabard-release` (no passphrase: the
     job cannot type one). It writes `tabard-release` (private) and `tabard-release.pub` (public).
  2. *Settings > Deploy keys > Add deploy key*: title `release`, the contents of `tabard-release.pub`, tick *Allow
     write access*.
  3. *Settings > Environments > New environment* `release`; *Deployment branches and tags*: *Selected branches and
     tags*, add the branch `main` only. *Environment secrets > Add secret*: name `RELEASE_DEPLOY_KEY`, the contents of
     `tabard-release` (the private key, from `-----BEGIN` to the last `-----` line). Then delete both files.
  4. *Settings > Rules > Rulesets*, the ruleset on `main` (29172624): *Bypass list > Add bypass*, *Deploy keys*,
     *Always allow*; save.

  The key pushes to main as any other push does, so CI runs on the release commit too (a new tree). Rotate it by
  repeating the steps and deleting the old deploy key.
