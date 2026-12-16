# Changelog

## 1.35.1 — 2026-12-16

### Bug Fixes

- Keep the spelling of a GitHub Actions job's 'cancelled' result
- Fail the check job with a clear error when a native module build is canceled

## 1.35.0 — 2026-12-16

### Features

- Check out private submodules with a read-only app, and build every platform on every push

## 1.34.0 — 2026-12-16

### Features

- Drop the pull request title check, and remove its workflow from each repository when synced

## 1.33.0 — 2026-11-28

### Features

- Check and fix US spelling in format.py with codespell

## 1.32.0 — 2026-11-27

### Features

- Run pre_build before the rust check and install slangc in the build jobs

## 1.31.0 — 2026-11-27

### Features

- Install blender, slangc and the cargo tools on macos and windows
- Build test crates for the machine the tests run on

### Bug Fixes

- Keep lf line endings and utf-8 output on windows

## 1.30.1 — 2026-11-23

Maintenance release.

## 1.30.0 — 2026-11-22

### Features

- Check the formatting of staged files in a pre-commit hook, and make bootstrap's --hook a separate action

## 1.29.1 — 2026-11-22

Maintenance release.

## 1.29.0 — 2026-11-19

### Features

- Add docs.py, which writes the reference an extension's docs are built from

## 1.28.0 — 2026-11-18

### Features

- Reject except Exception unless the catch is marked as deliberate

## 1.27.0 — 2026-11-17

### Features

- Load each native module on the runner that built it, so a broken binary cannot be published
- Note a submodule that is behind its latest release
- Install the pinned cargo-audit and cargo-about
- Audit each crate for known vulnerabilities
- Open Dependabot updates for crates and npm packages
- Ship the licences of the crates linked into each native module
- Require X | None, collections.abc imports and an explicit strictness for zip
- Add an operator sweep that finds exceptions operators let escape when run from a script

### Bug Fixes

- Reject a misspelt key in ext.toml

## 1.26.0 — 2026-11-16

### Features

- Support library and test crates in ext.toml
- Record what a panel or menu draws for a snapshot

## 1.25.0 — 2026-11-11

### Features

- Smoke test with Blender 5.3.0

## 1.24.0 — 2026-11-08

### Features

- Check that each pull request's title is a conventional commit
- Link Discord and support email from the new issue page

## 1.23.0 — 2026-11-08

### Features

- Sync Dependabot, CODEOWNERS and the community files

## 1.22.1 — 2026-11-08

### Bug Fixes

- Retry slangc downloads that fail or time out
- Download slangc through GitHub's API when its release link fails

## 1.22.0 — 2026-11-08

### Features

- Smoke test with Blender 5.2.3, the latest LTS

### Bug Fixes

- Retry refused Blender downloads, check them against pinned digests and cache them in CI

## 1.21.1 — 2026-11-08

Maintenance release.

## 1.21.0 — 2026-11-07

### Features

- Let a closed-source repository opt out of the GPL licence

## 1.20.0 — 2026-11-01

### Features

- Package, check and release theme extensions

## 1.19.2 — 2026-10-31

### Bug Fixes

- Link rust-analyzer to each crate in the VS Code settings

## 1.19.1 — 2026-10-30

### Bug Fixes

- Keep Blender from crashing when an extension's native module is rebuilt

## 1.19.0 — 2026-10-28

### Features

- Head every source file with the Huge Menace wordmark instead of a per-repository banner

## 1.18.0 — 2026-10-27

### Features

- Package stable releases as formal releases, and attach an allowlist to prereleases and send them to the usage stats service

## 1.17.0 — 2026-10-26

### Features

- Read extensions.toml in tooling/lib, with an optional release pin
- Write the operators and menus an extension registers to dist/allowlist.json
- Attach the allowlist to each extension release and send extension-released to the usage stats service

## 1.16.0 — 2026-10-26

### Features

- Wrap the comments in TypeScript, JavaScript and JSONC files
- Read GitHub releases and download their assets in tooling/lib

## 1.15.1 — 2026-10-26

Maintenance release.

## 1.15.0 — 2026-10-26

### Features

- Pin every dev dependency with its wheels' hashes, and install only wheels that match them
- Fail the Rust checks and builds when Cargo.lock is out of date
- Wrap the comments in .npmrc files

## 1.14.2 — 2026-10-24

### Bug Fixes

- Record the add-on's version as a placeholder in registration snapshots, so a release does not change them

## 1.14.1 — 2026-10-24

### Bug Fixes

- Run the checks that can use the GPU one at a time, so they don't run it out of memory

## 1.14.0 — 2026-10-24

### Features

- Report anything Blender prints while the smoke check enables or disables an extension

## 1.13.0 — 2026-10-23

### Features

- Let a repository keep its own version of a synced file through ext.toml's override

## 1.12.0 — 2026-10-23

### Features

- Ignore Node, Astro and Wrangler output in the shared .gitignore

## 1.11.0 — 2026-10-23

### Features

- Drive modal operators with mouse events and record their drawing in the Blender test harness

## 1.10.0 — 2026-10-21

### Features

- Wrap long Python lines at their brackets in format.py

## 1.9.0 — 2026-10-21

### Features

- Add editor, snapshot and operator-call helpers to the Blender test harness

### Bug Fixes

- Start every Blender test run from the default preferences

## 1.8.0 — 2026-10-21

### Features

- Add a harness that runs add-on tests in Blender

## 1.7.1 — 2026-10-20

Maintenance release.

## 1.7.0 — 2026-10-20

### Features

- Pin the Rust release in a synced rust-toolchain.toml that CI installs
- Require the Python version CI uses when creating .venv
- Wrap the comments in TOML and YAML files, and format templates as the files they become

## 1.6.1 — 2026-10-20

### Bug Fixes

- Stop a release early if its tag exists, and report git errors without a traceback

## 1.6.0 — 2026-10-19

### Features

- Install the slangc version that ext.toml pins in CI

## 1.5.0 — 2026-10-19

### Features

- Format Rust and Slang files, including their comments

## 1.4.0 — 2026-10-17

### Features

- Add a native module loader for add-on tests

## 1.3.2 — 2026-10-17

Maintenance release.

## 1.3.1 — 2026-10-16

### Bug Fixes

- Remove unnecessary escapes after string quote conversion

## 1.3.0 — 2026-10-16

### Features

- Leave every submodule out of the seeded pyright and ruff configs

### Bug Fixes

- Report a repository with no commits instead of crashing when packaging

## 1.2.0 — 2026-10-16

### Features

- Wrap comments onto balanced lines in format.py

## 1.1.3 — 2026-10-16

### Bug Fixes

- Leave tests folders out of extension zips

## 1.1.2 — 2026-10-15

Maintenance release.

## 1.1.1 — 2026-10-15

Maintenance release.

## 1.1.0 — 2026-10-15

### Features

- Add blender_tests to ext.toml so CI installs Blender for repositories without a manifest

## 1.0.1 — 2026-10-15

Maintenance release.

## 1.0.0 — 2026-10-15

### Features

- Add the formatter shared by all extensions
- Add the release script and changelog generator
- Add a commit-msg hook that checks for one conventional commit line
- Add the native module build script
- Add the packager that builds one validated zip per platform
- Add check.py with a headless smoke test and a preference round trip
- Add install_blender.py to download the minimum and latest Blender builds
- Print the CI build matrix with build_native.py --matrix
- Print a version's release notes with release.py --notes
- Move the major version tag when releasing the tooling
