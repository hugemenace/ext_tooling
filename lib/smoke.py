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
import json
import tempfile
import subprocess

from pathlib import Path
from dataclasses import dataclass


SCRIPT = Path(__file__).with_name("smoke_blender.py")
REPOSITORY = "user_default"


class SmokeError(Exception):
    pass


@dataclass(frozen=True)
class SmokeResult:
    blender: str
    preferences: int
    problems: tuple[str, ...]


def smoke_test(blender: str, archive: Path, extension_id: str) -> SmokeResult:
    with tempfile.TemporaryDirectory() as directory:
        profile = Path(directory)
        state = profile / "smoke"
        state.mkdir()
        environment = {**os.environ, "BLENDER_USER_RESOURCES": str(profile)}
        module = f"bl_ext.{REPOSITORY}.{extension_id}"
        install = ["--factory-startup", "--command", "extension", "install-file", "--repo", REPOSITORY, str(archive)]
        _run_blender(blender, install, environment)
        problems: list[str] = []
        result: dict[str, object] = {}

        for mode in ("change", "verify"):
            # The second session reads preferences only from the add-on's own
            # file, so Blender's preferences file is removed before each session.
            (profile / "config" / "userpref.blend").unlink(missing_ok=True)
            arguments = ["--background", "--factory-startup", "--python-exit-code", "1", "--python", str(SCRIPT)]
            output = _run_blender(blender, [*arguments, "--", mode, module, str(state)], environment)
            result_path = state / f"{mode}.json"

            if not result_path.is_file():
                raise SmokeError(f"The smoke test didn't finish in {blender}:\n{output}")

            result = json.loads(result_path.read_text(encoding="utf-8"))
            problems.extend(str(problem) for problem in _list(result["problems"]))

            if problems:
                break

        preferences = result.get("preferences")

        return SmokeResult(str(result["blender"]), preferences if isinstance(preferences, int) else 0, tuple(problems))


def _run_blender(blender: str, arguments: list[str], environment: dict[str, str]) -> str:
    try:
        completed = subprocess.run(
            [blender, *arguments], env=environment, capture_output=True, text=True, encoding="utf-8", errors="replace"
        )
    except OSError as error:
        raise SmokeError(f"Couldn't run {blender}: {error}") from error

    output = (completed.stdout + completed.stderr).rstrip()

    if completed.returncode != 0:
        raise SmokeError(f"{blender} {' '.join(arguments)} failed:\n{output}")

    return output


def _list(value: object) -> list[object]:
    return list(value) if isinstance(value, list) else []
