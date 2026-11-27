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
import subprocess

from pathlib import Path
from dataclasses import dataclass

from .versions import parse_version


TYPES = ("feat", "fix", "perf", "refactor", "chore", "test", "docs", "ci", "build", "style")
SUBJECT = re.compile(r"^(?P<type>[a-z]+)(?:\((?P<scope>[a-z0-9_./-]+)\))?(?P<breaking>!)?: (?P<subject>\S.*)$")
STABLE_TAG = re.compile(r"^v\d+\.\d+\.\d+$")
REMOTE_TIMEOUT = 15
GIT_GENERATED = ("Merge ", 'Revert "', "fixup! ", "squash! ", "amend! ")
NOT_CONVENTIONAL = f"Not a conventional commit: `type(scope): subject`, where type is one of {', '.join(TYPES)}"


@dataclass(frozen=True)
class Commit:
    type: str
    scope: str | None
    breaking: bool
    subject: str

    @property
    def changelog_line(self) -> str:
        return self.subject[:1].upper() + self.subject[1:]


def parse_subject(subject: str) -> Commit | None:
    match = SUBJECT.match(subject)

    if match is None or match.group("type") not in TYPES:
        return None

    breaking = match.group("breaking") is not None

    return Commit(match.group("type"), match.group("scope"), breaking, match.group("subject"))


def message_problem(message: str) -> str | None:
    lines = [line.rstrip() for line in message.splitlines() if not line.startswith("#")]

    while lines and not lines[-1]:
        lines.pop()

    if not lines or not lines[0]:
        return "The commit message is empty"

    if lines[0].startswith(GIT_GENERATED):
        return None

    if len(lines) > 1:
        return "A commit message is one subject line, with no body or footer"

    if parse_subject(lines[0]) is None:
        return NOT_CONVENTIONAL

    return None


# A pull request is squash merged with its title as the commit message, so
# a title gets none of the exceptions for the messages git writes itself.
def title_problem(title: str) -> str | None:
    if parse_subject(title.strip()) is None:
        return NOT_CONVENTIONAL

    return None


def latest_stable_tag(root: Path) -> str | None:
    head = subprocess.run(["git", "rev-parse", "--verify", "--quiet", "HEAD"], cwd=root, capture_output=True)

    if head.returncode != 0:
        return None

    tags = _git(root, "tag", "--list", "v*", "--merged", "HEAD").split()
    stable = [tag for tag in tags if STABLE_TAG.match(tag)]

    if not stable:
        return None

    return max(stable, key=parse_version)


# Each repository fetches only the tag it moves a submodule to, so the latest release is read from the
# remote. Without a connection, or without the right to read a private remote, there is no answer.
def remote_stable_tags(root: Path) -> list[str] | None:
    command = ["git", "ls-remote", "--tags", "--refs", "origin", "v*"]

    try:
        result = subprocess.run(
            command, cwd=root, capture_output=True, text=True, encoding="utf-8", timeout=REMOTE_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        return None

    if result.returncode != 0:
        return None

    tags = [line.rpartition("refs/tags/")[2] for line in result.stdout.splitlines()]

    return [tag for tag in tags if STABLE_TAG.match(tag)]


def subjects_since(root: Path, tag: str | None) -> list[str]:
    revisions = f"{tag}..HEAD" if tag else "HEAD"
    output = _git(root, "log", "--no-merges", "--reverse", "--format=%s", revisions)

    return [line for line in output.splitlines() if line]


def _git(root: Path, *arguments: str) -> str:
    return subprocess.run(
        ["git", *arguments], cwd=root, check=True, capture_output=True, text=True, encoding="utf-8",
    ).stdout
