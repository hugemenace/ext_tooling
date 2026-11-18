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
import json
import pytest
import zipfile

from typing import Any
from pathlib import Path
from lib.docs import DocsError, docs_document, docs_reference


BLENDER = os.environ.get("BLENDER_MIN")
MANIFEST = (
    'schema_version = "1.0.0"\nid = "demo"\nversion = "1.0.0"\nname = "Demo"\ntagline = "A demo"\n'
    'maintainer = "Huge Menace"\ntype = "add-on"\nblender_version_min = "4.2.0"\n'
    'license = ["SPDX:GPL-3.0-or-later"]\n'
)
ADDON = """
import bpy

from bpy.props import IntProperty, EnumProperty, BoolProperty, FloatProperty, PointerProperty, CollectionProperty


class DemoItem(bpy.types.PropertyGroup):
    weight: FloatProperty(name="Weight", default=1.0)
    shape: EnumProperty(name="Shape", items=[("ROUND", "Round", ""), ("SHARP", "Sharp", "")], default="ROUND")
    angle: FloatProperty(name="Angle", default=0.5)


class DemoSettings(bpy.types.PropertyGroup):
    strength: FloatProperty(name="Strength", description="How strong it is", default=0.5, min=0.0, max=1.0)
    mode: EnumProperty(name="Mode", items=[("SIMPLE", "Simple", ""), ("ADVANCED", "Advanced", "")], default="SIMPLE")
    detail: FloatProperty(name="Detail", default=0.25)
    doubled: FloatProperty(name="Doubled", get=lambda self: self.strength * 2.0)
    entries: CollectionProperty(type=DemoItem)
    active_entry: IntProperty(name="Active Entry", default=0)


class DemoPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    tidy: BoolProperty(name="Tidy", description="Keep things tidy", default=True)

    def draw(self, context):
        self.layout.prop(self, "tidy")


class OBJECT_OT_demo_run(bpy.types.Operator):
    bl_idname = "object.demo_run"
    bl_label = "Run"
    bl_description = "Run the demo"
    bl_options = {"REGISTER", "UNDO"}

    mode: EnumProperty(
        name="Mode",
        items=[("FAST", "Fast", "Run quickly"), ("SLOW", "Slow", "Run carefully")],
        default="SLOW",
    )

    def execute(self, context):
        return {"FINISHED"}


class VIEW3D_PT_demo_panel(bpy.types.Panel):
    bl_label = "Demo"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Demo"

    def draw(self, context):
        self.layout.prop(context.scene.demo, "strength")
        self.layout.operator("object.demo_run", text="Go").mode = "FAST"


class VIEW3D_PT_demo_a_child(bpy.types.Panel):
    bl_label = "Child"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_parent_id = "VIEW3D_PT_demo_panel"

    def draw(self, context):
        settings = context.scene.demo
        self.layout.prop(settings, "mode")

        if settings.mode == "ADVANCED":
            self.layout.prop(settings, "detail")

        if settings.entries:
            self.layout.prop(settings.entries[0], "weight")


class VIEW3D_UL_demo_entries(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_property, index):
        layout.prop(item, "weight")


class VIEW3D_PT_demo_b_list(bpy.types.Panel):
    bl_label = "List"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_parent_id = "VIEW3D_PT_demo_panel"

    def draw(self, context):
        settings = context.scene.demo
        self.layout.template_list("VIEW3D_UL_demo_entries", "", settings, "entries", settings, "active_entry")

        if 0 <= settings.active_entry < len(settings.entries):
            entry = settings.entries[settings.active_entry]
            self.layout.prop(entry, "shape")

            if entry.shape == "SHARP":
                self.layout.prop(entry, "angle")


def draw_object_menu(self, context):
    self.layout.operator("object.demo_run")


CLASSES = (
    DemoItem,
    DemoSettings,
    DemoPreferences,
    OBJECT_OT_demo_run,
    VIEW3D_UL_demo_entries,
    VIEW3D_PT_demo_panel,
    VIEW3D_PT_demo_b_list,
    VIEW3D_PT_demo_a_child,
)
KEYMAP_ITEMS = []


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)

    bpy.types.Scene.demo = PointerProperty(type=DemoSettings)
    bpy.types.VIEW3D_MT_object.append(draw_object_menu)
    keyconfig = bpy.context.window_manager.keyconfigs.addon

    if keyconfig is not None:
        keymap = keyconfig.keymaps.new("Object Mode")
        KEYMAP_ITEMS.append((keymap, keymap.keymap_items.new("object.demo_run", "R", "PRESS", ctrl=True)))


def unregister():
    for keymap, item in KEYMAP_ITEMS:
        keymap.keymap_items.remove(item)

    KEYMAP_ITEMS.clear()
    bpy.types.VIEW3D_MT_object.remove(draw_object_menu)
    del bpy.types.Scene.demo

    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
"""

blender_only = pytest.mark.skipif(BLENDER is None, reason="BLENDER_MIN isn't set")


def build_addon(directory: Path, source: str) -> Path:
    archive = directory / "demo.zip"

    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("blender_manifest.toml", MANIFEST)
        zipped.writestr("__init__.py", source)

    return archive


@pytest.fixture(scope="module")
def reference(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    assert BLENDER is not None

    return docs_reference(BLENDER, build_addon(tmp_path_factory.mktemp("docs"), ADDON), "demo")


@blender_only
def test_each_operator_is_listed_with_its_description_and_settings(reference: dict[str, Any]) -> None:
    operator = reference["operators"]["object.demo_run"]

    assert operator["label"] == "Run"
    assert operator["description"] == "Run the demo"
    assert operator["options"] == ["REGISTER", "UNDO"]
    assert operator["properties"]["mode"]["default"] == "SLOW"
    assert operator["properties"]["mode"]["items"] == [
        {"id": "FAST", "name": "Fast", "description": "Run quickly", "icon": "NONE"},
        {"id": "SLOW", "name": "Slow", "description": "Run carefully", "icon": "NONE"},
    ]


@blender_only
def test_a_property_group_is_listed_with_the_data_block_it_is_added_to(reference: dict[str, Any]) -> None:
    strength = reference["structs"]["DemoSettings"]["strength"]

    assert reference["attachments"] == {"Scene": {"demo": "DemoSettings"}}
    assert strength["description"] == "How strong it is"
    assert strength["default"] == 0.5
    assert strength["range"] == [0.0, 1.0]


@blender_only
def test_each_panel_is_listed_with_what_it_draws(reference: dict[str, Any]) -> None:
    panel = reference["panels"]["VIEW3D_PT_demo_panel"]

    assert (panel["label"], panel["space"], panel["category"], panel["error"]) == ("Demo", "VIEW_3D", "Demo", None)
    assert panel["items"] == [
        {"prop": "strength", "data": "DemoSettings"},
        {"operator": "object.demo_run", "text": "Go", "context": None, "properties": {"mode": "FAST"}},
    ]


# Blender draws subpanels in the order they are registered, which the demo's `CLASSES` sets apart from the source order.
@blender_only
def test_the_panels_are_listed_in_the_order_they_are_registered(reference: dict[str, Any]) -> None:
    assert list(reference["panels"]) == ["VIEW3D_PT_demo_panel", "VIEW3D_PT_demo_b_list", "VIEW3D_PT_demo_a_child"]
    assert reference["panels"]["VIEW3D_PT_demo_a_child"]["parent"] == "VIEW3D_PT_demo_panel"


@blender_only
def test_what_a_panel_only_draws_in_some_states_is_listed_with_when_it_is_drawn(reference: dict[str, Any]) -> None:
    assert reference["panels"]["VIEW3D_PT_demo_a_child"]["items"] == [
        {"prop": "mode", "data": "DemoSettings"},
        {
            "prop": "detail",
            "data": "DemoSettings",
            "when": [{"struct": "DemoSettings", "property": "mode", "value": "ADVANCED"}],
        },
        {
            "prop": "weight",
            "data": "DemoItem",
            "when": [{"struct": "DemoSettings", "property": "entries", "value": "ITEM"}],
        },
    ]


# `doubled` is computed by its getter, so its declared default of 0 is not the value it starts with.
@blender_only
def test_a_settings_default_is_the_value_it_starts_with(reference: dict[str, Any]) -> None:
    assert reference["structs"]["DemoSettings"]["doubled"]["default"] == 1.0
    assert reference["structs"]["DemoSettings"]["strength"]["default"] == 0.5


# The angle is only found if the fuller state keeps the list's index at 0, so that its one item is active.
@blender_only
def test_what_a_panel_draws_for_a_lists_active_item_is_listed_with_when_it_is_drawn(
    reference: dict[str, Any],
) -> None:
    items = reference["panels"]["VIEW3D_PT_demo_b_list"]["items"]
    entries = {"struct": "DemoSettings", "property": "entries", "value": "ITEM"}

    assert items[1:] == [
        {"prop": "shape", "data": "DemoItem", "when": [entries]},
        {"prop": "angle", "data": "DemoItem", "when": [{"struct": "DemoItem", "property": "shape", "value": "SHARP"}]},
    ]


@blender_only
def test_the_draw_functions_appended_to_blender_menus_are_listed(reference: dict[str, Any]) -> None:
    assert reference["appended"]["VIEW3D_MT_object"] == {
        "label": "Object",
        "draws": [
            {
                "function": "draw_object_menu",
                "items": [{"operator": "object.demo_run", "context": None, "properties": {}}],
                "error": None,
            },
        ],
    }


@blender_only
def test_the_preferences_are_listed_with_what_they_draw(reference: dict[str, Any]) -> None:
    preferences = reference["preferences"]

    assert reference["structs"][preferences["struct"]]["tidy"]["description"] == "Keep things tidy"
    assert preferences["tabs"] == {"": [{"prop": "tidy", "data": preferences["struct"]}]}


@blender_only
def test_the_extensions_keymap_items_are_listed(reference: dict[str, Any]) -> None:
    assert reference["keymaps"] == [
        {
            "keymap": "Object Mode",
            "space": "EMPTY",
            "idname": "object.demo_run",
            "type": "R",
            "value": "PRESS",
            "modifiers": ["ctrl"],
            "active": True,
            "properties": {},
        },
    ]


@blender_only
def test_an_extension_that_fails_to_enable_is_an_error(tmp_path: Path) -> None:
    assert BLENDER is not None

    with pytest.raises(DocsError, match="Reading the extension's reference failed"):
        docs_reference(BLENDER, build_addon(tmp_path, "def register():\n    raise RuntimeError('broken')\n"), "demo")


def test_the_document_names_the_extension_and_its_version() -> None:
    document = json.loads(docs_document("demo", "1.2.0", {"operators": {}}))

    assert document == {"id": "demo", "version": "1.2.0", "operators": {}}
