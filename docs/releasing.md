# Continuous integration and releasing

How a change is checked on GitHub and how a version reaches PyPI. The short rules for contributors are in
[CONTRIBUTING.md](../CONTRIBUTING.md); the commands and gates run locally are in [rules.md](rules.md).

## Continuous integration

`.github/workflows/ci.yml` is the gate. It runs on every push to main, pull request and merge-queue entry, and by hand (Actions
tab, *CI*, *Run workflow*), and runs every check in parallel, on the two reference systems only (Linux x86-64 and macOS arm64,
Python 3.12): `lint.yml` (the Python and Rust gates: format, lint, dead code, dependencies, types,
workflows), `test.yml` (the suite and `cargo test`), `min-deps.yml` (the lowest allowed dependencies), `security.yml` (pip-audit, CodeQL, and dependency review on pull requests),
`pre-commit.yml` (the commit hooks over every file) and `project.yml` (the project's own jobs). `ci-ok` waits for all of
them and is the one required check. Nothing that depends on the system is in it, so a failure on one system never blocks a merge.

`.github/workflows/platforms.yml` is everything else, and does not gate: on every push to main, weekly (Mondays), by hand and for every
release, it runs `test.yml` on the remaining systems and Pythons (Linux, macOS and Windows, Python 3.12 to 3.14, less the
reference cells) and `build.yml`: the sdist and one abi3 wheel per platform ([which](template-decisions.md#platforms);
built with maturin-action, no build cache), checked by `tools/check_dists.py` and kept as one `dist` artifact; then each wheel is
installed from that artifact alone on its own platform and the sdist is built on Linux, `tools/check_installed.py` names the
file each came from, and each runs the project's smoke command (the template's: `tabard scale 3 2`), so the Rust
extension runs.`platforms-ok` is its one result. A red run there is noted (a ticket, a line in the project's notes) and fixed later; it is not
chased on the spot. `security.yml` also runs weekly on its own. Each of these workflows can be started by hand. A release
runs both workflows on the commit it releases and publishes only when both are green, so nothing that fails on any
system is published.

## Releasing

Versions follow [Semantic Versioning](https://semver.org/). Before 1.0 a minor release may change the public API (0.2.0
may rename a function); a patch release never does. The version is written in `pyproject.toml` and changed only by a
release. A release is made on GitHub: *Actions*, *Release*, *Run workflow* on `main`, choosing the number that goes up:

| Choice | From 0.4.2 |
|---|---|
| `patch` | 0.4.3 |
| `minor` | 0.5.0 |
| `major` | 1.0.0 |

**What the run does** (`.github/workflows/release.yml`). It refuses a branch other than main, then runs `ci` and
`platforms` on the commit; a failure on any system stops it there. Then `tools/release.py` checks, changing nothing,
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
`testpypi` (no approval step). A dry run makes no GitHub Release, writes nothing to `main` and skips `ci` and
`platforms` (they gate a release, not a rehearsal); the real run needs both green.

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
  that waits for all the others, so adding a job never changes the ruleset) and allows no force-push or deletion;
  repository admins may bypass it. The release job pushes its commit straight to `main`, so the credential it pushes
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

  The key pushes to main as any other push does, so CI and Platforms run on the release commit too. Rotate it by
  repeating the steps and deleting the old deploy key.
