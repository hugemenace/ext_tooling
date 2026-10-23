# ████████╗ ██████╗  ██████╗ ██╗     ██╗███╗   ██╗ ██████╗
# ╚══██╔══╝██╔═══██╗██╔═══██╗██║     ██║████╗  ██║██╔════╝
#    ██║   ██║   ██║██║   ██║██║     ██║██╔██╗ ██║██║  ███╗
#    ██║   ██║   ██║██║   ██║██║     ██║██║╚██╗██║██║   ██║
#    ██║   ╚██████╔╝╚██████╔╝███████╗██║██║ ╚████║╚██████╔╝
#    ╚═╝    ╚═════╝  ╚═════╝ ╚══════╝╚═╝╚═╝  ╚═══╝ ╚═════╝
# Extension Tooling: Shared formatting, checks and release tooling for Huge Menace's Blender extensions
# Copyright (C) 2026 Tristan S. & Ian J. (Huge Menace)
# ~~~


import os
import sys
import tomllib

from pathlib import Path
from typing import TypeVar
from dataclasses import dataclass


CONFIG_NAME = "ext.toml"
MANIFEST_NAME = "blender_manifest.toml"
TOOLING_DIRECTORY = Path(__file__).resolve().parent.parent

T = TypeVar("T")


class ProjectError(Exception):
    pass


@dataclass(frozen=True)
class Project:
    root: Path
    tooling: Path
    name: str
    tagline: str
    year: int
    banner: str
    crates: tuple[str, ...]
    extension_id: str | None = None
    platforms: tuple[str, ...] = ()
    include: tuple[str, ...] = ()
    pre_build: str | None = None
    blender_tests: bool = False
    slangc: str | None = None
    override: tuple[str, ...] = ()

    @property
    def is_tooling(self) -> bool:
        return self.root == self.tooling

    @property
    def needs_blender(self) -> bool:
        return self.extension_id is not None or self.is_tooling or self.blender_tests

    @property
    def tooling_path(self) -> str:
        return Path(os.path.relpath(self.tooling, self.root)).as_posix()

    def venv_executable(self, name: str) -> Path:
        if sys.platform == "win32":
            return self.root / ".venv" / "Scripts" / f"{name}.exe"

        return self.root / ".venv" / "bin" / name


def find_root(start: Path) -> Path:
    for directory in (start, *start.parents):
        if (directory / CONFIG_NAME).is_file():
            return directory

    raise ProjectError(f"No {CONFIG_NAME} found in {start} or any parent directory")


def load_project(start: Path | None = None) -> Project:
    root = find_root((start or Path.cwd()).resolve())
    config = _read_toml(root / CONFIG_NAME)
    manifest_path = root / MANIFEST_NAME
    manifest = _read_toml(manifest_path) if manifest_path.is_file() else None
    name = _identity_field("name", config, manifest)
    tagline = _identity_field("tagline", config, manifest)

    return Project(
        root=root,
        tooling=TOOLING_DIRECTORY,
        name=name,
        tagline=tagline,
        year=_required(config, "year", int),
        banner=_required(config, "banner", str),
        crates=_string_tuple(config, "crates"),
        extension_id=_required(manifest, "id", str) if manifest is not None else None,
        platforms=_string_tuple(config, "platforms"),
        include=_string_tuple(config, "include"),
        pre_build=_optional(config, "pre_build", str, None),
        blender_tests=_optional(config, "blender_tests", bool, False),
        slangc=_optional(config, "slangc", str, None),
        override=_string_tuple(config, "override"),
    )


def _read_toml(path: Path) -> dict[str, object]:
    try:
        with path.open("rb") as file:
            return tomllib.load(file)
    except tomllib.TOMLDecodeError as error:
        raise ProjectError(f"{path}: {error}") from error


def _identity_field(key: str, config: dict[str, object], manifest: dict[str, object] | None) -> str:
    if manifest is None:
        return _required(config, key, str)

    if key in config:
        raise ProjectError(f"{CONFIG_NAME} sets '{key}', which comes from {MANIFEST_NAME} in an extension")

    return _required(manifest, key, str)


def _required(table: dict[str, object], key: str, kind: type[T]) -> T:
    if key not in table:
        raise ProjectError(f"Missing required key '{key}'")

    return _typed(table, key, kind)


def _optional(table: dict[str, object], key: str, kind: type[T], default: T) -> T:
    if key not in table:
        return default

    return _typed(table, key, kind)


def _typed(table: dict[str, object], key: str, kind: type[T]) -> T:
    value = table[key]

    if not isinstance(value, kind):
        raise ProjectError(f"'{key}' must be a {kind.__name__}, not {type(value).__name__}")

    return value


def _string_tuple(table: dict[str, object], key: str) -> tuple[str, ...]:
    values: list[object] = _optional(table, key, list, [])

    if not all(isinstance(value, str) for value in values):
        raise ProjectError(f"'{key}' must be a list of strings")

    return tuple(str(value) for value in values)


def submodule_paths(root: Path) -> list[str]:
    gitmodules = root / ".gitmodules"

    if not gitmodules.is_file():
        return []

    paths: list[str] = []

    for line in gitmodules.read_text(encoding="utf-8").splitlines():
        key, _, value = line.strip().partition("=")

        if key.strip() == "path":
            paths.append(value.strip())

    return paths
