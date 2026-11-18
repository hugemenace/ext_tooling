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

from typing import Any
from pathlib import Path

from .blender_profile import ProfileError, installed, module_name, run_blender


SCRIPT = Path(__file__).with_name("docs_blender.py")


class DocsError(Exception):
    pass


def docs_reference(blender: str, archive: Path, extension_id: str) -> dict[str, Any]:
    try:
        with installed(blender, archive) as profile:
            result_path = profile.folder / "docs.json"
            arguments = ["--background", "--factory-startup", "--python-exit-code", "1", "--python", str(SCRIPT)]
            output = run_blender(blender, [*arguments, "--", module_name(extension_id), str(result_path)], profile)

            if not result_path.is_file():
                raise DocsError(f"Reading the extension's reference didn't finish in {blender}:\n{output}")

            result: dict[str, Any] = json.loads(result_path.read_text(encoding="utf-8"))
    except ProfileError as error:
        raise DocsError(str(error)) from error

    if "error" in result:
        raise DocsError(f"Reading the extension's reference failed:\n{result['error']}")

    return result


def docs_document(extension_id: str, version: str, reference: dict[str, Any]) -> str:
    return json.dumps({"id": extension_id, "version": version, **reference}, indent=4) + "\n"
