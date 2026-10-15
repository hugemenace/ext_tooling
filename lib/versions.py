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

from dataclasses import dataclass


VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
MANIFEST_VERSION = re.compile(r'^(version\s*=\s*)"([^"]*)"', re.MULTILINE)
METADATA_VERSION = re.compile(r'(^METADATA\b.*?"version":\s*)\(([^)]*)\)', re.MULTILINE | re.DOTALL)
CARGO_PACKAGE = re.compile(r"^\[package\]\n(?:[^\[\n].*\n?|\n)*", re.MULTILINE)
CARGO_NAME = re.compile(r'^name\s*=\s*"([^"]+)"', re.MULTILINE)


class VersionError(Exception):
    pass


@dataclass(frozen=True, order=True)
class Version:
    major: int
    minor: int
    patch: int

    def __str__(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"

    def bumped(self, part: str) -> "Version":
        if part == "major":
            return Version(self.major + 1, 0, 0)

        if part == "minor":
            return Version(self.major, self.minor + 1, 0)

        return Version(self.major, self.minor, self.patch + 1)


def parse_version(text: str) -> Version:
    match = VERSION.match(text.removeprefix("v"))

    if match is None:
        raise VersionError(f"'{text}' isn't a version like 1.2.3")

    return Version(*(int(part) for part in match.groups()))


def manifest_version(text: str) -> Version:
    return parse_version(_read(MANIFEST_VERSION, text, "blender_manifest.toml has no version"))


def metadata_version(text: str) -> Version:
    parts = _read(METADATA_VERSION, text, "__init__.py has no METADATA version")

    return parse_version(".".join(part.strip() for part in parts.split(",")))


def cargo_version(text: str) -> Version:
    return parse_version(_read(MANIFEST_VERSION, _cargo_package(text).group(0), "[package] has no version"))


def cargo_lock_version(text: str, name: str) -> Version:
    return parse_version(_read(_cargo_lock_entry(name), text, f"Cargo.lock has no entry for {name}"))


def stamp_manifest(text: str, version: Version) -> str:
    return _substitute(MANIFEST_VERSION, text, rf'\g<1>"{version}"', "blender_manifest.toml has no version")


def stamp_metadata(text: str, version: Version) -> str:
    replacement = rf"\g<1>({version.major}, {version.minor}, {version.patch})"

    return _substitute(METADATA_VERSION, text, replacement, "__init__.py has no METADATA version")


def stamp_cargo(text: str, version: Version) -> str:
    match = _cargo_package(text)
    package = _substitute(MANIFEST_VERSION, match.group(0), rf'\g<1>"{version}"', "[package] has no version")

    return text[:match.start()] + package + text[match.end():]


def cargo_package_name(text: str) -> str:
    return _read(CARGO_NAME, _cargo_package(text).group(0), "Cargo.toml's [package] table has no name", group=1)


def stamp_cargo_lock(text: str, name: str, version: Version) -> str:
    return _substitute(_cargo_lock_entry(name), text, rf'\g<1>"{version}"', f"Cargo.lock has no entry for {name}")


def _cargo_package(text: str) -> re.Match[str]:
    match = CARGO_PACKAGE.search(text)

    if match is None:
        raise VersionError("Cargo.toml has no [package] table")

    return match


def _cargo_lock_entry(name: str) -> re.Pattern[str]:
    return re.compile(rf'(^\[\[package\]\]\nname = "{re.escape(name)}"\nversion = )"([^"]*)"', re.MULTILINE)


def _read(pattern: re.Pattern[str], text: str, missing: str, group: int = 2) -> str:
    match = pattern.search(text)

    if match is None:
        raise VersionError(missing)

    return match.group(group)


def _substitute(pattern: re.Pattern[str], text: str, replacement: str, missing: str) -> str:
    result, count = pattern.subn(replacement, text, count=1)

    if count == 0:
        raise VersionError(missing)

    return result
