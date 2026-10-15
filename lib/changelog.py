# ████████╗ ██████╗  ██████╗ ██╗     ██╗███╗   ██╗ ██████╗
# ╚══██╔══╝██╔═══██╗██╔═══██╗██║     ██║████╗  ██║██╔════╝
#    ██║   ██║   ██║██║   ██║██║     ██║██╔██╗ ██║██║  ███╗
#    ██║   ██║   ██║██║   ██║██║     ██║██║╚██╗██║██║   ██║
#    ██║   ╚██████╔╝╚██████╔╝███████╗██║██║ ╚████║╚██████╔╝
#    ╚═╝    ╚═════╝  ╚═════╝ ╚══════╝╚═╝╚═╝  ╚═══╝ ╚═════╝
# Extension Tooling: Shared formatting, checks and release tooling for Huge Menace's Blender extensions
# Copyright (C) 2026 Tristan S. & Ian J. (Huge Menace)
# ~~~


import re
import datetime

from .commits import Commit
from .versions import Version, parse_version


HEADING = "# Changelog\n"
SECTIONS = (("Breaking Changes", None), ("Features", "feat"), ("Bug Fixes", "fix"), ("Performance", "perf"))
EMPTY = "Maintenance release."
SECTION_VERSION = re.compile(r"^##+ \[?v?(?P<version>\d+\.\d+\.\d+)", re.MULTILINE)


def section(version: Version, date: datetime.date, commits: list[Commit]) -> str:
    heading = f"## {version} — {date.isoformat()}"
    body: list[str] = []

    for title, commit_type in SECTIONS:
        entries = [commit.changelog_line for commit in commits if _belongs(commit, commit_type)]

        if entries:
            body.extend(["", f"### {title}", "", *(f"- {entry}" for entry in entries)])

    return "\n".join([heading, *(body or ["", EMPTY])]) + "\n"


def with_section(changelog: str, new_section: str) -> str:
    body = changelog.removeprefix(HEADING).lstrip("\n")

    return HEADING + "\n" + new_section + ("\n" + body if body else "")


def latest_version(changelog: str) -> Version | None:
    match = SECTION_VERSION.search(changelog)

    return parse_version(match.group("version")) if match else None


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
