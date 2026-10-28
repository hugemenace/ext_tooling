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


import os
import tempfile
import subprocess

from pathlib import Path
from dataclasses import dataclass
from collections.abc import Generator
from contextlib import contextmanager


REPOSITORY = "user_default"


class ProfileError(Exception):
    pass


@dataclass(frozen=True)
class Profile:
    folder: Path
    environment: dict[str, str]


def module_name(extension_id: str) -> str:
    return f"bl_ext.{REPOSITORY}.{extension_id}"


@contextmanager
def installed(blender: str, archive: Path) -> Generator[Profile]:
    with tempfile.TemporaryDirectory() as directory:
        profile = Profile(Path(directory), {**os.environ, "BLENDER_USER_RESOURCES": directory})
        install = ["--factory-startup", "--command", "extension", "install-file", "--repo", REPOSITORY, str(archive)]
        run_blender(blender, install, profile)

        yield profile


def run_blender(blender: str, arguments: list[str], profile: Profile) -> str:
    try:
        completed = subprocess.run(
            [blender, *arguments],
            env=profile.environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError as error:
        raise ProfileError(f"Couldn't run {blender}: {error}") from error

    output = (completed.stdout + completed.stderr).rstrip()

    if completed.returncode != 0:
        raise ProfileError(f"{blender} {' '.join(arguments)} failed:\n{output}")

    return output
