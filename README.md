# Extension Tooling

Shared formatting, checks and release tooling for Huge Menace's Blender extensions

Every Huge Menace extension repository mounts this one as its `tooling/` submodule. It keeps the extensions and the code they share on one code style, one set of checks and one release process. Its scripts are for developers. Nothing in it ships inside an extension.

## Features

- **Formatting:** `format.py` applies the shared code style: import order, blank lines, banner headers, wrapping long lines at their brackets, comment wrapping, line length, quotes and US spelling. It formats Rust with rustfmt, and wraps the comments in Rust, Slang, TOML, YAML, TypeScript, JavaScript and JSONC the same way as in Python. It fixes British spellings with codespell's dictionary, and reports the ones inside names and file names to rename by hand.
- **Checks:** `check.py` runs ruff, basedpyright in strict mode, pytest, Rust's fmt, clippy, tests and advisory audit, a version check, and a smoke test in both the minimum and the latest Blender. It also notes a submodule that is behind its latest release.
- **Smoke test:** each zip is installed into a throwaway Blender profile. An extension with code is enabled and disabled twice, and its preferences must survive a restart. A theme is applied, and must become the current theme.
- **Native modules:** `build_native.py` builds Rust crates with maturin for each of Blender's platforms.
- **Packaging:** `package.py` builds one zip per platform and validates each with Blender.
- **Releases:** `release.py` works out the version from conventional commits, writes the user-facing changelog, stamps every version number, then commits and tags.
- **Shared configs:** `sync.py` keeps editor, git, Rust, license and GitHub files identical in every repository.
- **CI:** one reusable GitHub Actions workflow checks every push and pull request, and builds and publishes releases.
- **Conventions:** [agents/conventions.md](agents/conventions.md) sets the style, naming, architecture and commit rules for people and coding agents.

## Requirements

- Python 3.14, the version CI uses, and git.
- rustup, for repositories with a native module. It installs the Rust release that `rust-toolchain.toml` pins, and `bootstrap.py` installs maturin.
- Blender 4.5.0 and the latest Blender release, for packaging and the smoke test.

## Using It

Every repository behind [Huge Menace's extensions](https://extensions.hugemenace.co) uses it: each extension, [ext_common](https://github.com/hugemenace/ext_common), and the web repositories that build the extension site and run the usage stats service.

### Adding It to a Repository

1. Mount it as `tooling/`:

   ```
   git submodule add https://github.com/hugemenace/ext_tooling.git tooling
   ```

2. Add an `ext.toml` at the repository root:

   | Key | Meaning |
   |---|---|
   | `year` | The year the project started, for the copyright lines |
   | `crates` | Folders holding a Rust crate to build as the native module |
   | `library_crates` | Folders holding a Rust crate that native modules depend on by path, such as `ext_common`'s `crate`. It is checked, but never built on its own or packaged |
   | `test_crates` | Folders holding a native module built only for this repository's own tests, for this machine |
   | `platforms` | The Blender platforms to build for, such as `linux-x64` and `windows-x64`. Leave it out for an extension with no native module |
   | `include` | Patterns for the tracked files that go in the extension zip. They must cover `blender_manifest.toml`, and `__init__.py` in an extension with code. Files in any `tooling`, `tests` or `__pycache__` folder are always left out |
   | `pre_build` | A Python script to run before each native build, before the rust check, and before each package if `generated` is set |
   | `generated` | A table of the untracked files `pre_build` writes that go in the extension zip. Each key is the file's name in the zip, and its value is the path `pre_build` writes, such as `"inky.xml" = "dist/inky.xml"` |
   | `blender_tests` | `true` when the tests run Blender, so CI installs it. Extensions and this repository always get it |
   | `slangc` | The Slang compiler version that `pre_build` compiles shaders with, such as `"2026.18.2"`, so CI installs it for the builds and the checks |
   | `override` | Paths of files `sync.py` writes that this repository keeps its own version of, such as `".github/ISSUE_TEMPLATE/bug_report.yml"`. `sync.py` writes them only if they are missing |
   | `proprietary` | `true` for a closed-source repository. `sync.py` then writes an all-rights-reserved `LICENSE` and no `gpl-3.0.txt` |
   | `name`, `tagline` | Only for a repository without a `blender_manifest.toml`. An extension takes them from its manifest |

   Any other key is an error, so a misspelt key cannot be ignored.

3. Run `python tooling/sync.py` to copy in the shared configs and the CI workflow, then `python tooling/bootstrap.py` to set up `.venv` and `python tooling/bootstrap.py --hook` to add the git hooks.

### Commands

Run them from the repository root.

| Task | Command |
|---|---|
| Set up `.venv`; `--hook` only adds the git hooks that check formatting and commit messages | `python tooling/bootstrap.py [--hook]` |
| Update the shared configs | `python tooling/sync.py [--check]` |
| Format | `python tooling/format.py [--check \| --diff \| --staged] [paths…]` |
| Run every check | `python tooling/check.py [--only <checks> \| --skip <checks>]` |
| Build the native modules for this machine | `python tooling/build_native.py` |
| Build the extension zips into `dist/` | `python tooling/package.py [--platform <name>]` |
| Write the names the usage stats can count to `dist/allowlist.json` | `python tooling/allowlist.py` |
| Release | `python tooling/release.py [patch \| minor \| major \| X.Y.Z] [--dry-run]` |

Each script's `--help` lists the rest of its options. The smoke test, packaging and `allowlist.py` find Blender through the `BLENDER_MIN` and `BLENDER_LATEST` environment variables. `python tooling/install_blender.py --into <folder>` downloads both builds for this machine, checks each against the digest pinned in `lib/blender.py`, and prints those variables. `--archives <folder>` keeps the downloads to reuse, and `python tooling/install_slangc.py --into <folder>` downloads the pinned `slangc` and prints the folder to add to `PATH`. A repository with a crate also needs cargo-audit, for the rust check, and cargo-about, which writes the third-party license notices into each zip with a native module. `python tooling/install_cargo_tools.py --into <folder>` downloads both, checks each against the digest GitHub publishes, and prints the folders to add to `PATH`. Each installer downloads this machine's build. Blender 5.3 publishes no Intel Mac build, so `install_blender.py` refuses that platform. cargo-audit publishes none for Windows on Arm and cargo-about none for Intel Macs, so there `install_cargo_tools.py` prints the `cargo install` command that builds the missing tool.

### CI

`sync.py` writes `.github/workflows/ci.yml`, which calls this repository's shared workflow at the `v1` tag:

- every push to `main` and every pull request builds the native modules for every platform, and runs `check.py` on Linux;
- pushing a `vX.Y.Z` tag builds every platform, runs the checks, packages and validates the zips, and publishes a GitHub release with that version's changelog section as its notes;
- running the workflow by hand with a version and a rev number publishes a `vX.Y.Z-revN` prerelease.

CI checks out with the workflow's own token, which can read every public submodule. It also reads two pairs of optional repository secrets, each the ID and private key of a GitHub App:

- `HM_READ_APP_ID` and `HM_READ_APP_PRIVATE_KEY`, an app that can only read, for a repository with a private submodule. It checks out the repository and its submodules.
- `HM_APP_ID` and `HM_APP_PRIVATE_KEY`, an app that can write to the extension repository and the usage stats service. Only the job that runs after a release uses it, to tell them to rebuild. That job checks out nothing and runs no code from the repository.

Pull requests from forks get no secrets.

### Updating

A new release of this repository reaches the others when they move their submodule to its tag and run `python tooling/sync.py`, which also deletes any file it no longer writes. Releases within one major version keep the workflow, commands and `ext.toml` working unchanged.

## Reporting Issues

Report bugs and request features on the [issue tracker](https://github.com/hugemenace/ext_tooling/issues). For a bug, include the command you ran, its output, and your operating system.

## Development

```
git clone https://github.com/hugemenace/ext_tooling.git
cd ext_tooling
python bootstrap.py
python bootstrap.py --hook
python check.py
```

- Here the scripts are at the repository root, so the commands drop `tooling/`.
- `bootstrap.py` needs Python 3.14, the version CI uses. It creates `.venv` with the development dependencies. Then `--hook` installs git hooks that check the formatting of the staged files and the commit message before each commit.
- `check.py` runs every check a release needs.
- `pin_requirements.py` writes the hashes in `requirements-dev.txt`, after a version there is changed.

## Contributing

Contributions are welcome. Before changing code, read [AGENTS.md](AGENTS.md) for how this repository fits together, and [agents/conventions.md](agents/conventions.md) for the style, naming and commit conventions every Huge Menace repository follows. Both apply to people and coding agents alike.

- Open an issue to discuss anything large before starting on it.
- Keep each pull request to one change.

## Supporting Huge Menace

Extension Tooling is free and open source. If it saves you time, you can support its development on [Patreon](https://www.patreon.com/hugemenace).

## License

Extension Tooling is free software, licensed under the GNU General Public License, version 3 or later. See [LICENSE](LICENSE) and [gpl-3.0.txt](gpl-3.0.txt).
