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
import tomllib

from typing import Any
from pathlib import Path
from dataclasses import dataclass

from .commits import STABLE_TAG


CONFIG_NAME = "extensions.toml"
REQUIRED = ("id", "repository")
PIN = "tag"
EXTENSION_ID = re.compile(r"^[a-z][a-z0-9_]*$")
REPOSITORY = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Extension:
    id: str
    repository: str
    tag: str | None = None


# `pins` allows a `tag` that pins an extension to one release, for a repository that can withdraw a bad release.
def load_extensions(path: Path, pins: bool = False) -> list[Extension]:
    try:
        return parse_extensions(path.read_text(encoding="utf-8"), pins)
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{path.name}: {error}") from error


def parse_extensions(text: str, pins: bool = False) -> list[Extension]:
    tables: Any = tomllib.loads(text).get("extensions", [])

    if not isinstance(tables, list) or not tables:
        raise ConfigError(f"{CONFIG_NAME} lists no [[extensions]]")

    extensions = [_extension(table, index, pins) for index, table in enumerate(tables, start=1)]
    ids = [extension.id for extension in extensions]
    repeated = sorted({extension_id for extension_id in ids if ids.count(extension_id) > 1})

    if repeated:
        raise ConfigError(f"{CONFIG_NAME} lists {', '.join(repeated)} more than once")

    return extensions


def _extension(table: Any, index: int, pins: bool) -> Extension:
    if not isinstance(table, dict):
        raise ConfigError(f"Extension {index} in {CONFIG_NAME} isn't a table")

    unknown = sorted(set(table) - {*REQUIRED, *((PIN,) if pins else ())})
    missing = [key for key in REQUIRED if key not in table]
    wrong_type = sorted(key for key, value in table.items() if not isinstance(value, str))

    for problem, keys in (("unknown", unknown), ("missing", missing), ("non-string", wrong_type)):
        if keys:
            raise ConfigError(f"Extension {index} in {CONFIG_NAME} has {problem} keys: {', '.join(keys)}")

    extension = Extension(table["id"], table["repository"], table.get("tag"))

    for key, pattern in (("id", EXTENSION_ID), ("repository", REPOSITORY), ("tag", STABLE_TAG)):
        value = getattr(extension, key)

        if value is not None and not pattern.match(value):
            raise ConfigError(f"Extension {index} in {CONFIG_NAME} has an invalid {key}: '{value}'")

    return extension
