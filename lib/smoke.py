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


import json

from pathlib import Path
from dataclasses import dataclass

from .blender_profile import Profile, ProfileError, installed, module_name, run_blender


SCRIPT = Path(__file__).with_name("smoke_blender.py")
THEME_SCRIPT = Path(__file__).with_name("smoke_theme_blender.py")


class SmokeError(Exception):
    pass


@dataclass(frozen=True)
class SmokeResult:
    blender: str
    preferences: int
    problems: tuple[str, ...]


def smoke_test(blender: str, archive: Path, extension_id: str) -> SmokeResult:
    try:
        with installed(blender, archive) as profile:
            return _run_sessions(blender, profile, module_name(extension_id))
    except ProfileError as error:
        raise SmokeError(str(error)) from error


def _run_sessions(blender: str, profile: Profile, module: str) -> SmokeResult:
    state = profile.folder / "smoke"
    state.mkdir()
    problems: list[str] = []
    result: dict[str, object] = {}

    for mode in ("change", "verify"):
        # The second session reads preferences only from the extension's own
        # file, so Blender's preferences file is removed before each session.
        (profile.folder / "config" / "userpref.blend").unlink(missing_ok=True)
        arguments = ["--background", "--factory-startup", "--python-exit-code", "1", "--python", str(SCRIPT)]
        output = run_blender(blender, [*arguments, "--", mode, module, str(state)], profile)
        result_path = state / f"{mode}.json"

        if not result_path.is_file():
            raise SmokeError(f"The smoke test didn't finish in {blender}:\n{output}")

        result = json.loads(result_path.read_text(encoding="utf-8"))
        problems.extend(str(problem) for problem in _list(result["problems"]))

        if problems:
            break

    preferences = result.get("preferences")

    return SmokeResult(str(result["blender"]), preferences if isinstance(preferences, int) else 0, tuple(problems))


def _list(value: object) -> list[object]:
    return list(value) if isinstance(value, list) else []


def theme_smoke_test(blender: str, archive: Path, extension_id: str) -> SmokeResult:
    try:
        with installed(blender, archive) as profile:
            result_path = profile.folder / "smoke.json"
            arguments = ["--background", "--factory-startup", "--python-exit-code", "1", "--python", str(THEME_SCRIPT)]
            output = run_blender(blender, [*arguments, "--", extension_id, str(result_path)], profile)

            if not result_path.is_file():
                raise SmokeError(f"The smoke test didn't finish in {blender}:\n{output}")

            result = json.loads(result_path.read_text(encoding="utf-8"))
    except ProfileError as error:
        raise SmokeError(str(error)) from error

    return SmokeResult(str(result["blender"]), 0, tuple(str(problem) for problem in _list(result["problems"])))
