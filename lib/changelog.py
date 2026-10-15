# ████████╗ ██████╗  ██████╗ ██╗     ██╗███╗   ██╗ ██████╗
# ╚══██╔══╝██╔═══██╗██╔═══██╗██║     ██║████╗  ██║██╔════╝
#    ██║   ██║   ██║██║   ██║██║     ██║██╔██╗ ██║██║  ███╗
#    ██║   ██║   ██║██║   ██║██║     ██║██║╚██╗██║██║   ██║
#    ██║   ╚██████╔╝╚██████╔╝███████╗██║██║ ╚████║╚██████╔╝
#    ╚═╝    ╚═════╝  ╚═════╝ ╚══════╝╚═╝╚═╝  ╚═══╝ ╚═════╝
# Extension Tooling: Shared formatting, checks and release tooling for Huge Menace's Blender extensions
# Copyright (C) 2026 Tristan S. & Ian J. (Huge Menace)
# ~~~


import datetime

from .commits import Commit
from .versions import Version


HEADING = "# Changelog\n"
SECTIONS = (("Breaking Changes", None), ("Features", "feat"), ("Bug Fixes", "fix"), ("Performance", "perf"))
EMPTY = "Maintenance release."


def section(version: Version, date: datetime.date, commits: list[Commit]) -> str:
    lines = [f"## {version} — {date.isoformat()}"]

    for title, commit_type in SECTIONS:
        entries = [commit.changelog_line for commit in commits if _belongs(commit, commit_type)]

        if entries:
            lines.extend(["", f"### {title}", "", *(f"- {entry}" for entry in entries)])

    if len(lines) == 1:
        lines.extend(["", EMPTY])

    return "\n".join(lines) + "\n"


def with_section(changelog: str, new_section: str) -> str:
    body = changelog.removeprefix(HEADING).lstrip("\n")

    return HEADING + "\n" + new_section + ("\n" + body if body else "")


def bump_for(commits: list[Commit]) -> str:
    if any(commit.breaking for commit in commits):
        return "major"

    if any(commit.type == "feat" for commit in commits):
        return "minor"

    return "patch"


def _belongs(commit: Commit, commit_type: str | None) -> bool:
    if commit_type is None:
        return commit.breaking

    return not commit.breaking and commit.type == commit_type
