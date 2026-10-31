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


import sys
import argparse
import datetime
import subprocess

from pathlib import Path
from dataclasses import dataclass
from lib.exit_codes import SUCCESS, FAILURE, USAGE_ERROR
from lib.project import Project, ProjectError, load_project, submodule_paths
from lib.changelog import notes, bump_for, section, with_section, released_notes
from lib.commits import Commit, parse_subject, subjects_since, latest_stable_tag
from lib.versions import (
    Version, VersionError, stamp_cargo, parse_version, stamp_manifest, stamp_metadata, manifest_version,
    stamp_cargo_lock, cargo_package_name,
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

    @property
    def tag(self) -> str:
        return f"v{self.version}"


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


def release_notes(project: Project, requested: str, today: datetime.date) -> str:
    changelog = project.root / "CHANGELOG.md"
    released = released_notes(_read(changelog), parse_version(requested)) if changelog.is_file() else None

    if released is not None:
        return released

    return notes(plan_release(project, requested, today).section)


def check_preconditions(project: Project, plan: Plan, skip_checks: bool, push: bool) -> None:
    if _git(project.root, "tag", "--list", plan.tag).strip():
        raise ReleaseError(f"{plan.tag} already exists")

    if push and _git(project.root, "ls-remote", "--tags", "origin", f"refs/tags/{plan.tag}").strip():
        raise ReleaseError(f"{plan.tag} already exists on origin")

    if _git(project.root, "status", "--porcelain", "--untracked-files=no").strip():
        raise ReleaseError("The working tree has uncommitted changes")

    for submodule in submodule_paths(project.root):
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

    if subprocess.run([sys.executable, str(project.tooling / "check.py")], cwd=project.root).returncode != 0:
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


def commit_and_tag(project: Project, plan: Plan, push: bool) -> list[str]:
    paths = [str(edit.path) for edit in plan.edits]

    try:
        _git(project.root, "add", "--", *paths)
        _git(project.root, "commit", "--quiet", "--message", f"chore(release): {plan.version}")
    except ReleaseError as error:
        _git(project.root, "reset", "--quiet", "--", *paths)
        undo(plan)

        raise ReleaseError(f"Couldn't commit, so the release was undone:\n{error}") from error

    tags = [plan.tag]
    refs = ["HEAD", plan.tag]

    try:
        _git(project.root, "tag", "--annotate", plan.tag, "--message", str(plan.version))

        # Other repositories call the shared workflows at the major version's tag,
        # such as `v1`, so a tooling release moves that tag to the new commit.
        if project.is_tooling:
            major_tag = f"v{plan.version.major}"
            _git(project.root, "tag", "--force", major_tag)
            tags.append(major_tag)
            refs.append(f"+refs/tags/{major_tag}")
    except ReleaseError as error:
        raise ReleaseError(f"Committed {plan.version}, but couldn't tag it:\n{error}") from error

    if push:
        try:
            _git(project.root, "push", "--atomic", "origin", *refs)
        except ReleaseError as error:
            raise ReleaseError(
                f"Committed and tagged {' and '.join(tags)}, but couldn't push:\n{error}\n"
                f"Once that's fixed, push with: git push --atomic origin {' '.join(refs)}"
            ) from error

    return tags


def _next_version(current: Version, requested: str | None, commits: list[Commit]) -> Version:
    if requested is None or requested in BUMPS:
        return current.bumped(requested or bump_for(commits))

    return parse_version(requested)


def _source_version(project: Project) -> Version:
    manifest = project.root / "blender_manifest.toml"

    if not manifest.is_file():
        return Version(0, 0, 0)

    return manifest_version(_read(manifest))


def _edits(project: Project, version: Version, new_section: str) -> list[Edit]:
    edits: list[Edit] = []
    manifest = project.root / "blender_manifest.toml"

    if manifest.is_file():
        edits.append(_edit(manifest, stamp_manifest(_read(manifest), version)))

    if project.is_addon:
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


def _read(path: Path) -> str:
    with path.open(encoding="utf-8", newline="") as file:
        return file.read()


def _write(path: Path, text: str) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        file.write(text)


def _git(root: Path, *arguments: str) -> str:
    result = subprocess.run(["git", *arguments], cwd=root, capture_output=True, text=True)

    if result.returncode != 0:
        raise ReleaseError(result.stderr.strip() or f"git {arguments[0]} exited with {result.returncode}")

    return result.stdout


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Stamp the version, update the changelog, then commit and tag.")
    parser.add_argument("version", nargs="?", help="patch, minor, major or X.Y.Z. Defaults to what the commits need.")
    parser.add_argument("--dry-run", action="store_true", help="Show the release without changing anything.")
    parser.add_argument("--yes", action="store_true", help="Commit and tag without pausing for review.")
    parser.add_argument("--push", action="store_true", help="Push the release commit and tag.")
    parser.add_argument("--skip-checks", action="store_true", help="Don't run check.py first.")
    parser.add_argument(
        "--notes",
        action="store_true",
        help="Print the version's changelog section, or what it would be if unreleased, and change nothing.",
    )

    return parser.parse_args()


def _review(project: Project, plan: Plan) -> bool:
    for edit in plan.edits:
        print(f"Updated {edit.path.relative_to(project.root).as_posix()}")

    print("\nEdit CHANGELOG.md now if the section needs rewording.")

    try:
        input(f"Press Enter to commit and tag {plan.tag}, or Ctrl+C to undo everything. ")
    except (KeyboardInterrupt, EOFError):
        print()

        return False

    return True


def main() -> int:
    arguments = _parse_arguments()

    if arguments.notes and arguments.version is None:
        print("release: --notes needs a version", file=sys.stderr)

        return USAGE_ERROR

    try:
        project = load_project()

        if arguments.notes:
            print(release_notes(project, arguments.version, datetime.date.today()), end="")

            return SUCCESS

        plan = plan_release(project, arguments.version, datetime.date.today())
        check_preconditions(project, plan, arguments.skip_checks or arguments.dry_run, arguments.push)
    except (ProjectError, ReleaseError, VersionError) as error:
        print(f"release: {error}", file=sys.stderr)

        return USAGE_ERROR
    except subprocess.CalledProcessError as error:
        print(f"release: {error.stderr.strip() or error}", file=sys.stderr)

        return USAGE_ERROR

    print(f"Releasing {plan.version} (previous: {plan.previous_tag or 'none'})\n")
    print(plan.section)

    for subject in plan.unconventional:
        print(f"Left out, not a conventional commit: {subject}", file=sys.stderr)

    if arguments.dry_run:
        for edit in plan.edits:
            print(f"Would update {edit.path.relative_to(project.root).as_posix()}")

        return SUCCESS

    apply(plan)

    if not arguments.yes and not _review(project, plan):
        undo(plan)
        print("Undone; nothing was committed.")

        return FAILURE

    try:
        tags = commit_and_tag(project, plan, arguments.push)
    except ReleaseError as error:
        print(f"release: {error}", file=sys.stderr)

        return FAILURE

    print(f"Committed and tagged {' and '.join(tags)}{', and pushed' if arguments.push else ''}.")

    return SUCCESS


if __name__ == "__main__":
    sys.exit(main())
