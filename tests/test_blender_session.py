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
from sync import write_text
from lib.native import host_platform
from lib.blender_session import SNAPSHOT_VARIABLE, BlenderSessionError, run, install, snapshot, build_archive


BLENDER = os.environ.get("BLENDER_MIN")
MANIFEST = (
    'schema_version = "1.0.0"\nid = "demo"\nversion = "1.0.0"\nname = "Demo"\ntagline = "A demo"\n'
    'maintainer = "Huge Menace"\ntype = "add-on"\nblender_version_min = "4.2.0"\n'
    'license = ["SPDX:GPL-3.0-or-later"]\n'
)
EXT = 'year = 2026\ninclude = ["__init__.py", "blender_manifest.toml", "modules/*.py"]\n'
ADDON = """
import bpy
import blf
import gpu

from functools import cache
from bpy.app.handlers import persistent
from gpu_extras.batch import batch_for_shader


class DemoPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    tab: bpy.props.EnumProperty(items=[("GENERAL", "General", ""), ("EXTRA", "Extra", "")], options={"SKIP_SAVE"})
    count: bpy.props.IntProperty(default=3, min=0, max=10)

    def draw(self, context):
        self.layout.prop(self, "count")

        if self.tab == "EXTRA":
            self.layout.prop(self, "missing")


class OBJECT_OT_demo_poll(bpy.types.Operator):
    bl_idname = "object.demo_poll"
    bl_label = "Demo Poll"

    @classmethod
    def poll(cls, context):
        if context.active_object is None:
            cls.poll_message_set("Needs an active object")

            return False

        return True

    def execute(self, context):
        return {"FINISHED"}


class OBJECT_OT_demo_fail(bpy.types.Operator):
    bl_idname = "object.demo_fail"
    bl_label = "Demo Fail"

    def execute(self, context):
        if context.mode == "EDIT_MESH":
            raise ValueError("No mesh to work on")

        self.report({"ERROR"}, "Nothing to do")

        return {"CANCELLED"}


class OBJECT_OT_demo_modal(bpy.types.Operator):
    bl_idname = "object.demo_modal"
    bl_label = "Demo Modal"

    steps: bpy.props.IntProperty(default=3)

    def invoke(self, context, event):
        self._ticks = 0
        self._timer = context.window_manager.event_timer_add(0.01, window=context.window)
        context.window_manager.modal_handler_add(self)

        return {"RUNNING_MODAL"}

    def modal(self, context, event):
        if event.type == "ESC":
            self.report({"WARNING"}, "Cancelled")
            context.window_manager.event_timer_remove(self._timer)

            return {"CANCELLED"}

        if event.type == "TIMER":
            self._ticks += 1

        if self._ticks < self.steps:
            return {"RUNNING_MODAL"}

        context.window_manager.event_timer_remove(self._timer)

        return {"FINISHED"}


@cache
def demo_shader():
    return gpu.shader.from_builtin("UNIFORM_COLOR")


class DemoModalBase(bpy.types.Operator):
    def invoke(self, context, event):
        self.positions = []
        self._handle = bpy.types.SpaceView3D.draw_handler_add(self._draw, (context,), "WINDOW", "POST_PIXEL")
        context.window_manager.modal_handler_add(self)

        return {"RUNNING_MODAL"}


class VIEW3D_OT_demo_drag(DemoModalBase):
    bl_idname = "view3d.demo_drag"
    bl_label = "Demo Drag"

    label: bpy.props.StringProperty(default="Drag")
    keep_handler: bpy.props.BoolProperty(default=False)

    def invoke(self, context, event):
        result = super().invoke(context, event)
        self._record(context, event)

        return result

    def _record(self, context, event):
        window_x = event.mouse_x - context.region.x
        self.positions.append([event.mouse_region_x, event.mouse_region_y, window_x, event.ctrl])

    def modal(self, context, event):
        if event.type == "MOUSEMOVE":
            self._record(context, event)

            return {"RUNNING_MODAL"}

        if not self.keep_handler:
            bpy.types.SpaceView3D.draw_handler_remove(self._handle, "WINDOW")

        return {"FINISHED"} if event.type == "LEFTMOUSE" else {"CANCELLED"}

    def _draw(self, context):
        if self.label == "fail":
            raise ValueError("Cannot draw")

        shader = demo_shader()
        batch = batch_for_shader(shader, "POINTS", {"pos": [(0, 0)]})
        shader.uniform_float("color", (1, 1, 1, 1))
        batch.draw(shader)
        blf.size(0, 12)
        width = blf.dimensions(0, self.label)[0]
        blf.draw(0, f"{self.label} {len(self.positions)} {width > 0}")


class VIEW3D_PT_demo(bpy.types.Panel):
    bl_label = "Demo"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"

    def draw(self, context):
        self.layout.operator("object.demo_poll")
        self.layout.prop(context.scene, "demo_value")
        self.layout.separator()
        self.layout.operator_context = "EXEC_DEFAULT"
        box = self.layout.box()
        box.enabled = False
        box.label(text="Steps", icon="INFO")
        box.operator("object.demo_modal", text="Five").steps = 5


class DEMO_MT_menu(bpy.types.Menu):
    bl_label = "Demo · Demo v1.0.0"

    def draw(self, context):
        self.layout.operator("object.demo_missing")
        self.layout.menu("DEMO_MT_missing")


def draw_object_menu(self, context):
    self.layout.operator("object.demo_fail")


@persistent
def load_handler(_):
    pass


CLASSES = (
    DemoPreferences,
    OBJECT_OT_demo_poll,
    OBJECT_OT_demo_fail,
    OBJECT_OT_demo_modal,
    VIEW3D_OT_demo_drag,
    VIEW3D_PT_demo,
    DEMO_MT_menu,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)

    bpy.types.Scene.demo_value = bpy.props.FloatProperty(default=0.1)
    bpy.types.VIEW3D_MT_object.append(draw_object_menu)
    bpy.app.handlers.load_post.append(load_handler)


def unregister():
    bpy.app.handlers.load_post.remove(load_handler)
    bpy.types.VIEW3D_MT_object.remove(draw_object_menu)
    del bpy.types.Scene.demo_value

    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
"""
HELPER = "import blender_scenes as scenes\n\n\ndef demo_class(name):\n    return scenes.operator_classes()[name]\n"
SCRIPT = """
import bpy

scenes.record("module", scenes.module_name())
scenes.record("fail", scenes.call("object.demo_fail"))
scenes.clear_scene()
scenes.record("polls_empty", scenes.polls("object.demo_poll"))
scenes.record("messages", scenes.poll_messages())
bpy.ops.mesh.primitive_cube_add()
scenes.record("polls_cube", scenes.polls("object.demo_poll"))
scenes.record("addon", scenes.addon().__name__)
scenes.record("snapshot", scenes.registration_snapshot())
scenes.record("scene", scenes.struct_properties(bpy.types.Scene.bl_rna)["demo_value"])
scenes.record("appended", scenes.appended_draws(bpy.types.VIEW3D_MT_object))
scenes.record("drawn", scenes.draw_everything(appended_to=[bpy.types.VIEW3D_MT_object]))
modal = demo_helpers.demo_class("object.demo_modal")
scenes.record("modal", scenes.drive_modal(modal, steps=2))
scenes.record("escaped", scenes.drive_modal(modal, escape_when=lambda operator: True, steps=50))
"""

EDITORS_AND_CALLS = """
import bpy

with scenes.view_3d():
    scenes.record("view_3d", bpy.context.area.type)

with scenes.uv_editor():
    scenes.record("uv_editor", [bpy.context.area.ui_type, bpy.context.space_data.type])

calls = scenes.OperatorCalls()
calls.ops.object.demo_modal(steps=1, missing=True)
calls.ops.object.demo_absent()
calls.ops.ed.undo_push(message="Demo")
scenes.record("calls", calls.calls)
"""
EVENTS = """
import bpy

drag = demo_helpers.demo_class("view3d.demo_drag")

with scenes.view_3d():
    position = scenes.region_position((0, 0, 0))
    events = [
        scenes.Event("NONE", position=position, ctrl=True),
        scenes.Event("MOUSEMOVE", position=(10, 20)),
        scenes.Event("LEFTMOUSE", "PRESS"),
        scenes.Event("MOUSEMOVE"),
    ]
    run = scenes.drive_events(drag, events, draw=True)
    scenes.record("region", [bpy.context.region.width, bpy.context.region.height, list(position)])
    scenes.record("drag", run.summary())
    scenes.record("positions", run.operator.positions)
    events = [scenes.Event("NONE"), scenes.Event("ESC", "PRESS")]
    scenes.record("left", scenes.drive_events(drag, events, keep_handler=True).summary())
    scenes.record("failing", scenes.drive_events(drag, [scenes.Event("NONE")], draw=True, label="fail").summary())
    add = type(bpy.types.SpaceView3D.draw_handler_add).__name__
    scenes.record("unchanged", [scenes.addon().demo_shader.cache_info().currsize, add])
"""
CONFIG_FILES = """
import os
import bpy

scenes.record("config", sorted(os.listdir(bpy.utils.user_resource("CONFIG"))))
"""

blender_only = pytest.mark.skipif(BLENDER is None, reason="BLENDER_MIN isn't set")


@pytest.fixture
def extension(tmp_path: Path) -> Path:
    root = tmp_path / "demo"
    write_text(root / "blender_manifest.toml", MANIFEST)
    write_text(root / "ext.toml", EXT)
    write_text(root / "__init__.py", ADDON)
    write_text(root / "modules" / "engine.py", "X = 1\n")
    write_text(root / "modules" / "notes.txt", "Not included\n")
    write_text(root / "tests" / "demo_helpers.py", HELPER)

    return root


def test_the_archive_holds_the_included_files_of_the_working_tree(extension: Path, tmp_path: Path) -> None:
    with zipfile.ZipFile(build_archive(extension, tmp_path)) as archive:
        names = sorted(archive.namelist())

    assert names == ["__init__.py", "blender_manifest.toml", "modules/engine.py"]


def test_the_archive_holds_this_machines_native_module(extension: Path, tmp_path: Path) -> None:
    write_text(extension / "ext.toml", EXT + 'crates = ["native"]\n')
    write_text(extension / "native" / "Cargo.toml", '[package]\nname = "demo"\nversion = "1.0.0"\n')
    binary = extension / "native" / host_platform().binary_name

    with pytest.raises(BlenderSessionError, match="Build it with"):
        build_archive(extension, tmp_path)

    binary.write_bytes(b"binary")

    with zipfile.ZipFile(build_archive(extension, tmp_path)) as archive:
        assert f"native/{binary.name}" in archive.namelist()


def test_only_an_extension_can_be_archived(tmp_path: Path) -> None:
    write_text(tmp_path / "ext.toml", 'name = "Demo"\ntagline = "A demo"\nyear = 2026\n')

    with pytest.raises(BlenderSessionError, match="is not an extension"):
        build_archive(tmp_path, tmp_path)


def test_a_snapshot_is_only_written_when_updating(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "snapshots" / "demo.json"
    monkeypatch.delenv(SNAPSHOT_VARIABLE, raising=False)

    assert snapshot(path, {"count": 1}) is None

    monkeypatch.setenv(SNAPSHOT_VARIABLE, "1")

    assert snapshot(path, {"count": 1}) == {"count": 1}

    monkeypatch.delenv(SNAPSHOT_VARIABLE)

    assert snapshot(path, {"count": 2}) == {"count": 1}


@blender_only
def test_a_script_runs_with_the_add_on_enabled_and_its_helpers_imported(extension: Path, tmp_path: Path) -> None:
    assert BLENDER is not None
    session = install(extension, BLENDER, tmp_path, [extension / "tests" / "demo_helpers.py"])
    outcome = run(session, SCRIPT, tmp_path)
    results = outcome.results

    assert results["module"] == results["addon"] == "bl_ext.user_default.demo"
    assert results["fail"] == ["ERROR_REPORTED"]
    assert outcome.errors == ["Error: Nothing to do"]
    assert (results["polls_empty"], results["polls_cube"]) == (False, True)
    assert results["messages"] == {
        "object.demo_fail": None,
        "object.demo_modal": None,
        "object.demo_poll": "Needs an active object",
        "view3d.demo_drag": None,
    }


@blender_only
def test_the_snapshot_lists_what_the_add_on_registers(extension: Path, tmp_path: Path) -> None:
    assert BLENDER is not None
    session = install(extension, BLENDER, tmp_path, [extension / "tests" / "demo_helpers.py"])
    results = run(session, SCRIPT, tmp_path).results
    snapshot = results["snapshot"]

    # Blender does not list extension preferences in `bpy.types`, so they are in the snapshot's `preferences` only.
    assert sorted(snapshot["classes"]) == [
        "DEMO_MT_menu",
        "OBJECT_OT_demo_fail",
        "OBJECT_OT_demo_modal",
        "OBJECT_OT_demo_poll",
        "VIEW3D_OT_demo_drag",
        "VIEW3D_PT_demo",
    ]
    assert snapshot["classes"]["OBJECT_OT_demo_modal"]["properties"]["steps"]["default"] == 3
    assert snapshot["classes"]["DEMO_MT_menu"]["bl_label"] == "Demo · Demo v<version>"
    assert snapshot["preferences"]["count"] == {
        "type": "INT",
        "name": "count",
        "default": 3,
        "range": [0, 10],
        "subtype": "NONE",
    }
    assert snapshot["handlers"] == {"load_post": ["load_handler"]}
    assert results["scene"]["default"] == 0.1
    assert results["appended"] == ["draw_object_menu"]


@blender_only
def test_drawing_reports_names_that_are_not_registered(extension: Path, tmp_path: Path) -> None:
    assert BLENDER is not None
    session = install(extension, BLENDER, tmp_path, [extension / "tests" / "demo_helpers.py"])
    results = run(session, SCRIPT, tmp_path).results

    assert results["drawn"]["drawn"] == {
        "DEMO_MT_menu": "drawn",
        "VIEW3D_PT_demo": "drawn",
        "VIEW3D_MT_object draw_object_menu": "drawn",
        "preferences GENERAL": "drawn",
        "preferences EXTRA": "drawn",
    }
    assert results["drawn"]["problems"] == [
        "DEMO_MT_menu: no operator object.demo_missing",
        "DEMO_MT_menu: no menu DEMO_MT_missing",
        "preferences EXTRA: DemoPreferences has no property missing",
    ]


# A nested layout starts with its parent's `operator_context`, so the operator in the box records `EXEC_DEFAULT`.
@blender_only
def test_recording_a_draw_lists_each_item_in_the_order_drawn(extension: Path, tmp_path: Path) -> None:
    assert BLENDER is not None
    session = install(extension, BLENDER, tmp_path, [extension / "tests" / "demo_helpers.py"])
    script = """
classes = scenes.addon_classes()
scenes.record("panel", scenes.record_draw(classes["VIEW3D_PT_demo"]))
scenes.record("menu", scenes.record_draw(classes["DEMO_MT_menu"]))
"""
    results = run(session, script, tmp_path).results

    assert results["panel"] == {
        "state": "drawn",
        "items": [
            {"operator": "object.demo_poll", "context": None, "properties": {}},
            {"prop": "demo_value", "data": "Scene"},
            {"item": "separator"},
            {
                "layout": "box",
                "settings": {"enabled": False},
                "items": [
                    {"item": "label", "text": "Steps", "icon": "INFO"},
                    {
                        "operator": "object.demo_modal",
                        "text": "Five",
                        "context": "EXEC_DEFAULT",
                        "properties": {"steps": 5},
                    },
                ],
            },
        ],
        "settings": {},
        "problems": [],
    }
    assert results["menu"]["items"] == [
        {"operator": "object.demo_missing", "context": None, "properties": {}},
        {"menu": "DEMO_MT_missing"},
    ]
    assert results["menu"]["problems"] == [
        "DEMO_MT_menu: no operator object.demo_missing",
        "DEMO_MT_menu: no menu DEMO_MT_missing",
    ]


@blender_only
def test_a_modal_operator_runs_until_it_finishes_or_is_cancelled(extension: Path, tmp_path: Path) -> None:
    assert BLENDER is not None
    session = install(extension, BLENDER, tmp_path, [extension / "tests" / "demo_helpers.py"])
    results = run(session, SCRIPT, tmp_path).results

    assert results["modal"] == {
        "result": ["FINISHED"],
        "reports": [],
        "calls": ["event_timer_add", "modal_handler_add", "event_timer_remove"],
    }
    assert results["escaped"]["result"] == ["CANCELLED"]
    assert results["escaped"]["reports"] == [[["WARNING"], "Cancelled"]]


@blender_only
def test_operators_run_in_an_editor_or_are_only_checked(extension: Path, tmp_path: Path) -> None:
    assert BLENDER is not None
    results = run(install(extension, BLENDER, tmp_path), EDITORS_AND_CALLS, tmp_path).results

    assert results["view_3d"] == "VIEW_3D"
    assert results["uv_editor"] == ["UV", "IMAGE_EDITOR"]
    assert results["calls"] == [["object.demo_modal", ["missing"]], ["object.demo_absent", None]]


# The first event goes to `invoke`, and the events after the operator finishes are not sent. Each step draws through
# the recorders: the cached shader is made again for each draw, and `blf.dimensions` still measures the text.
@blender_only
def test_events_drive_a_modal_operator_and_its_drawing_is_recorded(extension: Path, tmp_path: Path) -> None:
    assert BLENDER is not None
    session = install(extension, BLENDER, tmp_path, [extension / "tests" / "demo_helpers.py"])
    results = run(session, EVENTS, tmp_path).results
    width, height, (x, y) = results["region"]
    drawing = [
        ["gpu.shader.from_builtin", ["UNIFORM_COLOR"]],
        ["batch_for_shader", ["gpu.shader.from_builtin()", "POINTS", {"pos": [[0, 0]]}]],
        ["gpu.shader.from_builtin().uniform_float", ["color", [1, 1, 1, 1]]],
        ["batch_for_shader().draw", ["gpu.shader.from_builtin()"]],
        ["blf.size", [0, 12]],
        ["blf.dimensions", [0, "Drag"]],
    ]

    assert 0 < x < width and 0 < y < height
    assert results["positions"] == [[x, y, x, True], [10, 20, 10, False]]
    assert results["drag"] == {
        "results": [["RUNNING_MODAL"], ["RUNNING_MODAL"], ["FINISHED"]],
        "reports": [],
        "calls": ["modal_handler_add"],
        "drawn": [
            [[*drawing, ["blf.draw", [0, "Drag 1 True"]]]],
            [[*drawing, ["blf.draw", [0, "Drag 2 True"]]]],
            [],
        ],
        "handlers_left": 0,
    }


# A handler the operator leaves is counted and removed, and a draw that raises is recorded as
# its error. Afterwards the cache is empty and `draw_handler_add` is Blender's own method again.
@blender_only
def test_a_draw_handler_left_or_failing_is_reported(extension: Path, tmp_path: Path) -> None:
    assert BLENDER is not None
    session = install(extension, BLENDER, tmp_path, [extension / "tests" / "demo_helpers.py"])
    results = run(session, EVENTS, tmp_path).results

    assert (results["left"]["results"], results["left"]["handlers_left"]) == ([["RUNNING_MODAL"], ["CANCELLED"]], 1)
    assert results["failing"]["drawn"] == [["ValueError: Cannot draw"]]
    assert results["failing"]["handlers_left"] == 1
    assert results["unchanged"] == [0, "method"]


# A file left in the config folder by an earlier run is removed, and only the given files are there.
@blender_only
def test_each_run_starts_with_only_the_given_config_files(extension: Path, tmp_path: Path) -> None:
    assert BLENDER is not None
    session = install(extension, BLENDER, tmp_path)
    write_text(session.profile / "config" / "earlier.json", "{}\n")
    results = run(session, CONFIG_FILES, tmp_path, {"seeded.json": "{}\n"}).results

    assert results["config"] == ["seeded.json"]


@blender_only
def test_a_failing_script_reports_blenders_output(extension: Path, tmp_path: Path) -> None:
    assert BLENDER is not None

    with pytest.raises(BlenderSessionError, match="ZeroDivisionError"):
        run(install(extension, BLENDER, tmp_path), "1 / 0\n", tmp_path)


# `object.demo_fail` reports an error in object mode, which passes, and raises in edit mesh mode.
# The other operators finish, or need an editor or events that the sweep does not give them.
@blender_only
def test_the_sweep_returns_each_exception_an_operator_lets_escape(extension: Path, tmp_path: Path) -> None:
    assert BLENDER is not None
    script = 'scenes.record("escaped", scenes.sweep_operators(skipped=["view3d.demo_drag"]))\n'
    results = run(install(extension, BLENDER, tmp_path), script, tmp_path).results
    edit_mesh = ["vertices selected", "edges selected", "faces selected", "nothing selected"]

    assert results["escaped"] == [
        [f"edit mesh, {scene}", "object.demo_fail", "ValueError: No mesh to work on"] for scene in edit_mesh
    ]
