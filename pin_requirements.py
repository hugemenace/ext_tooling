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
import datetime
import urllib.error
import urllib.request

from pathlib import Path
from dataclasses import dataclass
from lib.exit_codes import SUCCESS, FAILURE, USAGE_ERROR


REQUIREMENTS = Path(__file__).resolve().parent / "requirements-dev.txt"

# Most compromised releases are found and removed within a few days, so a
# version is only pinned once every one of its wheels is at least this old.
MINIMUM_AGE = datetime.timedelta(days=7)

HEADER = (
    "# Written by pin_requirements.py. To change a version, edit it here and run\n"
    "# the script, which writes the hashes of every wheel that version has on PyPI.\n"
)

REQUIREMENT_PATTERN = re.compile(r"(?P<name>[A-Za-z0-9._-]+)==(?P<version>[^\s;]+)\s*(?:;\s*(?P<marker>.+?))?")
HASH_PATTERN = re.compile(r"--hash=sha256:(?P<digest>[0-9a-f]{64})")

USER_AGENT = "hugemenace-ext-tooling"


class PinError(Exception):
    pass


@dataclass(frozen=True)
class Requirement:
    name: str
    version: str
    marker: str | None
    hashes: tuple[str, ...]


def parse_requirements(text: str) -> list[Requirement]:
    requirements: list[Requirement] = []
    logical = re.sub(r"\\\n", " ", text)

    for line in logical.splitlines():
        line = line.strip()

        if not line or line.startswith("#"):
            continue

        specifier = HASH_PATTERN.sub("", line).strip()
        match = REQUIREMENT_PATTERN.fullmatch(specifier)

        if match is None:
            raise PinError(f"'{specifier}' is not pinned as name==version")

        hashes = tuple(match.group("digest") for match in HASH_PATTERN.finditer(line))
        requirements.append(Requirement(match.group("name"), match.group("version"), match.group("marker"), hashes))

    return requirements


def render_requirements(requirements: list[Requirement]) -> str:
    entries: list[str] = []

    for requirement in requirements:
        marker = f" ; {requirement.marker}" if requirement.marker else ""
        lines = [f"{requirement.name}=={requirement.version}{marker}"]
        lines += [f"    --hash=sha256:{digest}" for digest in requirement.hashes]
        entries.append(" \\\n".join(lines) + "\n")

    return HEADER + "".join(entries)


def release_url(requirement: Requirement) -> str:
    return f"https://pypi.org/pypi/{requirement.name}/{requirement.version}/json"


def wheel_hashes(release: dict[str, object], requirement: Requirement, now: datetime.datetime) -> tuple[str, ...]:
    files = release.get("urls")
    wheels = [file for file in files if isinstance(file, dict)] if isinstance(files, list) else []
    wheels = [file for file in wheels if file.get("packagetype") == "bdist_wheel"]
    pinned = f"{requirement.name}=={requirement.version}"

    if not wheels:
        raise PinError(f"{pinned} has no wheels on PyPI")

    hashes: list[str] = []

    for wheel in wheels:
        uploaded = datetime.datetime.fromisoformat(str(wheel.get("upload_time_iso_8601")))

        if now - uploaded < MINIMUM_AGE:
            raise PinError(f"{pinned} has a wheel uploaded on {uploaded:%Y-%m-%d}, less than 7 days ago")

        digests = wheel.get("digests")
        digest = digests.get("sha256") if isinstance(digests, dict) else None

        if not isinstance(digest, str):
            raise PinError(f"PyPI publishes no SHA-256 digest for {wheel.get('filename')}")

        hashes.append(digest)

    return tuple(sorted(hashes))


def pin(requirement: Requirement, now: datetime.datetime) -> Requirement:
    request = urllib.request.Request(release_url(requirement), headers={"User-Agent": USER_AGENT})

    with urllib.request.urlopen(request) as response:
        release = json.load(response)

    return Requirement(
        requirement.name, requirement.version, requirement.marker, wheel_hashes(release, requirement, now),
    )


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Write the hashes of every wheel of each version requirements-dev.txt pins, from PyPI.",
    )

    return parser.parse_args()


def main() -> int:
    _parse_arguments()

    try:
        requirements = parse_requirements(REQUIREMENTS.read_text("utf-8"))
    except PinError as error:
        print(f"pin_requirements: {error}", file=sys.stderr)

        return USAGE_ERROR

    now = datetime.datetime.now(datetime.timezone.utc)

    try:
        pinned = [pin(requirement, now) for requirement in requirements]
    except (PinError, urllib.error.URLError, ValueError) as error:
        print(f"pin_requirements: {error}", file=sys.stderr)

        return FAILURE

    REQUIREMENTS.write_text(render_requirements(pinned), "utf-8", newline="")
    print(f"Pinned {len(pinned)} packages in {REQUIREMENTS.name}")

    return SUCCESS


if __name__ == "__main__":
    sys.exit(main())
