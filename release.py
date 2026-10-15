# ████████╗ ██████╗  ██████╗ ██╗     ██╗███╗   ██╗ ██████╗
# ╚══██╔══╝██╔═══██╗██╔═══██╗██║     ██║████╗  ██║██╔════╝
#    ██║   ██║   ██║██║   ██║██║     ██║██╔██╗ ██║██║  ███╗
#    ██║   ██║   ██║██║   ██║██║     ██║██║╚██╗██║██║   ██║
#    ██║   ╚██████╔╝╚██████╔╝███████╗██║██║ ╚████║╚██████╔╝
#    ╚═╝    ╚═════╝  ╚═════╝ ╚══════╝╚═╝╚═╝  ╚═══╝ ╚═════╝
# Extension Tooling: Shared formatting, checks and release tooling for Huge Menace's Blender extensions
# Copyright (C) 2026 Tristan S. & Ian J. (Huge Menace)
# ~~~


import sys
import argparse
import datetime
import subprocess

from pathlib import Path
from dataclasses import dataclass
from lib.changelog import bump_for, section, with_section
from lib.project import Project, ProjectError, load_project
from lib.commits import Commit, parse_subject, subjects_since, latest_stable_tag
from lib.versions import (
    Version, VersionError, stamp_cargo, parse_version, stamp_manifest, stamp_metadata, stamp_cargo_lock,
    cargo_package_name,
)


BUMPS = ("patch", "minor", "major")


class ReleaseError(Exception):
    pass


@dataclass(frozen=True)
class Edit:
    path: Path
    original: str | None
    updated: str


@dataclass(frozen=True)
class Plan:
    previous_tag: str | None
    version: Version
    section: str
    edits: tuple[Edit, ...]
    unconventional: tuple[str, ...]


def plan_release(project: Project, requested: str | None, today: datetime.date) -> Plan:
    tag = latest_stable_tag(project.root)
    subjects = subjects_since(project.root, tag)

    if not subjects:
        raise ReleaseError(f"Nothing has been committed since {tag}")

    parsed = [(subject, parse_subject(subject)) for subject in subjects]
    commits = [commit for _, commit in parsed if commit is not None]
    unconventional = tuple(subject for subject, commit in parsed if commit is None)
    current = parse_version(tag) if tag else _source_version(project)
    version = _next_version(current, requested, commits)

    if tag is not None and version <= current:
        raise ReleaseError(f"{version} isn't newer than {tag}")

    new_section = section(version, today, commits)

    return Plan(tag, version, new_section, tuple(_edits(project, version, new_section)), unconventional)


def check_preconditions(project: Project, skip_checks: bool) -> None:
    if _git(project.root, "status", "--porcelain", "--untracked-files=no").strip():
        raise ReleaseError("The working tree has uncommitted changes")

    for submodule in _submodule_paths(project.root):
        result = subprocess.run(
            ["git", "describe", "--exact-match", "--tags", "HEAD"],
            cwd=project.root / submodule,
            capture_output=True,
            text=True,
        )

        if result.returncode != 0:
            raise ReleaseError(f"Submodule {submodule} isn't on a tagged commit")

    if skip_checks:
        return

    check = project.tooling / "check.py"

    if not check.is_file():
        raise ReleaseError("check.py doesn't exist yet; pass --skip-checks")

    if subprocess.run([sys.executable, str(check)], cwd=project.root).returncode != 0:
        raise ReleaseError("check.py failed")


def apply(plan: Plan) -> None:
    for edit in plan.edits:
        _write(edit.path, edit.updated)


def undo(plan: Plan) -> None:
    for edit in plan.edits:
        if edit.original is None:
            edit.path.unlink(missing_ok=True)
        else:
            _write(edit.path, edit.original)


def commit_and_tag(project: Project, plan: Plan, push: bool) -> None:
    tag = f"v{plan.version}"
    _git(project.root, "add", "--", *(str(edit.path) for edit in plan.edits))
    _git(project.root, "commit", "--quiet", "--message", f"chore(release): {plan.version}")
    _git(project.root, "tag", "--annotate", tag, "--message", str(plan.version))

    if push:
        _git(project.root, "push", "--atomic", "origin", "HEAD", tag)


def _next_version(current: Version, requested: str | None, commits: list[Commit]) -> Version:
    if requested is None or requested in BUMPS:
        return current.bumped(requested or bump_for(commits))

    return parse_version(requested)


def _source_version(project: Project) -> Version:
    manifest = project.root / "blender_manifest.toml"

    if not manifest.is_file():
        return Version(0, 0, 0)

    for line in _read(manifest).splitlines():
        if line.startswith("version"):
            return parse_version(line.split("=", 1)[1].strip().strip('"'))

    raise ReleaseError("blender_manifest.toml has no version")


def _edits(project: Project, version: Version, new_section: str) -> list[Edit]:
    edits: list[Edit] = []
    manifest = project.root / "blender_manifest.toml"

    if manifest.is_file():
        edits.append(_edit(manifest, stamp_manifest(_read(manifest), version)))
        init = project.root / "__init__.py"
        edits.append(_edit(init, stamp_metadata(_read(init), version)))

    for crate in project.crates:
        cargo = project.root / crate / "Cargo.toml"
        lock = project.root / crate / "Cargo.lock"
        cargo_text = _read(cargo)
        edits.append(_edit(cargo, stamp_cargo(cargo_text, version)))

        if lock.is_file():
            edits.append(_edit(lock, stamp_cargo_lock(_read(lock), cargo_package_name(cargo_text), version)))

    changelog = project.root / "CHANGELOG.md"
    original = _read(changelog) if changelog.is_file() else None
    edits.append(Edit(changelog, original, with_section(original or "", new_section)))

    return edits


def _edit(path: Path, updated: str) -> Edit:
    return Edit(path, _read(path), updated)


def _submodule_paths(root: Path) -> list[str]:
    if not (root / ".gitmodules").is_file():
        return []

    output = _git(root, "config", "--file", ".gitmodules", "--get-regexp", r"\.path$")

    return [line.split(" ", 1)[1] for line in output.splitlines() if line]


def _read(path: Path) -> str:
    with path.open(encoding="utf-8", newline="") as file:
        return file.read()


def _write(path: Path, text: str) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        file.write(text)


def _git(root: Path, *arguments: str) -> str:
    return subprocess.run(["git", *arguments], cwd=root, check=True, capture_output=True, text=True).stdout


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Stamp the version, update the changelog, then commit and tag.")
    parser.add_argument("version", nargs="?", help="patch, minor, major or X.Y.Z. Defaults to what the commits need.")
    parser.add_argument("--dry-run", action="store_true", help="Show the release without changing anything.")
    parser.add_argument("--yes", action="store_true", help="Commit and tag without pausing for review.")
    parser.add_argument("--push", action="store_true", help="Push the release commit and tag.")
    parser.add_argument("--skip-checks", action="store_true", help="Don't run check.py first.")

    return parser.parse_args()


def _review(project: Project, plan: Plan) -> bool:
    for edit in plan.edits:
        print(f"Updated {edit.path.relative_to(project.root).as_posix()}")

    print("\nEdit CHANGELOG.md now if the section needs rewording.")

    try:
        input(f"Press Enter to commit and tag v{plan.version}, or Ctrl+C to undo everything. ")
    except (KeyboardInterrupt, EOFError):
        print()

        return False

    return True


def main() -> int:
    arguments = _parse_arguments()

    try:
        project = load_project()
        check_preconditions(project, arguments.skip_checks or arguments.dry_run)
        plan = plan_release(project, arguments.version, datetime.date.today())
    except (ProjectError, ReleaseError, VersionError) as error:
        print(f"release: {error}", file=sys.stderr)

        return 2

    print(f"Releasing {plan.version} (previous: {plan.previous_tag or 'none'})\n")
    print(plan.section)

    for subject in plan.unconventional:
        print(f"Left out, not a conventional commit: {subject}", file=sys.stderr)

    if arguments.dry_run:
        for edit in plan.edits:
            print(f"Would update {edit.path.relative_to(project.root).as_posix()}")

        return 0

    apply(plan)

    if not arguments.yes and not _review(project, plan):
        undo(plan)
        print("Undone; nothing was committed.")

        return 1

    commit_and_tag(project, plan, arguments.push)
    print(f"Committed and tagged v{plan.version}{' and pushed' if arguments.push else ''}.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
