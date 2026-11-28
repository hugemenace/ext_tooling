# Huge Menace Conventions

These conventions apply to every Huge Menace extension repository: Huge Menace's extensions and the shared repositories. They are written for anyone changing the code, people and coding agents alike.

Every repository follows the same style and naming, with no exceptions for older code. Each repository's `AGENTS.md` covers what is specific to it: its architecture, and any edge cases these conventions don't settle. Where the two disagree, the repository's `AGENTS.md` wins.

This file lives in `ext_tooling` and reaches the other repositories as the `tooling/` submodule. It only exists after `git clone --recursive` or `git submodule update --init`.


## Before You Change Anything

- Read the code around the change and follow it. Consistency with the existing code beats general best practice.
- Keep the diff focused on the task. Don't refactor, rename or reformat code you weren't asked to touch.
- Prefer the smallest change that fully solves the problem, and straightforward code over clever or abstract code.
- Reuse the vocabulary, helpers and patterns that already exist before adding new ones.
- Don't add a dependency without discussing it first.


## Repository Layout

A repository named `ext_<name>` is checked out or mounted as a folder named `<name>`. An extension's package is therefore named after its ID, such as `relay`, and imports never mention `ext_`.

```
<extension>/
├── __init__.py               METADATA and the common.registration bootstrap
├── blender_manifest.toml
├── ext.toml                  tooling config: year, crates, library_crates, test_crates, platforms, include, pre_build, generated, blender_tests, slangc, override, proprietary. Any other key is an error
├── README.md                 written from tooling/templates/README.md.template
├── AGENTS.md
├── CLAUDE.md                 imports AGENTS.md
├── CHANGELOG.md              user-facing, shipped in the extension zip
├── modules/<group>/…         feature groups
│   └── native/               the native group: Rust crate and typed stubs (extensions with a native module)
├── tests/                    pytest, never shipped
├── common/                   ← ext_common (submodule)
└── tooling/                  ← ext_tooling (submodule, never shipped)
```

**Submodules are owned by their own repositories.** Don't edit `common/` or `tooling/` from inside an extension. Make the change in that repository, tag a release there, then move the extension's submodule to the new tag:

```
git -C tooling fetch origin tag v1.2.0
git -C tooling checkout v1.2.0
git add tooling
```

Fetch the one tag you need. `ext_tooling`'s major version tag (`v1`) moves with every release, so `git fetch --tags` in an existing clone refuses to update it and fails. Nothing local uses that tag, so the error is safe to avoid this way.

Stage the move before running `bootstrap.py`. It runs `git submodule update`, which checks out the commit the index records, so an unstaged move is undone.

**`common` is vendored, not installed.** Each extension carries its own copy, so `common`:

- uses relative imports only, and never assumes its own top-level name;
- registers no Blender class with a fixed idname;
- takes anything that differs between extensions, such as a name, prefix or URL, from the `Host` record the extension passes in at bootstrap;
- keeps constants that are shared across every extension, such as the usage stats service's address, in itself, so each has one source.


## Commands

Run these from the repository root. In `ext_tooling` itself the scripts are at the root, so leave out `tooling/`.

**Read a script's `--help` before using an option you haven't checked.** The table below shows each script's usual form, not every option or how each is written. For example, `--only` and `--skip` take one comma-separated list (`--only sync,format`), not separate words.

| Task | Command |
|---|---|
| Create `.venv` (Python 3.14, as CI uses) and install the dev dependencies; `--hook` only adds the git hooks that check formatting and commit messages | `python tooling/bootstrap.py [--hook]` |
| Update the shared configs | `python tooling/sync.py [--check]` |
| Format | `python tooling/format.py [--check \| --diff \| --staged] [--only <steps>] [paths…]` |
| Run every check | `python tooling/check.py [--only <checks> \| --skip <checks>]` |
| Install this machine's build of the minimum and latest Blender, printing their variables | `python tooling/install_blender.py --into <folder>` |
| Install this machine's build of the `slangc` that `ext.toml` pins, printing its folder | `python tooling/install_slangc.py --into <folder>` |
| Install this machine's builds of the cargo-audit and cargo-about that tooling pins, printing each folder to add to `PATH`. A repository with a crate needs both. A tool with no build for this machine names the `cargo install` command to build it | `python tooling/install_cargo_tools.py --into <folder>` |
| Build the native modules for this machine, or load each one built for it and print its version | `python tooling/build_native.py [--platform <name> \| --load]` |
| Build the extension zips into `dist/` | `python tooling/package.py [--platform <name>] [--combined]` |
| Write the operators and menus the extension registers, the names its usage stats can count, to `dist/allowlist.json` | `python tooling/allowlist.py` |
| Release | `python tooling/release.py [patch \| minor \| major \| X.Y.Z] [--dry-run] [--yes] [--push]` |
| Print a version's changelog section, or a preview of it before release | `python tooling/release.py X.Y.Z --notes` |

`check.py` runs these checks, and a release runs all of them first:

| Check | What it runs |
|---|---|
| `sync`, `format` | `sync.py --check` and `format.py --check` |
| `ruff`, `types` | ruff and basedpyright |
| `tests` | pytest over `tests/` |
| `rust` | `cargo fmt --check`, clippy with warnings as errors, `cargo test --no-default-features` and `cargo audit`, in each crate. Clippy and the tests run with `--locked`, so they fail if `Cargo.lock` is out of date. The audit fails on a crate with a known vulnerability, apart from the advisories `lib/cargo_tools.py` lists with the reason each is not reachable |
| `versions` | The manifest, `METADATA`, each `Cargo.toml` and `Cargo.lock`, the latest `CHANGELOG.md` section and the latest stable tag all carry the same version |
| `smoke` | The smoke test, on both `BLENDER_MIN` and `BLENDER_LATEST` |
| `submodules` | Each submodule's pinned release against the latest on its remote. A submodule that is behind is a `note`, not a failure, and the check is skipped if the remote cannot be read |

**Smoke test.** It installs the zip `package.py` would build for this machine into a throwaway Blender profile, so `git add` new files and build the native module first.

- **Registration.** It enables and disables the extension twice. Each disable must leave nothing behind: no registered class, handler, extension keymap item, or property on a Blender type.
- **Preferences.** It changes every preference not marked `SKIP_SAVE`, then restarts Blender with no stored preferences. Every value must come back from the extension's own preference file.
- **Themes.** A theme has no registration or preferences. Instead, its theme file is applied the way Blender's extension system applies an installed theme, and must become the current theme.

Run `format.py` and basedpyright over any file you touch before handing work back.

**Type checking:**

- Run basedpyright as `.venv/bin/basedpyright <path>`, or `.venv\Scripts\basedpyright <path>` on Windows. Never use bare `pyright` or `npx pyright`.
- `bpy` types come from `fake-bpy-module-4.5`, the API of the minimum supported Blender. `bootstrap.py` patches one known gap in it: `Context`'s properties.

**Shared configs.** `sync.py` copies these from `tooling` and `--check` fails on any drift, so change them in `ext_tooling`, never in place:

- `.editorconfig`, `.gitattributes`, `.gitignore` and `.vscode/settings.json`, which also links rust-analyzer to each crate in `ext.toml`, since it doesn't look for one as deep as `modules/native`;
- `LICENSE` (filled in from the project's name and tagline), `gpl-3.0.txt` and `.github/`: funding, issue and PR templates, `CODEOWNERS`, the Dependabot config, and the contributing guide, security policy and code of conduct. A closed-source repository sets `proprietary = true` in `ext.toml`, which swaps `LICENSE` for an all-rights-reserved one and leaves out `gpl-3.0.txt` and those last three files;
- `.github/workflows/ci.yml` and `.github/workflows/pr_title.yml`, which call the shared workflows in `ext_tooling`;
- for each crate in `ext.toml`: `rustfmt.toml`, `clippy.toml` and the `[profile.release]` table of `Cargo.toml`;
- if `ext.toml` lists a crate, `rust-toolchain.toml` at the root, which pins the Rust release that every machine and CI use.

**Dependabot** opens one pull request a week for the workflows' actions, one for the crates if `ext.toml` lists any, and one for the npm packages if the repository has a `package.json`. Each skips a release less than 7 days old. The Python dev dependencies are pinned by hand through `pin_requirements.py`.

A repository that needs its own version of one of these files, such as an issue template, lists its path in `ext.toml`'s `override`. `sync.py` then writes it only if it is missing, and `--check` leaves it alone.

Ignore rules for one repository go in a `.gitignore` inside the folder they apply to. `pyrightconfig.json` and `ruff.toml` are created once by `sync.py` and then belong to the repository: they extend the shared base, leave out `tooling` and every other submodule (each is checked in its own repository), and add only what the repository needs.

**Blender binaries** come from the `BLENDER_MIN` (4.5.0) and `BLENDER_LATEST` environment variables. Never write a local Blender path into a tracked file.

**Headless checks.** Static checks can't exercise `bpy`, so verify geometry and math headlessly with `"$BLENDER_LATEST" --background --factory-startup --python <script>`. Keep scratch scripts outside the repository. Anything interactive still needs checking by hand in a running Blender.

**Dev install.** Blender loads an extension by folder name. Symlink the repository into Blender's `extensions/user_default/` under the extension ID (`relay`), not the repository name (`ext_relay`).


## Code Style

`format.py` enforces the mechanical rules below. Write code that already follows them, so the formatter has nothing to change.

### Formatting

- **Line width** is 120 columns. Don't wrap lines that fit.
- **Long lines** are wrapped at a bracket. `format.py` does this for Python:
  - The opening bracket ends the first line, the contents fill each line at one more indent with a trailing comma, and the closing bracket starts the last line.
  - An item too long for a line of its own is wrapped the same way, and a comprehension puts each `for` and `if` clause on a line of its own.
  - Of the brackets whose first and last lines fit, the one holding the most is split, so a function's parameters are split rather than its return annotation.
  - A trailing comment stays on the first line, where `# pyright: ignore` still covers the error.
  - Lines it can't wrap are left for you and reported by the length check: a line with no brackets, a long string, a bracket inside a chain of `and`, `or` or a conditional expression (wrap the chain in parentheses), and a line that continues a bracket opened on an earlier line.
- **Comments** that run over one line are wrapped onto the fewest lines that fit, with the lines as even as possible, so none trails off with a word or two.
  - `format.py` rewraps each block of comment lines at the same indent as one paragraph, in Python, Rust, Slang, TOML, YAML, TypeScript, JavaScript and JSONC. A bare `#` or `//` line separates paragraphs.
  - Lines inside strings are not comments, so they are left alone. That includes TOML's multi-line strings and YAML's block scalars, such as a `run: |` script in a workflow.
  - A `.template` file is formatted as the file it becomes, so `ci.yml.template` is formatted as YAML.
  - Lines it can't reflow keep their layout: indented text, list items (`- `, `* `, `1. `) and directives such as `# pyright:`, `// @ts-expect-error`, `// prettier-ignore` and TypeScript's `///` lines.
- **Indentation** is 4 spaces in every file type. The shared `.editorconfig` also sets LF line endings, a final newline and no trailing whitespace.
- **Quotes** are double quotes, including dictionary keys and Blender enum values (`{"FINISHED"}`). A string switches to single quotes only when it contains a double quote.
- **Banner header.** Every `.py`, `.rs`, `.slang`, `.js` and `.sh` file starts with the Huge Menace wordmark, a `<name>: <tagline>` line and the copyright line, ending in `~~~`. Two blank lines follow it, or one in Rust, where rustfmt allows no more.
  - `format.py` inserts and checks it, taking the name and tagline from the manifest or `ext.toml`, so don't hand-edit it.
  - The copyright year is the year the file was created. The check leaves an existing year alone.
- **Spelling** is US English, as in Blender's interface: `color`, `center`, `gray`, `initialize`, `license`, `canceled`. That covers comments, docs, strings users see, names and file names.
  - `format.py` fixes a British spelling written as a word on its own, using codespell's British-to-US dictionary and `tooling/lib/formatting/british_spellings.txt` for the words codespell is missing.
  - A British word inside a name, or in a file name, is reported instead. Rename it by hand, with every place that uses it, since a name can reach other files, other languages and users' saved data.
  - Names from other APIs keep their spelling: Blender's `{"CANCELLED"}`, GitHub Actions' `cancelled()` and Python's `CancelledError`. So do URLs.
  - A line that has to keep a British spelling, such as a unit name a user can type, carries a `codespell:ignore` comment.
  - `CHANGELOG.md` isn't checked, since its released sections are the record of what shipped. New entries come from commit subjects, so write those in US spelling too.
- **Rust** is formatted by rustfmt, which `format.py` runs with each crate's `rustfmt.toml` and edition.
- **Slang** has no formatter, so `format.py` only adds its banner, wraps its comments and checks its line length.

### Blank Lines

- **Two blank lines** after the import block, and around every top-level function and class. An `if` or `try` holding only imports, such as `if TYPE_CHECKING:`, is part of the import block.
- **Constants:** consecutive top-level constants are separated by one blank line, or none when they belong together. Never two.
- **One blank line** between class members: class variables, methods and nested classes. A blank line never separates a decorator or a comment from the definition it belongs to.
  - One-line stub definitions such as `def width(self) -> int: ...` can stay grouped with no blank lines between them, as in a protocol.
- **No blank line** above the first statement of a block, including `elif`.
- **Before a `return`:** one blank line goes before every `return` that isn't the first statement in its block. That applies equally to a function's final `return` and to an early `return` inside a guard:

  ```python
  if not pairs:
      self.report({"WARNING"}, "Select at least one edge")

      return None

  return pairs
  ```

  A `return` that is the only statement in its block stays directly under its `if`.
- **`continue` and `break`** stay directly under the line before them.
- Single blank lines can group steps within a function body.
- Never leave three or more blank lines in a row. When you delete code, remove the blank lines that went with it.

### Imports

- **Placement.** Imports sit at the top of the module, after the banner. A `from __future__` import goes first.
- **Groups.** Three groups, separated by one blank line, in this order:
  1. plain `import x`;
  2. absolute `from x import y`;
  3. relative `from .x import y`.
- **Sorting.** Within a group, sort by line length, shortest first. Ties keep their order.
  - A trailing comment such as `# pyright: ignore[…]` doesn't count toward the length.
  - A wrapped import sorts by its length as if it were on one line.
- **One module per statement.** Never `import *`.
- **Wrapping.** A `from … import` over 120 columns goes in parentheses: names fill each line at a 4-space indent, with a trailing comma.
- **Guarded imports** stay where they are: `if TYPE_CHECKING:`, `if NATIVE_AVAILABLE:`, `try`, or inside a function.
- **Comments in the import block.** A comment on its own line inside the block stops `format.py` from rewriting that file. Keep comments on the import they describe.

### Names

- **Use full, unabbreviated words:** `index` not `idx` or `i`, `edge` not `e`, `preferences` not `prefs`, `operator` not `op`, `high` and `low` not `hi` and `lo`.
  - **Accepted abbreviations** are the ones Blender's own API uses:
    - `obj` for an object;
    - `mod` and `mods` for modifiers;
    - `bm` for a BMesh;
    - `vert` and `verts` for vertices;
    - `col` for a layout column;
    - `km` and `kmi` for a keymap and a keymap item.
  - **The context parameter** is always `context`, as in Blender's own API, never `ctx`. The `ctx_` prefix on poll check functions (`ctx_is_object_mode`) is a naming prefix, not a parameter, and stays.
- **Constants and module-level configuration** are `UPPER_SNAKE_CASE` (`ORDER`, `DEBUG_FILE`). Locals and parameters are lowercase.
- **No magic numbers.** A number whose meaning isn't plain from where it sits gets a named constant, with a comment when the reason for its value isn't obvious:

  ```python
  # The zip format cannot store a timestamp before 1980, so earlier commit times are clamped to 1980.
  ZIP_EPOCH = datetime.datetime(1980, 1, 1, tzinfo=datetime.timezone.utc)
  ```

  - Prefer a self-describing expression where one exists: `stat.S_IRUSR | stat.S_IWUSR` over `0o600`, `pattern.removesuffix("**")` over `pattern[:-2]`.
  - Use named regex groups (`match.group("version")`), never numbered ones.
  - Counters, `0`, line offsets such as `lineno - 1`, and checks such as `len(items) == 1` stay as plain numbers.
- **Private methods** start with `_`.
  - Blender's own callbacks keep their names: `poll`, `invoke`, `execute`, `modal`, `draw`, `register` and `unregister`.
  - Every other method that is only called from inside its class hierarchy is private, including hooks a base class calls on its subclasses (`_on_invoke`).
- **Blender names.** `<prefix>` is the extension ID, such as `relay` or `select_pro`. `<PREFIX>` and `<Prefix>` are the same in upper case and PascalCase: `SELECT_PRO`, `SelectPro`.

  | Thing | Pattern | Example |
  |---|---|---|
  | Operator idname | `<category>.<prefix>_<name>` | `mesh.relay_clear_edge_marks`, `object.relay_mirror` |
  | Operator class | `<CATEGORY>_OT_<prefix>_<name>`, matching its idname | `MESH_OT_relay_clear_edge_marks` |
  | Menu class and idname | `<PREFIX>_MT_<name>` | `RELAY_MT_bevel`, `SELECT_PRO_MT_pie` |
  | Panel class and idname | `<SPACE>_PT_<prefix>_<name>` | `IMAGE_PT_uven_pack` |
  | UIList class | `<SPACE>_UL_<prefix>_<name>` | `VIEW3D_UL_uven_bake_groups` |
  | PropertyGroup | `<Prefix><Name>` | `UvenBakeSet` |
  | Extension preferences class | `<Prefix>Preferences` | `RelayPreferences` |
  | Root property on a Blender type | `<type>.<prefix>`, one per type, holding everything else | `scene.uven.bake_set` |
  | Custom ID property | `<prefix>_<name>` | `relay_asset`, `uven_uv_state` |
  | Mesh attribute | `<prefix>_<name>` | `uven_stack` |
  | Node group | `<Prefix>.<Name>` | `Relay.LinearArray` |

  - **`<category>`** is the operator category (`object`, `mesh`, `uv`, `view3d`, `wm`…). The class takes the same word in capitals, as `MESH_OT_…` does for `mesh.…`.
  - **Operator names.** An operator that performs one action starts with its verb (`clear_edge_marks`, `save_selection`). An interactive tool is named after the tool (`mirror`, `edge_bevel`), as Blender's own `mesh.bevel` is.
  - **Menus** are called from several places, so they carry only the prefix.
  - **Panels and UI lists** belong to one editor, so `<SPACE>` is that editor (`VIEW3D`, `IMAGE`, `NODE`). This keeps a 3D Viewport panel and a Shader Editor panel with the same name apart.

### Types, Comments and Docstrings

- **Everything is typed.** Annotate every parameter and return type, and every class attribute whose type can't be inferred. That includes Blender operators, where `context`, `event` and the return set all get types.
  - Code must pass basedpyright in strict mode, as set in `tooling/pyrightconfig.base.json`, and ruff's annotation rules, with zero errors.
  - Blender properties declared as `flag: BoolProperty(...)` read back as unknown types, so the base config turns off the three rules that report unknown types spreading. Every other strict rule applies.
  - A `# pyright: ignore[rule]` needs the specific rule and a reason the checker can't see, such as a gap in `fake-bpy-module`.
- **Operator results** are typed `-> OperatorResult`, from `common.operators`. It is the set of Blender's literal return values, so a typo such as `{"FINISH"}` fails the check.
- **Optional types** are written `X | None`, never `Optional[X]`, and `Callable` and the other abstract types come from `collections.abc`, not `typing`. Ruff checks both. A quoted forward reference such as `"Object" | None` cannot be evaluated at runtime, so a module that needs one starts with `from __future__ import annotations`.
- **`zip()`** always says whether its inputs must be the same length, with `strict=True` or `strict=False`. For neighboring pairs, use `itertools.pairwise`.
- **Catches** name the errors they expect, such as `except (OSError, ValueError)`. An operator method that must not let an unexpected error escape is decorated with `common.errors.reports_errors`, which reports the error and cancels the operator. `except Exception` is only for code that reports or records any error, such as `reports_errors` itself, and is marked `# noqa: BLE001` with a comment that says why. Ruff checks this.
- **Optional values.** The stubs type many context members as optional.
  - Where Blender guarantees a value, narrow it with `assert value is not None`: `self.layout` in `draw`, or `context.scene` in an operator.
  - Where it can really be missing, such as `context.active_object`, check it in `poll` or with an `if`.
- **Registered properties** such as `scene.uven` and the extension's preferences are unknown to the stubs. Read them through a typed accessor function, as Relay's `theme_color()` in its `preferences` group does, never by attribute access on the Blender type.
- No docstrings or docblocks on functions, classes or methods. Strings Blender shows to users, such as `bl_description`, aren't docstrings and are fine.
- **Comments are rare.** Write one only for a reason the code can't express, such as:
  - a Blender API quirk;
  - an ordering that would break in a non-obvious way;
  - a trade-off.

  Don't restate what well-named code already says. A comment that describes the code wrongly is a bug, so delete or fix it.
- **No references to internal working files.** Comments and docs never cite plans, tasks, spikes or task IDs. State the reason directly.


## Architecture Shared by Every Extension

### Modules and Groups

Registration is automatic, through `common.registration`. Nothing keeps a hand-written list of groups or modules.

- **A group** is a subpackage of `modules/`. `discover_groups` finds groups and orders them by their `ORDER` constant, then by name.
- **The group's `__init__.py`** holds only `ORDER`, or nothing at all for a group at the default `0`.
  - `common.registration` finds the group's modules and registers them, after the groups before it have registered.
  - A group that defines its own `register`, such as `native`, registers itself instead, and its modules are not collected.
- **Registerables** are the group's loose `.py` modules.
  - Each one is loaded after the siblings it imports from, so reloads never leave a stale binding.
  - A registerable exposes `register()` and `unregister()` for the classes it defines. A module with nothing to register, such as a shared base class, simply has neither.
- **Groups are flat.** Only loose modules are collected, so a group has no nested folders. Name files to group them, as in `<mode>_<name>_menu.py`.
- **Adding things:**
  - a feature group is a new `modules/<group>/`;
  - an operator or menu is a new module in its group.

  Neither needs an edit anywhere else. A group is a coherent family, so don't make a "misc" group. Something with no home means a new group is due.
- **A base class shared by one group** lives in a `shared*.py` module in that group, not in `core`.

**The `ORDER` scale** is the same in every extension:

| ORDER | Group |
|---|---|
| -90 | `native` |
| -80 | `icons` |
| -75 | `config` |
| -70 | `preferences`: registers the class, then loads the preference store |
| -60 | `properties` |
| -50 | `lib` |
| -25 | `core` |
| 0 | feature groups and `ui` |
| 100 | `postload`: keymaps and anything else that binds to registered operators |

A group's modules load after the groups before it have registered. That ordering is what lets modules that import `NATIVE_AVAILABLE` by value see the real value. Don't move a group across this scale without understanding what depends on it.

### Where Things Go

- **Constants** that more than one module uses belong in `config`, not in whichever module needed them first.
- **Reusable behavior** belongs in `common` when it's generic, and in the extension's `lib` when it's tied to the extension's own features. Operators should read as orchestration of those functions, not as copies of them.
  - `common` is the extensions' standard library: poll checks, math, geometry and the like go there even while only one extension uses them, since others may later.
  - Only code that plainly belongs to one extension, such as Relay's utilities, stays in its `lib`.
- **One vocabulary per concept, defined in one place.** Don't build a parallel table of labels, icons or values for something that already has one.
- **Polls** return `poll_with_message(cls, context, *BUNDLE, extra_check)` from `common.polling`. That reports the first failing check's message.
  - A bundle is a named tuple of checks, such as `SELECTED_MESHES`.
  - Bundles any extension could use live in `common.polling`. Bundles specific to one extension live in its `lib/polling.py`.
  - Don't spell out a bundle's checks inline, and don't hand-write `poll_message_set` chains.
- **Errors shown to users** go through `common.errors`.
- **Keymaps** are a declarative binding table registered through `common.keymaps` in `postload`. Never edit or remove keymap items the extension didn't create.

### Preferences

- **A setting a user can change is a preference property.**
  - Its default and metadata come from `config`.
  - The code reads it through the `preferences` group, never as a constant from `config`.
- **The preference store** saves every preference property to `<config folder>/<id>_preferences.json`, and restores it on registration, so settings survive reinstalls and a change of install source.
  - Don't write save or load hooks for individual properties.
  - Mark properties that shouldn't persist with `options={'SKIP_SAVE'}`. That covers internal flags, and UI state such as the selected preferences tab, which `common.ui.tab_property` already marks.
- **Collections** aren't handled by the store. An extension that needs one saves it in its own section of the same file.

### Native Modules

- **Analysis happens in Rust.** Python reads from `bpy`, passes data to Rust, and writes the results back.
- **Data moves as flat numpy arrays**, via `foreach_get` and `foreach_set`. No per-element Python loops on hot paths.
- **Loading.** `common.native` maps the running OS and CPU to Blender's platform names (`linux-x64`, `windows-x64`, `macos-arm64`, `macos-x64`) and loads `_native-<platform>` from the `native` group's folder, `modules/native/`, which is also the crate. Binaries, `ext.toml`, CI and manifests all use those names.
- **Polls.** Every operator that needs the native module checks that it is available in `poll`, with a poll message saying why it isn't.
- **Its state in the preferences.** The General tab starts with `common.ui.draw_native_state`, which shows the binary's version once it loads, or else which features are off and the binary it expected. So the binary exports a `version()` function returning `CARGO_PKG_VERSION`, which `release.py` stamps with the extension's version.
- **Typed stubs** for the native module are declared in `modules/native/__init__.py`, under `if TYPE_CHECKING:`. Keep them in step with the Rust API.
- **Python tests** load the binary with `tooling.lib.native.load_binary(<crate folder>)`, since the extension's package imports `bpy`. So `tests/` is not a package: `tests/pytest.ini` sets `addopts = --import-mode=importlib` and `pythonpath = ..`, which puts the repository root on the path. Build the native module before running them.
- **Blender tests** run the extension in a background Blender, through `tooling/lib/blender_session.py`.
  - `install(root, blender, folder, helpers)` zips the working tree as `package.py` would, with this machine's native module, and installs it into a throwaway profile. It runs once per Blender, in a session fixture in `tests/conftest.py`:

    ```python
    from tooling.lib.blender_session import BLENDERS, SKIP_REASON, Session, install

    ROOT = Path(__file__).resolve().parents[1]
    HELPERS = [ROOT / "tests" / "<id>_scenes.py"]
    SKIPPED = [pytest.param(None, marks=pytest.mark.skip(reason=SKIP_REASON))]


    @pytest.fixture(scope="session", params=BLENDERS or SKIPPED)
    def blender(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Session:
        variable = str(request.param)

        return install(ROOT, os.environ[variable], tmp_path_factory.mktemp(variable.lower()), HELPERS)
    ```

  - `run(session, script, folder, config_files)` runs a script with the extension enabled. The script has `tooling/lib/blender_scenes.py` imported as `scenes`, and each of the extension's `helpers` imported by its file name. It returns what the script passed to `scenes.record`, and the errors the operators it called reported.
  - **Every run starts from the default preferences.** `run` empties the profile's config folder first, because the extension saves its preferences there and would load them in the next run. To test a saved file, such as an earlier version's preferences, pass it in `config_files`, keyed by file name.
  - `scenes` calls operators, reads poll messages, snapshots what the extension registers, draws every panel, menu and preferences tab into a recorder that checks the names they use, records what one panel or menu draws with `scenes.record_draw` for a snapshot, and drives modal operators.
    - `scenes.view_3d()` and `scenes.uv_editor()` run the operators called inside them in that editor, for operators that read the area, space or region.
    - `scenes.OperatorCalls` replaces a module's `bpy`, so that the operators it calls are checked for existence and properties instead of run.
    - `scenes.sweep_operators(skipped)` calls every operator the extension registers, with its default properties, in a dozen scenes from an empty scene to pose mode, wherever its poll passes. It returns each exception an operator let escape, with its scene. Every extension runs it as a Blender test that expects none, so an operator run from a script reports a message instead of raising. `skipped` names operators that must not run, such as one that opens a web page.
  - **Helpers** that only one extension needs, such as building its test meshes, go in its own helper module. The shared base config puts `tooling/lib` on the type checker's path, so the helper module can `import blender_scenes as scenes`.
  - **Snapshots.** `snapshot(path, value)` returns the JSON saved at `path`, for the test to compare with `value`. Set `EXT_UPDATE_SNAPSHOTS` to rewrite the snapshots from the run, after a change to what they hold was made on purpose.
  - **Background Blender has no events and no GPU, and never draws.** An operator called with `INVOKE_DEFAULT` runs `execute`, not `invoke`. To test `invoke` and `modal`, drive a plain copy of the operator, which keeps its class hierarchy and starts with its properties' defaults:
    - `scenes.drive_modal` sends timer events until the operator finishes, for an operator that runs on a timer.
    - `scenes.drive_events` sends a list of `scenes.Event`s, each with a mouse position and Shift, Ctrl and Alt, inside `scenes.view_3d()`. The region's size differs between Blender versions, so find where a point of the scene is with `scenes.region_position` rather than using fixed coordinates.
    - With `draw=True`, `drive_events` calls the operator's draw handlers after each event, inside `scenes.recorded_drawing`. That records each `gpu`, `gpu_extras` and `blf` call instead of making it. It also counts any draw handler the operator leaves behind.
  - **GPU resources are made in draw callbacks only.** Every `gpu` call raises in background Blender, and `blf.draw` crashes it, but background Blender never calls a draw handler. So an operator builds its shaders and batches when it draws, never in `invoke` or `modal`, and caches a shader it reuses, as `common.drawing` does.
  - What an operator looks like on screen still needs checking by hand.
  - To measure the extension's coverage, set `EXT_TEST_COVERAGE` to a folder holding the `coverage` package.
- **Rust tests** run with `cargo test --no-default-features`. Every crate makes pyo3's `extension-module` a default feature (`[features] default = ["extension-module"]`), never a fixed pyo3 feature. When it is on, the test harness can't link against Python.
- **ABI.** Crates build against `abi3-py311`, which matches Blender 4.5's Python.
- **The shared crate.** `common/crate` is a library crate for code that several native modules share, such as the prediction analyzers. A native module depends on it by path, `../../common/crate`, and its `#[pymodule]` calls `common::register(module)` to add the analyzers. `common` lists it under `library_crates` in its `ext.toml`, so the rust check covers it and `sync.py` writes its `rustfmt.toml` and `clippy.toml`. Unlike a crate under `crates`, it is never built on its own, packaged or given a release profile.
  - **Its version never changes.** Every native module's `Cargo.lock` records it, so a new version would mean updating each one for every release of `common`. The versions check and `release.py` leave it out.
  - **Its stubs** are in `common/predict_analyzers.py`. A native group's `if TYPE_CHECKING:` block imports each name as itself, `from ...common.predict_analyzers import ObjectAnalyzer as ObjectAnalyzer`, so the type checker treats it as the group's own.
- **Test crates.** A crate under `test_crates` in `ext.toml` is a native module built only for its repository's own tests, such as `common`'s `test_module`, which holds the analyzers. `build_native.py` builds it only for this machine's platform, where the tests load it, and nothing reads it from a submodule, packages it or stamps its version. CI runs the tests on Linux, so a repository whose only crates are test crates builds them for Linux there.


## Compatibility

Users update in place, so a name is permanent once it has been released. That covers:

- operator, menu and panel idnames, which user keymaps and Quick Favorites refer to;
- preference property names and enum items;
- properties on Blender types, mesh attributes and node group names, which live in users' `.blend` files;
- config and data filenames (`<id>_preferences.json`, `<id>_version.json`, and any others an extension writes).

**Never rename a released name.** If one ever has to change, it needs:

- a migration that carries users' preferences and anything stored in their files across;
- a breaking-change commit.

The minimum Blender version is 4.5.0 (`blender_version_min = "4.5.0"`). Don't use API added after 4.5.0 without a version check.


## Commits and Releases

**Conventional commits:** `type(scope): subject`, with an optional scope. A commit message is that one line, with no body or footer, so the history reads as a stream of subjects.

**Ask first.** Propose each commit message and tag, and wait for the maintainer's approval before committing or tagging. Never run `release.py` with `--yes`.

**`feat` and `fix` subjects become changelog lines**, word for word, with the type and scope removed and the first letter capitalized. Write them for users:

- Use the imperative, in lower case, with no full stop: `feat: add the remesh stack operator to the peripheral menu`.
- Describe what the user sees, not how it was done: `fix: ensure shared data-blocks are made single user when applying all modifiers`.

**Choosing a type:**

| Type | Use for |
|---|---|
| `feat` | Anything a user would notice as new or improved, including UI and wording changes |
| `fix` | A bug a user could hit |
| `perf` | A user-visible speed-up |
| `refactor`, `chore`, `test`, `docs`, `ci`, `build`, `style` | Changes a user wouldn't notice. These are left out of the changelog |

If a user would notice the change, it isn't `chore`.

**Breaking changes** take a `!` after the type: `feat!: require Blender 4.5 LTS or newer`. The subject goes under Breaking Changes in the changelog, so it must say what users need to know.

**Releases:**

- Never edit version numbers by hand. `release.py` stamps the manifest, `METADATA` and each crate's `Cargo.toml` and `Cargo.lock`, and adds the changelog section.
- `CHANGELOG.md` ships inside the extension. Reword the generated section during the release review if it doesn't read well, but don't add commit hashes, links or author names.
- Prereleases are built in CI and are never added to the changelog. `release.py` ignores their `vX.Y.Z-revN` tags, so the next stable section covers everything since the last stable release.
- A release of `ext_tooling` also moves its major version tag (`v1`), which every repository's `ci.yml` calls.

**CI:**

- Every push to `main` and every pull request runs `check.py` on Linux, building only the Linux native module. A newer push to a pull request cancels the run for its older commit.
- Each native module is loaded on the runner that built it, and its `version()` is called, so a binary that does not link or initialize is never published. The `macos-x64` binary is cross-compiled on an Apple Silicon runner, whose Python cannot load it, so it is only built.
- The checks run with a read-only token. The release is published by a separate job that checks out nothing and runs no code from the repository or its packages.
- Opening or editing a pull request checks that its title is a conventional commit, since the title becomes the commit message when it is squash merged.
- Pushing a `vX.Y.Z` tag builds every platform in `ext.toml`, runs the checks, packages and validates the zips, and publishes the GitHub release with that version's changelog section as its notes. Each zip with a native module holds `THIRD_PARTY_LICENSES.txt`, the licenses of the crates linked into its binary, which cargo-about writes. A crate under a license that `configs/rust/about.toml` does not accept stops the package. A stable extension release is packaged with `--formal-release`, which marks it in `METADATA` so its usage stats go to the production service. Every other build sends them to staging. The release also carries `allowlist.json`, then triggers the extension repository's rebuild and the usage stats service's deploy. A theme has no `METADATA` and registers nothing, so its release only triggers the extension repository's rebuild.
- A prerelease is started by hand: run the CI workflow with a version and a rev number. It publishes `vX.Y.Z-revN` as a GitHub prerelease, never to the extension repository. An extension's prerelease also carries `allowlist.json`, and triggers the usage stats service's staging deploy.
- Every action a workflow uses is pinned to a full commit SHA, with its version in a comment, because a tag can be moved to other code. Pin a release that is at least 7 days old.


## READMEs and Agent Files

- **README.** Every repository's `README.md` is written by hand from `tooling/templates/README.md.template`. It keeps the template's sections, in the template's order, with its headings. The template's comments say what each section covers, and which sections only extensions have.
- **`AGENTS.md`** covers only what is specific to its repository: its architecture, its rules, and how to build and test it. Anything true of every repository belongs here instead.
  - It names `tooling/agents/conventions.md` in plain text, for agents that don't follow imports, and imports it with `@tooling/agents/conventions.md`.
- **`CLAUDE.md`** holds one line, `@AGENTS.md`, so that Claude Code reads `AGENTS.md` and, through it, these conventions.
- Keep the README, `AGENTS.md` and these conventions in step with the code. When a change makes one of them wrong, fix it in the same change.


## What Stays Out of the Repository

- Internal working files: plans, task notes, spikes, scratch scripts and dumps.
- Local paths, machine-specific setup and personal working preferences. Put these in an untracked `CLAUDE.local.md`, or keep them outside the repository.
- Build output: `dist/`, wheels, extracted `_native-*` binaries, and `.venv/`.

Once a repository is public its whole history is public, so nothing in this list should ever be committed, even briefly.
