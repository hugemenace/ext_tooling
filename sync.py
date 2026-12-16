#
#     ▗ ▐▖  ▂▏  ▃▅ ▄▇▛▀▔
#    ▕█▁█▏▟▘▓▌▗▓▀▁ █▙▅▏
#    ▟█▜▓▕█▕█▘▓▘▝▒▏█▒▃▄▖ ▂           ▁  ▂▂▃▅▆▇▛
#    ▟▌▟▌▕█▓▀ ▜▅▆▛ ▀▀▔▔ ▟▓▏  ▅▅   ▄▇█▓▀▐██▛▀▀▔
#    ▔▏▓▘▕▃   ▁▂▂▄▄ ▃  ▗█▛  ▟█▓ ▕██▀▔  ▓█▂▃▖
#   ▗▆▖  ▓█▏▗▇█▒▛▀▔▐█▙ ▟▓▏ ▟█▜█▂▟█▏    ██▀▀▔
#   ███▏▟██▏▟█▒▂▂  ▓██▌█▛▗▆███▒▛▜█▄▂▂▃▃█▙▄▄▄▄▏
#  ▗██▒▓███▏██▓▛▘ ▕█████▌▐█▀▔▐█▙ ▀▜▓▛▀▔▀▀▀▀▔▔
#  ▟█▘██▛▓█▏█▙▂▂▃▃▕██░██▏▝▘  ▕██
#  █▌ ▝▘ ██▏▜▛▛▀▀▔ ▔▔ ▐█▏
#  ▝▏    ▜█▖
#        ▝█▏
#
# Extension Tooling: Shared formatting, checks and release tooling for Huge Menace's Blender extensions
# Copyright (C) 2026 Tristan S. & Ian J. (Huge Menace)
# ~~~


import re
import sys
import json
import argparse

from pathlib import Path
from dataclasses import dataclass, replace
from lib.exit_codes import SUCCESS, FAILURE, USAGE_ERROR
from lib.project import CONFIG_NAME, Project, ProjectError, load_project, submodule_paths


TOOLING_FOLDER = "tooling"
CONFIGS_DIRECTORY = Path(__file__).resolve().parent / "configs"
TEMPLATES_DIRECTORY = Path(__file__).resolve().parent / "templates"
RUST_DIRECTORY = CONFIGS_DIRECTORY / "rust"
RUST_FILES = ("rustfmt.toml", "clippy.toml")
RUST_TOOLCHAIN = "rust-toolchain.toml"
SEEDED_FILES = ("pyrightconfig.json", "ruff.toml")
GPL_TEXT = "gpl-3.0.txt"
COMMUNITY_FILES = ("CONTRIBUTING.md", "SECURITY.md", "CODE_OF_CONDUCT.md")
WORKFLOWS = (Path(".github") / "workflows" / "ci.yml",)
VSCODE_SETTINGS = Path(".vscode") / "settings.json"
DEPENDABOT = Path(".github") / "dependabot.yml"
NPM_MANIFEST = "package.json"

# `sync.py` no longer writes these files, and deletes any copy a repository still
# has. Otherwise, a workflow that calls a removed shared workflow keeps failing.
RETIRED = (Path(".github") / "workflows" / "pr_title.yml",)

# Each kind of dependency other than the workflows' actions is added to the Dependabot config
# only where the repository has some, with the same weekly schedule and cooldown as the actions.
DEPENDABOT_ENTRY = """
    - package-ecosystem: {ecosystem}
      directories: [{directories}]
      schedule:
          interval: weekly
      cooldown:
          default-days: 7
      commit-message:
          prefix: build
      groups:
          {group}:
              patterns: ["*"]
"""
RELEASE_PROFILE = re.compile(r"^\[profile\.release\]\n(?:[^\[\n].*\n?|\n)*", re.MULTILINE)


@dataclass(frozen=True)
class Target:
    path: Path
    content: str
    seeded: bool = False


def targets(project: Project) -> list[Target]:
    synced = [
        *_copied(project),
        _vscode_settings(project),
        _dependabot(project),
        _license(project),
        *_rust(project),
        *_workflow(project),
        *_seeded(project),
    ]

    return _overridden(project, synced)


def retired(project: Project) -> list[Path]:
    # In the tooling, the workflows are the shared workflows themselves, and are not synced.
    if project.is_tooling:
        return []

    return [project.root / path for path in RETIRED if (project.root / path).is_file()]


def is_stale(target: Target) -> bool:
    if not target.path.is_file():
        return True

    return not target.seeded and read_text(target.path) != target.content


def with_release_profile(cargo: str, profile: str) -> str:
    match = RELEASE_PROFILE.search(cargo)

    if match is None:
        return cargo.rstrip("\n") + "\n\n" + profile

    block = match.group(0)
    trailing = block[len(block.rstrip("\n")):].removeprefix("\n")

    return cargo[:match.start()] + profile + trailing + cargo[match.end():]


def render(template: str, values: dict[str, str]) -> str:
    for key, value in values.items():
        template = template.replace("{" + key + "}", value)

    return template


def read_text(path: Path) -> str:
    with path.open(encoding="utf-8", newline="") as file:
        return file.read()


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8", newline="") as file:
        file.write(content)


# A closed-source repository takes no contributions, so it gets no GPL text and no contributor guides.
def _copied(project: Project) -> list[Target]:
    closed = [CONFIGS_DIRECTORY / GPL_TEXT, *(CONFIGS_DIRECTORY / ".github" / name for name in COMMUNITY_FILES)]
    skipped = {CONFIGS_DIRECTORY / VSCODE_SETTINGS, *(closed if project.proprietary else [])}
    sources = sorted(path for path in CONFIGS_DIRECTORY.rglob("*") if path.is_file())

    return [
        Target(project.root / source.relative_to(CONFIGS_DIRECTORY), read_text(source))
        for source in sources
        if RUST_DIRECTORY not in source.parents and source not in skipped
    ]


# Each crate has its own `Cargo.lock`, so each crate's folder is
# listed. A crate in a submodule is updated in its own repository.
def _dependabot(project: Project) -> Target:
    content = read_text(TEMPLATES_DIRECTORY / f"{DEPENDABOT.name}.template")
    crates = ", ".join(f'"/{crate}"' for crate in project.all_crates)

    if crates:
        content += DEPENDABOT_ENTRY.format(ecosystem="cargo", directories=crates, group="crates")

    if (project.root / NPM_MANIFEST).is_file():
        content += DEPENDABOT_ENTRY.format(ecosystem="npm", directories='"/"', group="packages")

    return Target(project.root / DEPENDABOT, content)


# rust-analyzer only looks for a Cargo.toml at the root and one folder below it, which
# misses crates such as `modules/native`, so each crate in ext.toml is linked to it by path.
def _vscode_settings(project: Project) -> Target:
    settings = json.loads(read_text(CONFIGS_DIRECTORY / VSCODE_SETTINGS))

    if project.all_crates:
        settings["rust-analyzer.linkedProjects"] = [f"{crate}/Cargo.toml" for crate in project.all_crates]

    entries = ",\n".join(f"    {json.dumps(key)}: {json.dumps(value)}" for key, value in settings.items())

    return Target(project.root / VSCODE_SETTINGS, "{\n" + entries + "\n}\n")


def _license(project: Project) -> Target:
    values = {"name": project.name, "tagline": project.tagline, "year": str(project.year)}
    template = "LICENSE.proprietary.template" if project.proprietary else "LICENSE.template"

    return Target(project.root / "LICENSE", render(read_text(TEMPLATES_DIRECTORY / template), values))


def _rust(project: Project) -> list[Target]:
    profile = read_text(RUST_DIRECTORY / "profile.toml")
    rust_targets: list[Target] = []

    for crate in project.all_crates:
        crate_directory = project.root / crate
        cargo = crate_directory / "Cargo.toml"

        if not cargo.is_file():
            raise ProjectError(f"Crate '{crate}' in ext.toml has no Cargo.toml")

        rust_targets.extend(Target(crate_directory / name, read_text(RUST_DIRECTORY / name)) for name in RUST_FILES)

        # Cargo only reads the release profile of the crate it
        # builds, never a dependency's, so a library crate has none.
        if crate not in project.library_crates:
            rust_targets.append(Target(cargo, with_release_profile(read_text(cargo), profile)))

    # rustup reads the toolchain file from the working directory and every folder above it, so the
    # copy at the root covers every crate, and also CI's `rustup` commands, which run from the root.
    if project.all_crates:
        rust_targets.append(Target(project.root / RUST_TOOLCHAIN, read_text(RUST_DIRECTORY / RUST_TOOLCHAIN)))

    return rust_targets


def _workflow(project: Project) -> list[Target]:
    # In the tooling, each workflow is the shared workflow itself, so no workflow that calls it is written.
    if project.is_tooling:
        return []

    return [
        Target(project.root / workflow, read_text(TEMPLATES_DIRECTORY / f"{workflow.name}.template"))
        for workflow in WORKFLOWS
    ]


def _seeded(project: Project) -> list[Target]:
    # Each submodule is checked in its own repository, so the checks here exclude every submodule.
    excluded = dict.fromkeys([TOOLING_FOLDER, *submodule_paths(project.root)])
    values = {"tooling": project.tooling_path, "excluded": ", ".join(f'"{path}"' for path in excluded)}

    return [
        Target(project.root / name, render(read_text(TEMPLATES_DIRECTORY / f"{name}.template"), values), seeded=True)
        for name in SEEDED_FILES
    ]


# A file the repository overrides keeps its own content, so it
# is treated like a seeded file and only written if missing.
def _overridden(project: Project, synced: list[Target]) -> list[Target]:
    relative = [target.path.relative_to(project.root).as_posix() for target in synced]
    unknown = [path for path in project.override if path not in relative]

    if unknown:
        raise ProjectError(f"'override' in {CONFIG_NAME} lists files sync.py does not write: {', '.join(unknown)}")

    return [
        replace(target, seeded=True) if path in project.override else target
        for path, target in zip(relative, synced, strict=True)
    ]


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Copy the shared configs into this repository.")
    parser.add_argument("--check", action="store_true", help="Report files that differ, and change nothing.")

    return parser.parse_args()


def main() -> int:
    arguments = _parse_arguments()

    try:
        project = load_project()
        stale = [target for target in targets(project) if is_stale(target)]
        removed = retired(project)
    except ProjectError as error:
        print(f"sync: {error}", file=sys.stderr)

        return USAGE_ERROR

    for target in stale:
        relative = target.path.relative_to(project.root).as_posix()

        if arguments.check:
            print(f"{relative}: {'out of date' if target.path.is_file() else 'missing'}")
        else:
            print(f"{'Updated' if target.path.is_file() else 'Created'} {relative}")
            write_text(target.path, target.content)

    for path in removed:
        relative = path.relative_to(project.root).as_posix()

        if arguments.check:
            print(f"{relative}: no longer synced")
        else:
            print(f"Removed {relative}")
            path.unlink()

    if arguments.check and (stale or removed):
        print(f"Run `python {project.tooling_path}/sync.py` to update them.")

        return FAILURE

    return SUCCESS


if __name__ == "__main__":
    sys.exit(main())
