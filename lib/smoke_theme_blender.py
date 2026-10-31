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
import bpy
import sys
import json

from pathlib import Path
from bl_pkg.bl_extension_utils import pkg_theme_file_list  # pyright: ignore[reportMissingImports]
from bl_pkg.bl_extension_ops import extension_theme_enable_filepath  # pyright: ignore[reportMissingImports]


REPOSITORY = "user_default"


# The theme is found and applied by the same functions that Blender's
# extension system uses when a theme is installed. Neither function has stubs.
def main() -> None:
    *_, extension_id, result_path = sys.argv
    directory = bpy.utils.user_resource("EXTENSIONS", path=REPOSITORY)
    theme_directory, theme_files = pkg_theme_file_list(directory, extension_id)
    problems: list[str] = []

    # Blender only looks for theme files at the top of the installed extension, and applies the first one.
    if not theme_files:
        problems.append(f"{extension_id} has no theme XML at the top of its zip")
    else:
        filepath = os.path.join(theme_directory, theme_files[0])
        preferences = bpy.context.preferences
        assert preferences is not None

        try:
            extension_theme_enable_filepath(filepath)
        except RuntimeError as error:
            problems.append(f"Blender could not apply {theme_files[0]}: {error}")
        else:
            if preferences.themes[0].filepath != filepath:
                problems.append(f"{theme_files[0]} is not the current theme after Blender applies it")

    result = {"blender": bpy.app.version_string, "problems": problems}
    Path(result_path).write_text(json.dumps(result), encoding="utf-8")


main()
