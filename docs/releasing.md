# Releasing crucible-postprocessing

A `vX.Y.Z` tag publishes `crucible-postprocessing==X.Y.Z` to PyPI through `.github/workflows/release.yml`, with PyPI Trusted Publishing (no stored token). The workflow checks that the tag equals the `version` in `pyproject.toml`, runs the tests, builds with `uv build`, publishes from the `pypi` environment, then creates the GitHub release with the wheel and sdist attached. Run it by hand from the Actions tab for a build-only dry run; a manual run never publishes.

## Changelog

`CHANGELOG.md` follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

- Add an entry under `Unreleased` in the same change, for anything a user of the library or crucible-worker notices: pipelines, their outputs, extras, the interface. Internal changes get no entry.
- Each entry is one short line stating what changed. No rationale, background or narration.
- Sections, in this order, only when used: `Breaking changes`, `Added`, `Changed`, `Deprecated`, `Removed`, `Fixed`.
- At release, each version starts with a one-line summary of the release.

## One-time setup

1. In this repository on GitHub: Settings -> Environments -> New environment named `pypi`.
2. On pypi.org: Your account -> Publishing -> Add a new pending publisher, with project `crucible-postprocessing`, owner `MolecularFoundryCrucible`, repository `crucible-postprocessing`, workflow `release.yml`, environment `pypi`.

## Cutting a release

1. Pick `X.Y.Z` (semver).
2. Set `version = "X.Y.Z"` in `pyproject.toml` and run `uv lock`.
3. In `CHANGELOG.md`, add `## [X.Y.Z] - YYYY-MM-DD` under `Unreleased` with the summary line, and update the comparison links at the bottom.
4. On a branch `release/X.Y.Z`, commit as `Release X.Y.Z` and open a pull request.
5. After it merges, tag the merge commit and push the tag:

   ```bash
   git fetch origin && git tag -a vX.Y.Z -m "X.Y.Z" origin/main
   git push origin vX.Y.Z
   ```

6. Check https://pypi.org/project/crucible-postprocessing/X.Y.Z/ and tell crucible-worker the version to pin.

PyPI never accepts the same version twice: a botched release needs a new version, not a re-tag.
