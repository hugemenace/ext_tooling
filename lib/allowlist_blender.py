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


import bpy
import sys
import json
import traceback
import addon_utils

from pathlib import Path
from collections.abc import Iterator


def main() -> None:
    *_, module, output = sys.argv
    errors: list[BaseException] = []
    # The stubs type `handle_error` as taking no arguments, but Blender passes it the exception.
    addon_utils.enable(module, default_set=True, handle_error=errors.append)  # pyright: ignore[reportArgumentType]

    if errors:
        error = errors[0]
        details = "".join(traceback.format_exception(type(error), error, error.__traceback__))
        Path(output).write_text(json.dumps({"error": f"Enabling the extension failed:\n{details}"}), encoding="utf-8")

        return

    Path(output).write_text(json.dumps({"names": sorted(_names(module))}), encoding="utf-8")


# A Python class registered with Blender is reachable through `bpy.types`, and its
# module shows which extension defined it, including in the extension's own submodules.
def _names(module: str) -> Iterator[str]:
    for name in dir(bpy.types):
        cls = getattr(bpy.types, name, None)
        defined_in = getattr(cls, "__module__", "")

        if not isinstance(cls, type) or (defined_in != module and not defined_in.startswith(f"{module}.")):
            continue

        if issubclass(cls, (bpy.types.Operator, bpy.types.Menu)):
            yield getattr(cls, "bl_idname", name)


main()
