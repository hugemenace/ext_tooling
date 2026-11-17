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
import pytest
import zipfile

from pathlib import Path
from lib.allowlist import AllowlistError, allowlist_names


BLENDER = os.environ.get("BLENDER_MIN")
MANIFEST = (
    'schema_version = "1.0.0"\nid = "demo"\nversion = "1.0.0"\nname = "Demo"\ntagline = "A demo"\n'
    'maintainer = "Huge Menace"\ntype = "add-on"\nblender_version_min = "4.2.0"\n'
    'license = ["SPDX:GPL-3.0-or-later"]\n'
)
ADDON = """
import bpy

from .shared import SHARED_CLASSES


class OBJECT_OT_demo_run(bpy.types.Operator):
    bl_idname = "object.demo_run"
    bl_label = "Run"

    def execute(self, context):
        return {"FINISHED"}


class DEMO_MT_pie(bpy.types.Menu):
    bl_label = "Pie"

    def draw(self, context):
        pass


class VIEW3D_PT_demo_panel(bpy.types.Panel):
    bl_label = "Panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"

    def draw(self, context):
        pass


CLASSES = (OBJECT_OT_demo_run, DEMO_MT_pie, VIEW3D_PT_demo_panel, *SHARED_CLASSES)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
"""
SHARED = """
import bpy


class WM_OT_demo_shared(bpy.types.Operator):
    bl_idname = "wm.demo_shared"
    bl_label = "Shared"

    def execute(self, context):
        return {"FINISHED"}


SHARED_CLASSES = (WM_OT_demo_shared,)
"""

blender_only = pytest.mark.skipif(BLENDER is None, reason="BLENDER_MIN isn't set")


def build_addon(directory: Path, source: str) -> Path:
    archive = directory / "demo.zip"

    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("blender_manifest.toml", MANIFEST)
        zipped.writestr("__init__.py", source)
        zipped.writestr("shared.py", SHARED)

    return archive


@blender_only
def test_the_operators_and_menus_the_add_on_registers_are_listed(tmp_path: Path) -> None:
    assert BLENDER is not None

    assert allowlist_names(BLENDER, build_addon(tmp_path, ADDON), "demo") == [
        "DEMO_MT_pie",
        "object.demo_run",
        "wm.demo_shared",
    ]


@blender_only
def test_an_add_on_that_fails_to_enable_is_an_error(tmp_path: Path) -> None:
    assert BLENDER is not None

    with pytest.raises(AllowlistError, match="Enabling the extension failed"):
        allowlist_names(BLENDER, build_addon(tmp_path, "def register():\n    raise RuntimeError('broken')\n"), "demo")
