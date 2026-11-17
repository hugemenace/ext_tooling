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

from .blender_profile import ProfileError, installed, module_name, run_blender


SCRIPT = Path(__file__).with_name("allowlist_blender.py")


class AllowlistError(Exception):
    pass


def allowlist_names(blender: str, archive: Path, extension_id: str) -> list[str]:
    try:
        with installed(blender, archive) as profile:
            result_path = profile.folder / "allowlist.json"
            arguments = ["--background", "--factory-startup", "--python-exit-code", "1", "--python", str(SCRIPT)]
            output = run_blender(blender, [*arguments, "--", module_name(extension_id), str(result_path)], profile)

            if not result_path.is_file():
                raise AllowlistError(f"Listing the extension's names didn't finish in {blender}:\n{output}")

            result = json.loads(result_path.read_text(encoding="utf-8"))
    except ProfileError as error:
        raise AllowlistError(str(error)) from error

    if "error" in result:
        raise AllowlistError(str(result["error"]))

    return [str(name) for name in result["names"]]


def allowlist_document(extension_id: str, version: str, names: list[str]) -> str:
    return json.dumps({"id": extension_id, "version": version, "names": names}, indent=4) + "\n"
