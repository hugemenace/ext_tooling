# Extension Tooling

The shared tooling for Huge Menace's Blender extension repositories: formatting, checks, native builds, packaging, releases and CI. Every other `ext_` repository mounts it as its `tooling/` submodule, so a change here reaches all of them.

The shared conventions in `agents/conventions.md` apply here too. Read them before changing anything:

@agents/conventions.md


## Layout

```
ext_tooling/
├── <command>.py                  one script per command, a thin CLI over lib/
├── lib/                          the logic the commands share
│   ├── formatting/               one module per format.py step
│   ├── smoke_blender.py          runs inside Blender, for the smoke test of an extension with code
│   ├── smoke_theme_blender.py    runs inside Blender, for a theme's smoke test
│   ├── blender_session.py        installs an extension's working tree and runs test scripts in Blender, for pytest
│   └── blender_scenes.py         runs inside Blender, the helpers those test scripts use
├── configs/                      files sync.py copies as they are; configs/rust/ holds the crates' configs, and
│                                 cargo-about's config and template, which packaging reads in place
├── templates/                    files sync.py renders or seeds, and the README template
├── agents/conventions.md         the shared conventions
├── .github/workflows/
│   ├── ci.yml                    the shared CI workflow every repository calls
│   └── pr_title.yml              the shared pull request title check every repository calls
├── pyrightconfig.base.json       the type-checking base every repository extends
├── ruff.base.toml                the ruff base every repository extends
├── requirements-dev.txt          the dev dependencies for every repository, pinned with their wheels' hashes
├── ext.toml                      name, tagline and year (there is no manifest)
└── tests/                        pytest, one file per command or formatting step
```


## Rules for This Repository

- **Commands run from the root**, without `tooling/`: `python check.py`, `python format.py`.
- **Standard library only.** The scripts run before `.venv` exists, and in CI on a bare Python. Never import a third-party package from a script or from `lib/`. A dev dependency is used from `.venv` instead, as `format.py` runs ruff and reads codespell's dictionary there. Only `lib/smoke_blender.py`, `lib/smoke_theme_blender.py`, `lib/allowlist_blender.py` and `lib/blender_scenes.py` import `bpy`, and they only run inside Blender.
- **Scripts stay thin.** Argument parsing and printing go in the script, and the logic goes in `lib/` or in plain functions the tests can call.
- **Exit codes** come from `lib/exit_codes.py`: `SUCCESS`, `FAILURE` for a failed check or build, `USAGE_ERROR` for bad arguments or setup.
- **Errors** are raised as the module's own exception type and printed by `main` as `<script>: <message>` on stderr, with no traceback.
- **Tests** build throwaway projects and git repositories in `tmp_path`, and never change this repository. Tests that need Blender run only when `BLENDER_MIN` is set, and skip otherwise. Downloads aren't tested in pytest: check them by hand.
- **Shared files.** A change under `configs/` or `templates/` changes every repository the next time it moves its submodule and runs `sync.py`. A change to `pyrightconfig.base.json`, `ruff.base.toml` or `requirements-dev.txt` can turn their checks red. Run the checks in each affected repository before releasing such a change.
- **Dev dependencies.** `requirements-dev.txt` pins every package `.venv` installs, including each package's own dependencies, and `bootstrap.py` installs only wheels that match its hashes. To change a version, edit it there and run `python pin_requirements.py`, which writes the hashes from PyPI. It refuses a version with a wheel less than 7 days old. If a new version needs another package, `bootstrap.py` fails until that package is pinned too.
- **The shared workflows** are called at `@v1` by every repository, so a release changes their CI at once. A change to a workflow's inputs, secrets or required setup is a breaking change: it needs a `!` commit and a new major version tag.
- **Major version tag.** `release.py` moves `v1` when it releases this repository. Never move or delete it by hand.
