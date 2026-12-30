# Contributing

## Licensing of contributions

This project is **source-available**, not open source: it is licensed under
[PolyForm Shield 1.0.0](LICENSE), which permits everything except using the
software to provide a product or service that competes with it. Releases through
v0.1.82 were published under the MIT License and remain MIT permanently
([LICENSE-MIT-HISTORICAL](LICENSE-MIT-HISTORICAL)).

**By opening a pull request you agree that:**

1. You own the copyright in your contribution, or have the right to submit it.
2. You grant Andrew Willems a perpetual, worldwide, irrevocable, royalty-free
   license to use, reproduce, modify, distribute and **sublicense** your
   contribution, including the right to license it under terms other than
   PolyForm Shield — including commercial terms.
3. Your contribution is also licensed to everyone else under the project license.

Point 2 is what keeps the project able to offer **commercial licenses** to parties
who want to compete or embed. Without it, every outside contribution would be a
veto on that, because the project could no longer license the whole work. It does
not take your copyright away — you keep it, and you can do whatever you like with
your own code elsewhere.

If you'd rather not agree to this, open an issue describing the change instead of a
pull request and it can be implemented independently. If your employer owns your
work, get their sign-off before contributing.

## Commit / PR conventions

This repo uses **[Conventional Commits](https://www.conventionalcommits.org/)** to drive
automated versioning and the changelog. Because we **squash-merge**, the **pull-request
title** becomes the single commit on `main`, so the PR title must follow the convention:

```
<type>[optional scope]: <summary>
```

A workflow (`.github/workflows/pr-title.yml`) lints every PR title. Allowed types:

| Type | Use for | Release effect (pre-1.0) |
|------|---------|--------------------------|
| `feat` | a new capability | patch bump (minor once ≥ 1.0) |
| `fix` | a bug fix | patch bump |
| any type with `!` (`feat!`, `chore!`, …) or a `BREAKING CHANGE:` footer | a breaking change | **minor** bump (major once ≥ 1.0) |
| `docs`, `refactor`, `perf`, `test`, `build`, `ci`, `chore`, `revert` | everything else | changelog-only; no release on its own |

Examples: `feat(climate): add ClimRR fire-weather leg` · `fix: handle 0–360 longitude grids`
· `docs: expand methodology caveats`. Keep the summary lowercase and imperative.

## Spelling

Write **US English** everywhere — code, comments, docs, the site and test names:
"story/stories" (a building's floors), "neighbor", "color", "modeled", "license",
"center", "meter". `tests/test_us_spelling.py` fails on the common British forms.
Proper names keep their own spelling (Centre County, PA; Bal Harbour, FL), and so do
identifiers owned by someone else (Python's `Future.cancelled()`, OSM's
`amenity=sports_centre`).

## Releases (automated)

Releases are handled by **[release-please](https://github.com/googleapis/release-please)** —
you do not bump versions or edit `CHANGELOG.md` by hand:

1. Merge feature/fix PRs to `main` as usual (squash).
2. release-please keeps an open **"release PR"** that accumulates the next version and the
   changelog. Review/edit it like any PR.
3. **Merging the release PR** bumps `pyproject.toml`, updates `CHANGELOG.md`, creates the
   `vX.Y.Z` git tag, and publishes the GitHub Release.

The version source of truth is `[project].version` in `pyproject.toml`; the current released
version is tracked in `.release-please-manifest.json`.

## Tests

```bash
pip install -e ".[api,dev]"            # editable install + FastAPI + pytest/ruff/httpx
pytest                                 # run the whole suite
ruff check .                           # lint (pyflakes: unused imports/vars, undefined names)
```

The `[api]` extra lets the API tests run (they self-skip when FastAPI is absent);
`[dev]` pulls in pytest, ruff, and httpx2 (which Starlette's `TestClient` needs.)
To run one stage on its own, name the file: `pytest tests/test_dimensions.py`.

**CI** (`.github/workflows/ci.yml`) runs `ruff check` + `pytest` on every push and
pull request across Python 3.10 and 3.12, so regressions are caught before merge.

The deployed API (Dockerfile, `render.yaml`) installs from the hash-pinned
`requirements-api.txt` instead. After changing a runtime or `[api]` dependency in
`pyproject.toml`, regenerate it with the `uv pip compile` command in its header;
CI fails while the lock no longer satisfies `pyproject.toml`.

## Product and design docs

Read these before changing what the site or the label says or looks like, and update
them in the same pull request when a change makes them wrong:

- **[PRODUCT.md](PRODUCT.md)**: who the label is for, and what must not change (the
  building/site split, the disclaimer on every label, no invented claims).
- **[DESIGN.md](DESIGN.md)**: the site's colors, type, drawings, and rules.

## Docs stay in sync with the code

The README's dimension roster and the website's Setup / Reference pages
(`docs/setup.html`, `docs/reference.html`) are generated from the scoring
engine's own constants, so they can't silently drift as the code changes. The
code-derived regions are wrapped in `<!-- BEGIN AUTOGEN:… -->` / `<!-- END
AUTOGEN:… -->` markers; everything between a marker pair is overwritten by the
generators. After changing a dimension, construction/condition/foundation
factor, resilience upgrade, or preset, regenerate and commit the result:

```bash
python scripts/sync_readme.py --write   # README dimension roster
python scripts/sync_docs.py --write      # Setup + Reference tables
```

CI runs both with `--check` and fails until the committed docs match the code.
The curated prose that annotates each value lives beside the constant it
describes in `scripts/sync_docs.py`, keyed so a new dimension/upgrade/preset
fails loudly there until it's documented.

Regenerating the bundled climate data needs the build extra (`pip install -e ".[build]"`,
heavy: `xarray`/`netCDF4`) and is documented in `scripts/build_climate_projections.py`.
