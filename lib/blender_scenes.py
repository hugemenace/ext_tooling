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
import time
import tomllib
import importlib
import addon_utils

from pathlib import Path
from functools import partial
from typing import Any, Literal
from bpy_extras import view3d_utils
from contextlib import contextmanager
from bpy.types import Area, Mesh, Object
from collections.abc import Callable, Generator, Sequence
from types import CellType, ModuleType, FunctionType, BuiltinFunctionType


ERROR_REPORTED = "ERROR_REPORTED"
VERSION_PLACEHOLDER = "v<version>"

# `fake-bpy-module` types most members of the context as optional, and they are always set in a background session.
CONTEXT: Any = bpy.context

_module = ""
_results_path = ""
_results: dict[str, Any] = {}
_errors: list[str] = []


def start(module: str, results_path: str) -> None:
    global _module, _results_path

    _module = module
    _results_path = results_path
    addon_utils.enable(module, default_set=True)


def finish() -> None:
    _results["errors"] = _errors

    with open(_results_path, "w", encoding="utf-8") as results:
        json.dump(_results, results)


def record(key: str, value: Any) -> None:
    _results[key] = value


def module_name() -> str:
    return _module


def addon(path: str = "") -> ModuleType:
    return importlib.import_module(f"{_module}.{path}" if path else _module)


def preferences() -> Any:
    return CONTEXT.preferences.addons[_module].preferences


def operator(idname: str) -> Any:
    category, name = idname.split(".")

    return getattr(getattr(bpy.ops, category), name)


# If an operator reports an error, `bpy.ops` raises it when called from a script, so what the
# operator returned cannot be seen. The error is recorded and the result is `ERROR_REPORTED`.
def call(idname: str, **properties: Any) -> list[str]:
    try:
        return sorted(operator(idname)(**properties))
    except RuntimeError as error:
        _errors.append(str(error).strip())

        return [ERROR_REPORTED]


def polls(idname: str) -> bool:
    return bool(operator(idname).poll())


# A module that calls operators has its `bpy` replaced by this, so each operator it calls is checked
# instead of run. Each call records the operator's idname, and the names of any properties passed that
# the operator does not have. An operator that is not registered is recorded with `None` instead.
class OperatorCalls:
    def __init__(self) -> None:
        self.calls: list[list[Any]] = []
        self.ops = _Categories(self.calls)

    def __getattr__(self, name: str) -> Any:
        return getattr(bpy, name)


class _Categories:
    def __init__(self, calls: list[list[Any]]) -> None:
        self._calls = calls

    def __getattr__(self, category: str) -> Any:
        return _Category(category, self._calls)


class _Category:
    def __init__(self, category: str, calls: list[list[Any]]) -> None:
        self._category = category
        self._calls = calls

    # Calls to `ed` operators, such as `ed.undo_push`, are not
    # recorded, because they manage undo rather than change the scene.
    def __getattr__(self, name: str) -> Callable[..., set[str]]:
        idname = f"{self._category}.{name}"

        def call(*arguments: Any, **properties: Any) -> set[str]:
            if self._category == "ed":
                return {"FINISHED"}

            try:
                known = {prop.identifier for prop in operator(idname).get_rna_type().properties}
            except (AttributeError, KeyError):
                self._calls.append([idname, None])

                return {"CANCELLED"}

            self._calls.append([idname, sorted(set(properties) - known)])

            return {"FINISHED"}

        return call


# Blender registers a class in `bpy.types` under its `bl_idname` if it has one, so the classes are keyed by that name.
def addon_classes() -> dict[str, type]:
    classes = ((name, getattr(bpy.types, name, None)) for name in sorted(dir(bpy.types)))

    return {
        name: cls
        for name, cls in classes
        if isinstance(cls, type) and getattr(cls, "__module__", "").startswith(_module)
    }


def operator_classes() -> dict[str, type]:
    return {cls.bl_idname: cls for cls in addon_classes().values() if issubclass(cls, bpy.types.Operator)}


# `bpy.ops` reports only whether a poll passed, and background Blender has no editors to poll in. So
# the poll is called on a plain copy of the class, with a `poll_message_set` that records the message.
# `None` means the poll passed, and an empty string means that the poll failed without a message.
def poll_message(cls: type, context: Any = CONTEXT) -> str | None:
    messages: list[str] = []
    copy = plain_class(cls)

    def record(_cls: type, message: str) -> None:
        messages.append(message)

    copy.poll_message_set = classmethod(record)

    if not hasattr(copy, "poll") or copy.poll(context):
        return None

    return messages[-1] if messages else ""


def poll_messages(context: Any = CONTEXT) -> dict[str, str | None]:
    return {idname: poll_message(cls, context) for idname, cls in sorted(operator_classes().items())}


def clear_scene() -> None:
    if CONTEXT.object is not None and CONTEXT.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")

    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj)

    CONTEXT.view_layer.update()


def make_active(objects: Sequence[Object]) -> None:
    for obj in CONTEXT.scene.objects:
        obj.select_set(obj in objects)

    CONTEXT.view_layer.objects.active = objects[0]


def edit(objects: Sequence[Object]) -> None:
    make_active(objects)
    bpy.ops.object.mode_set(mode="EDIT")


def leave_edit() -> None:
    bpy.ops.object.mode_set(mode="OBJECT")


def in_edit_mode(objects: Sequence[Object], action: Callable[[], Any]) -> Any:
    edit(objects)

    try:
        return action()
    finally:
        leave_edit()


def mesh_of(obj: Object) -> Mesh:
    mesh = obj.data
    assert isinstance(mesh, Mesh)

    return mesh


# Blender raises a `RuntimeError` from `bpy.ops` both for an error the operator reports and for an exception it
# lets escape. Only the second holds the Python traceback, so that is how an uncaught exception is told apart.
UNCAUGHT = "Traceback (most recent call last)"


def _sweep_mesh(select_mode: Literal["VERT", "EDGE", "FACE"] | None = None, selected: bool = True) -> None:
    bpy.ops.mesh.primitive_cube_add()

    if select_mode is None:
        return

    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_mode(type=select_mode)
    bpy.ops.mesh.select_all(action="SELECT" if selected else "DESELECT")


def _sweep_two_meshes() -> None:
    bpy.ops.mesh.primitive_cube_add(location=(-2.0, 0.0, 0.0))
    bpy.ops.mesh.primitive_uv_sphere_add(location=(2.0, 0.0, 0.0))
    bpy.ops.object.select_all(action="SELECT")


def _sweep_unselected() -> None:
    bpy.ops.mesh.primitive_cube_add()
    bpy.ops.object.select_all(action="DESELECT")


def _sweep_curve() -> None:
    bpy.ops.curve.primitive_bezier_curve_add()
    bpy.ops.object.mode_set(mode="EDIT")


def _sweep_armature(mode: Literal["EDIT", "POSE"]) -> None:
    bpy.ops.object.armature_add()
    bpy.ops.object.mode_set(mode=mode)


def _sweep_lattice() -> None:
    bpy.ops.object.add(type="LATTICE")
    bpy.ops.object.mode_set(mode="EDIT")


# Each scene the sweep calls the operators in, and the function that builds it from an empty scene.
SWEEP_SCENES: dict[str, Callable[[], None]] = {
    "empty scene": lambda: None,
    "object mode, nothing selected": _sweep_unselected,
    "object mode, one mesh selected": _sweep_mesh,
    "object mode, two meshes selected": _sweep_two_meshes,
    "edit mesh, vertices selected": partial(_sweep_mesh, "VERT"),
    "edit mesh, edges selected": partial(_sweep_mesh, "EDGE"),
    "edit mesh, faces selected": partial(_sweep_mesh, "FACE"),
    "edit mesh, nothing selected": partial(_sweep_mesh, "VERT", selected=False),
    "edit curve": _sweep_curve,
    "edit armature": partial(_sweep_armature, "EDIT"),
    "pose": partial(_sweep_armature, "POSE"),
    "edit lattice": _sweep_lattice,
}


# Blender ends the message with the location of the `bpy.ops` call, after the traceback's last line.
def _exception_line(message: str) -> str:
    lines = [line for line in message.strip().splitlines() if not line.startswith("Location:")]

    return lines[-1] if lines else message


# The sweep calls every operator the extension registers, with its default properties, in each of `SWEEP_SCENES`
# where its poll passes. The scene is built again before each call, since an operator can change the mode or the
# objects. An operator that reports an error passes, and one that lets an exception escape is returned with its scene
# and the exception's last line. `skipped` names operators that must not run, such as one that opens a web page.
def sweep_operators(skipped: Sequence[str] = ()) -> list[list[str]]:
    escaped: list[list[str]] = []

    for scene, build in SWEEP_SCENES.items():
        for idname in sorted(set(operator_classes()) - set(skipped)):
            clear_scene()
            build()

            if not polls(idname):
                continue

            try:
                operator(idname)()
            except RuntimeError as error:
                if UNCAUGHT in str(error):
                    escaped.append([scene, idname, _exception_line(str(error))])

    clear_scene()

    return escaped


# Background Blender has a window showing the Layout screen, but no area is current, so
# an operator that needs an editor runs in an override with one of that screen's areas.
@contextmanager
def view_3d() -> Generator[None]:
    with _editor(_area("VIEW_3D")):
        yield


# The Layout screen has no UV Editor, so the Dope Sheet's area is switched to one.
@contextmanager
def uv_editor() -> Generator[None]:
    area = _area("DOPESHEET_EDITOR", "UV")
    area.ui_type = "UV"

    with _editor(area):
        yield


def _area(*types: str) -> Area:
    return next(area for area in CONTEXT.window.screen.areas if area.ui_type in types or area.type in types)


@contextmanager
def _editor(area: Area) -> Generator[None]:
    region = next(region for region in area.regions if region.type == "WINDOW")
    window = CONTEXT.window

    with CONTEXT.temp_override(window=window, screen=window.screen, area=area, region=region):
        yield


# These attributes decide where a class appears and what it is called.
CLASS_ATTRIBUTES = (
    "bl_idname",
    "bl_label",
    "bl_description",
    "bl_space_type",
    "bl_region_type",
    "bl_category",
    "bl_parent_id",
    "bl_context",
    "bl_order",
    "bl_options",
)


# The snapshot holds what a user or a saved file can see: class names and their placement, every
# property's identifier, type, default and items, the preferences, and the extension's handlers.
# Blender does not record which Blender types an extension adds properties to or which menus it
# appends to, so its tests add those with `struct_properties` and `appended_draws`.
def registration_snapshot() -> dict[str, Any]:
    classes: dict[str, Any] = {}

    for name, cls in addon_classes().items():
        attributes = [attribute for attribute in CLASS_ATTRIBUTES if hasattr(cls, attribute)]
        entry = {attribute: _plain(getattr(cls, attribute)) for attribute in attributes}
        entry["properties"] = struct_properties(_class_rna(cls))
        classes[name] = entry

    handlers: dict[str, list[str]] = {}

    for kind in dir(bpy.app.handlers):
        functions = getattr(bpy.app.handlers, kind)

        if not isinstance(functions, list):
            continue

        ours = sorted(_qualified_name(handler) for handler in functions if handler.__module__.startswith(_module))

        if ours:
            handlers[kind] = ours

    snapshot = {
        "classes": classes,
        "preferences": struct_properties(preferences().bl_rna),
        "handlers": handlers,
    }

    return _without_version(snapshot, f"v{_version()}")


# Menu titles and other labels can name the extension's version, which changes with every release.
# The version is recorded as `v<version>`, so that a release does not change the snapshot.
def _without_version(value: Any, version: str) -> Any:
    if isinstance(value, str):
        return value.replace(version, VERSION_PLACEHOLDER)

    if isinstance(value, dict):
        return {key: _without_version(item, version) for key, item in value.items()}

    if isinstance(value, list):
        return [_without_version(item, version) for item in value]

    return value


# An extension built on `common` has `METADATA`, which also holds a prerelease's
# rev number. Any other extension has only the version in its manifest.
def _version() -> str:
    module = sys.modules[_module]
    metadata = getattr(module, "METADATA", None)

    if metadata is None:
        assert module.__file__ is not None
        manifest = Path(module.__file__).with_name("blender_manifest.toml").read_text(encoding="utf-8")

        return str(tomllib.loads(manifest)["version"])

    version = ".".join(str(part) for part in metadata["version"])

    return version if metadata["rev"] is None else f"{version}-rev{metadata['rev']}"


# An operator's own properties are on its RNA type, not on the class's `bl_rna`.
def _class_rna(cls: type) -> Any:
    if issubclass(cls, bpy.types.Operator):
        return operator(getattr(cls, "bl_idname")).get_rna_type()

    return getattr(cls, "bl_rna")


# Only the properties the extension defines. Those of the base struct,
# such as `Panel` or `PropertyGroup`, are Blender's own and are left out.
def struct_properties(rna: Any) -> dict[str, Any]:
    return _struct_properties(rna, set())


def appended_draws(menu: Any) -> list[str]:
    return [_qualified_name(draw) for draw in menu._dyn_ui_initialize() if draw.__module__.startswith(_module)]


# The name is relative to the extension's package, so a function in its root module has no module in front.
def _qualified_name(function: Any) -> str:
    relative = function.__module__.removeprefix(_module).removeprefix(".")

    return f"{relative}.{function.__name__}" if relative else function.__name__


def _struct_properties(rna: Any, seen: set[str]) -> dict[str, Any]:
    inherited = {prop.identifier for prop in rna.base.properties} if rna.base is not None else set()
    properties: dict[str, Any] = {}

    for prop in rna.properties:
        if prop.identifier == "rna_type" or prop.identifier in inherited:
            continue

        properties[prop.identifier] = _property(prop, seen)

    return properties


def _property(prop: Any, seen: set[str]) -> dict[str, Any]:
    entry: dict[str, Any] = {"type": prop.type, "name": prop.name}

    if prop.type in ("BOOLEAN", "INT", "FLOAT"):
        entry["default"] = _plain(prop.default_array) if getattr(prop, "is_array", False) else _plain(prop.default)

    if prop.type in ("INT", "FLOAT"):
        entry["range"] = [_plain(prop.hard_min), _plain(prop.hard_max)]
        entry["subtype"] = prop.subtype

    if prop.type == "STRING":
        entry["default"] = prop.default

    if prop.type == "ENUM":
        entry["items"] = [item.identifier for item in prop.enum_items]
        entry["default"] = sorted(prop.default_flag) if prop.is_enum_flag else prop.default

    if prop.type in ("POINTER", "COLLECTION"):
        target = prop.fixed_type
        entry["target"] = target.identifier

        if target.identifier not in seen and _is_property_group(target):
            seen.add(target.identifier)
            entry["properties"] = _struct_properties(target, seen)

    return entry


def _is_property_group(rna: Any) -> bool:
    base = rna.base

    while base is not None:
        if base.identifier == "PropertyGroup":
            return True

        base = base.base

    return False


# Floats are rounded, so a default stored as 0.1 in single precision compares equal across platforms.
def _plain(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 6)

    if isinstance(value, (set, frozenset)):
        return sorted(value)

    if isinstance(value, (list, tuple)) or hasattr(value, "__len__") and not isinstance(value, str):
        return [_plain(item) for item in value]

    return value


# These layout methods return a new layout, and these others only add an item to the layout.
NESTING_METHODS = {"row", "column", "box", "split", "grid_flow", "column_flow", "menu_pie"}
ITEM_METHODS = {"label", "separator", "separator_spacer", "template_icon"}

# Background Blender has no editors, so each editor's area and space
# are described here as a panel's context there would show them.
EDITORS: dict[str, dict[str, Any]] = {
    "IMAGE_EDITOR": {
        "area": {"type": "IMAGE_EDITOR", "ui_type": "UV"},
        "space": {"type": "IMAGE_EDITOR", "mode": "UV", "image": None},
    },
    "VIEW_3D": {"area": {"type": "VIEW_3D", "ui_type": "VIEW_3D"}, "space": {"type": "VIEW_3D"}},
    "NODE_EDITOR": {
        "area": {"type": "NODE_EDITOR", "ui_type": "ShaderNodeTree"},
        "space": {"type": "NODE_EDITOR", "tree_type": "ShaderNodeTree", "edit_tree": None},
    },
}


# Background Blender has no layout to draw into, so a draw function draws into this recorder instead. The recorder
# checks every property, operator, menu and list that is drawn against what is registered. Blender itself only
# shows a renamed or removed name as a missing row when the panel is open, so the recorder reports it.
#
# If `items` is given, each item drawn is also added to it, in the order drawn, so a test can compare what a user
# sees. A nested layout is added as one item that holds its own items, and the settings made on it, such as `enabled`.
class LayoutRecorder:
    _context: Any
    _problems: list[str]
    _where: str
    _items: list[Any] | None
    _settings: dict[str, Any]
    _active_indices: set[tuple[str, str]] | None

    # `active_indices` collects the setting that holds each list's active item, as its property group and name.
    def __init__(
        self,
        context: Any,
        problems: list[str],
        where: str,
        items: list[Any] | None = None,
        active_indices: set[tuple[str, str]] | None = None,
    ) -> None:
        self.__dict__["_context"] = context
        self.__dict__["_problems"] = problems
        self.__dict__["_where"] = where
        self.__dict__["_items"] = items
        self.__dict__["_settings"] = {}
        self.__dict__["_active_indices"] = active_indices

    def __getattr__(self, name: str) -> Any:
        if name in NESTING_METHODS:
            return partial(self._nested, name)

        if name in ITEM_METHODS:
            return partial(self._item, name)

        raise AttributeError(f"{self._where}: the recorder has no layout method {name}")

    # Each operator records the `operator_context` it is added with, so `operator_context` is left out of the settings.
    def __setattr__(self, name: str, value: Any) -> None:
        self.__dict__[name] = value

        if name != "operator_context":
            self._settings[name] = _plain(value)

    # A nested layout starts with the `operator_context` of its parent, as it does in Blender.
    def _nested(self, method: str, *arguments: Any, **options: Any) -> "LayoutRecorder":
        items: list[Any] | None = None if self._items is None else []
        layout = LayoutRecorder(self._context, self._problems, self._where, items, self._active_indices)

        if "operator_context" in self.__dict__:
            layout.__dict__["operator_context"] = self.__dict__["operator_context"]

        self._record(
            {"layout": method, **_plain_options(options), "settings": layout.recorded_settings(), "items": items},
        )

        return layout

    def _item(self, method: str, *arguments: Any, **options: Any) -> None:
        self._record({"item": method, **_plain_options(options)})

    def recorded_settings(self) -> dict[str, Any]:
        return self._settings

    def _record(self, item: dict[str, Any]) -> None:
        if self._items is not None:
            self._items.append(item)

    def prop(self, data: Any, name: str, **options: Any) -> None:
        self._check_property(data, name)
        self._record({"prop": name, "data": _rna_name(data), **_plain_options(options)})

    def prop_enum(self, data: Any, name: str, value: str, **options: Any) -> None:
        self._check_property(data, name)
        self._record({"prop_enum": name, "data": _rna_name(data), "value": value, **_plain_options(options)})

        if not _has_property(data, name):
            return

        if value not in {item.identifier for item in data.bl_rna.properties[name].enum_items}:
            self._problems.append(f"{self._where}: {name} has no item {value}")

    def prop_search(self, data: Any, name: str, search_data: Any, search_name: str, **options: Any) -> None:
        self._check_property(data, name)
        self._check_property(search_data, search_name)
        self._record({"prop_search": name, "data": _rna_name(data), **_plain_options(options)})

    def operator(self, idname: str, **options: Any) -> "OperatorRecorder":
        properties: dict[str, Any] | None = None if self._items is None else {}
        context = self.__dict__.get("operator_context")
        self._record({"operator": idname, **_plain_options(options), "context": context, "properties": properties})

        return OperatorRecorder(idname, self._problems, self._where, properties)

    def operator_menu_enum(self, idname: str, name: str, **options: Any) -> None:
        self._record({"operator_menu_enum": idname, "property": name, **_plain_options(options)})

        if not OperatorRecorder(idname, self._problems, self._where).has_property(name):
            self._problems.append(f"{self._where}: {idname} has no property {name}")

    def template_ID(self, data: Any, name: str, **options: Any) -> None:
        self._check_property(data, name)
        self._record({"template_ID": name, "data": _rna_name(data), **_plain_options(options)})

    def menu(self, idname: str, **options: Any) -> None:
        self._record({"menu": idname, **_plain_options(options)})

        if not hasattr(bpy.types, idname):
            self._problems.append(f"{self._where}: no menu {idname}")

    def popover(self, idname: str, **options: Any) -> None:
        self._record({"popover": idname, **_plain_options(options)})

        if not hasattr(bpy.types, idname):
            self._problems.append(f"{self._where}: no panel {idname}")

    # Each item in the list is drawn too, with the list's own `draw_item`.
    def template_list(
        self, list_type: str, list_id: str, data: Any, name: str, active_data: Any, active_name: str, **options: Any
    ) -> None:
        self._check_property(data, name)
        self._check_property(active_data, active_name)
        cls = getattr(bpy.types, list_type, None)

        if cls is None:
            self._problems.append(f"{self._where}: no list {list_type}")

            return

        drawer = plain_instance(cls)
        rows: list[Any] | None = None if self._items is None else []
        self._record({"template_list": list_type, "data": _rna_name(data), "property": name, "rows": rows})

        if self._active_indices is not None and active_data is not None:
            self._active_indices.add((active_data.bl_rna.identifier, active_name))

        for index, item in enumerate(getattr(data, name, ())):
            items: list[Any] | None = None if rows is None else []
            layout = LayoutRecorder(self._context, self._problems, f"{list_type}[{index}]", items, self._active_indices)
            drawer.draw_item(self._context, layout, data, item, 0, active_data, active_name, index)

            if rows is not None:
                rows.append(items)

    def _check_property(self, data: Any, name: str) -> None:
        if data is None:
            self._problems.append(f"{self._where}: {name} is drawn from None")
        elif not _has_property(data, name):
            self._problems.append(f"{self._where}: {data.bl_rna.identifier} has no property {name}")


# If a button sets a property its operator does not have, pressing the button fails, so the recorder reports it.
#
# If `values` is given, each property that is set is also added to it.
class OperatorRecorder:
    _problems: list[str]
    _where: str
    _properties: set[str]
    _values: dict[str, Any] | None

    def __init__(self, idname: str, problems: list[str], where: str, values: dict[str, Any] | None = None) -> None:
        self.__dict__["_problems"] = problems
        self.__dict__["_where"] = where
        self.__dict__["_properties"] = set()
        self.__dict__["_values"] = values

        try:
            self.__dict__["_properties"] = {prop.identifier for prop in operator(idname).get_rna_type().properties}
        except (AttributeError, KeyError, ValueError):
            problems.append(f"{where}: no operator {idname}")

    # An operator that was not found has already been reported, so its properties are not reported as well.
    def has_property(self, name: str) -> bool:
        return not self._properties or name in self._properties

    def __setattr__(self, name: str, value: Any) -> None:
        if not self.has_property(name):
            self._problems.append(f"{self._where}: the operator has no property {name}")

        if self._values is not None:
            self._values[name] = _plain(value)


def _has_property(data: Any, name: str) -> bool:
    return name in data.bl_rna.properties


def _rna_name(data: Any) -> str | None:
    return None if data is None else data.bl_rna.identifier


def _plain_options(options: dict[str, Any]) -> dict[str, Any]:
    return {name: _plain(value) for name, value in options.items()}


# Background Blender has no area or space, so this context gives a panel the
# area and space of its editor. Everything else is read from Blender's context.
class ContextProxy:
    def __init__(self, editor: str) -> None:
        description = EDITORS[editor]
        self.area = _Namespace(description["area"])
        self.space_data = _Namespace(description["space"])

    def __getattr__(self, name: str) -> Any:
        return getattr(CONTEXT, name)


class _Namespace:
    def __init__(self, values: dict[str, Any]) -> None:
        self.__dict__.update(values)


# Blender's UI classes cannot be created from Python, so a plain class is made with the same methods. Every extension
# class it inherits from is copied as well, so the copy keeps the same hierarchy, and `super()` still works in it.
def plain_class(cls: type) -> Any:
    return _plain_copy(cls, {})


def _plain_copy(cls: type, copies: dict[type, type]) -> type:
    if cls in copies:
        return copies[cls]

    bases = tuple(_plain_copy(base, copies) for base in cls.__bases__ if not _is_blender_class(base))
    members = {name: value for name, value in vars(cls).items() if not name.startswith("__")}
    copy = type(cls.__name__, bases or (object,), {})
    copies[cls] = copy

    for name, value in members.items():
        setattr(copy, name, _rebound(value, cls, copy))

    return copy


# Blender's own base classes are defined in `bpy_types` in 4.5 and in `_bpy_types` from 5.0.
def _is_blender_class(cls: type) -> bool:
    return cls is object or cls.__module__.startswith(("bpy", "_bpy"))


# A method that calls `super()` without arguments finds its class through a `__class__` cell.
# The cell holds the original class, so it is replaced by one that holds the copy of the class.
def _rebound(value: Any, original: type, copy: type) -> Any:
    if isinstance(value, (classmethod, staticmethod)):
        return type(value)(_rebound(value.__func__, original, copy))

    if isinstance(value, property):
        return property(*(_rebound(accessor, original, copy) for accessor in (value.fget, value.fset, value.fdel)))

    if not isinstance(value, FunctionType) or "__class__" not in value.__code__.co_freevars:
        return value

    cells = tuple(
        CellType(copy) if name == "__class__" and cell.cell_contents is original else cell
        for name, cell in zip(value.__code__.co_freevars, value.__closure__ or (), strict=True)
    )
    function = FunctionType(value.__code__, value.__globals__, value.__name__, value.__defaults__, cells)
    function.__kwdefaults__ = value.__kwdefaults__

    return function


# A plain copy of an operator has none of the properties Blender registers for
# it, so each one is set to its default before any of `properties` are set.
def plain_instance(cls: type, **properties: Any) -> Any:
    instance = plain_class(cls)()

    if issubclass(cls, bpy.types.Operator):
        for name, value in _operator_defaults(cls).items():
            setattr(instance, name, value)

    for name, value in properties.items():
        setattr(instance, name, value)

    return instance


# A collection property has no default to copy, so it is left out.
def _operator_defaults(cls: type) -> dict[str, Any]:
    defaults: dict[str, Any] = {}

    for prop in operator(getattr(cls, "bl_idname")).get_rna_type().properties:
        if prop.identifier == "rna_type" or prop.type == "COLLECTION":
            continue

        if prop.type == "POINTER":
            defaults[prop.identifier] = None
        elif prop.type == "ENUM" and prop.is_enum_flag:
            defaults[prop.identifier] = set(prop.default_flag)
        elif getattr(prop, "is_array", False):
            defaults[prop.identifier] = list(prop.default_array)
        else:
            defaults[prop.identifier] = prop.default

    return defaults


# The entries the extension appends to Blender's menus in `appended_to`, and every preferences tab, are drawn
# as well as its panels and menus. Menus have no editor of their own, so they are drawn as if in `menu_editor`.
def draw_everything(menu_editor: str = "VIEW_3D", appended_to: Sequence[Any] = ()) -> dict[str, Any]:
    problems: list[str] = []
    drawn: dict[str, Any] = {}

    for name, cls in addon_classes().items():
        if issubclass(cls, bpy.types.Panel):
            context = ContextProxy(getattr(cls, "bl_space_type"))
        elif issubclass(cls, bpy.types.Menu):
            context = ContextProxy(menu_editor)
        else:
            continue

        poll = getattr(cls, "poll", None)

        if poll is not None and not poll(context):
            drawn[name] = "hidden"
            continue

        drawer = plain_instance(cls)
        drawer.layout = LayoutRecorder(context, problems, name)
        drawn[name] = _draw(drawer.draw, context)

    for menu in appended_to:
        for draw in menu._dyn_ui_initialize():
            if not draw.__module__.startswith(_module):
                continue

            name = f"{menu.__name__} {draw.__name__}"
            holder = _Namespace({"layout": LayoutRecorder(CONTEXT, problems, name)})
            drawn[name] = _draw(draw, holder, ContextProxy(menu_editor))

    addon_preferences = preferences()
    tab_property = addon_preferences.bl_rna.properties.get("tab")
    tabs = [item.identifier for item in tab_property.enum_items] if tab_property is not None else [None]

    for tab in tabs:
        name = "preferences" if tab is None else f"preferences {tab}"

        if tab is not None:
            addon_preferences.tab = tab

        proxy = _PreferencesProxy(addon_preferences, LayoutRecorder(CONTEXT, problems, name))
        drawn[name] = _draw(type(addon_preferences).draw, proxy, CONTEXT)

    return {"drawn": drawn, "problems": problems}


# One panel or menu is drawn, and each item it draws is recorded, so a test can compare what a user
# sees with a snapshot. Menus have no editor of their own, so a menu is drawn as if in `menu_editor`.
def record_draw(cls: type, menu_editor: str = "VIEW_3D") -> dict[str, Any]:
    problems: list[str] = []
    items: list[Any] = []
    editor = getattr(cls, "bl_space_type") if issubclass(cls, bpy.types.Panel) else menu_editor
    context = ContextProxy(editor)
    layout = LayoutRecorder(context, problems, cls.__name__, items)
    poll = getattr(cls, "poll", None)

    if poll is not None and not poll(context):
        return {"state": "hidden", "items": items, "settings": {}, "problems": problems}

    drawer = plain_instance(cls)
    drawer.layout = layout
    state = _draw(drawer.draw, context)

    return {"state": state, "items": items, "settings": layout.recorded_settings(), "problems": problems}


# Any error a draw function raises is recorded as its result, for the test to report.
def _draw(draw: Callable[..., Any], *arguments: Any) -> str:
    try:
        draw(*arguments)
    except Exception as error:  # noqa: BLE001
        return f"{type(error).__name__}: {error}"

    return "drawn"


# The preferences draw from their own properties, so every attribute except `layout` is read from the real preferences.
class _PreferencesProxy:
    def __init__(self, preferences: Any, layout: LayoutRecorder) -> None:
        self.__dict__["_preferences"] = preferences
        self.__dict__["layout"] = layout

    def __getattr__(self, name: str) -> Any:
        return getattr(self._preferences, name)


# The extensions' modal operators add a timer that fires this often, and the driver waits as long between timer events.
TIMER_STEP = 1.0 / 30.0

# How long the driver waits for a modal operator to finish.
MODAL_SECONDS = 120.0


# Background Blender has no window, so timers and modal handlers cannot be added. This replaces
# the window manager in a modal operator's context, and records what the operator asked of it.
class WindowManagerRecorder:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def progress_begin(self, minimum: float, maximum: float) -> None:
        self.calls.append("progress_begin")

    def progress_update(self, value: float) -> None:
        if "progress_update" not in self.calls:
            self.calls.append("progress_update")

    def progress_end(self) -> None:
        self.calls.append("progress_end")

    def event_timer_add(self, step: float, window: Any = None) -> str:
        self.calls.append("event_timer_add")

        return "timer"

    def event_timer_remove(self, timer: Any) -> None:
        self.calls.append("event_timer_remove")

    def modal_handler_add(self, handler: Any) -> None:
        self.calls.append("modal_handler_add")

    def __getattr__(self, name: str) -> Any:
        return getattr(CONTEXT.window_manager, name)


# `window` is `None` for an operator that only runs on timer events. An operator driven in
# an editor, such as one that draws or reads the mouse, gets the window of that editor.
class ModalContext:
    def __init__(self, window: Any = None) -> None:
        self.window_manager = WindowManagerRecorder()
        self.window = window

    def __getattr__(self, name: str) -> Any:
        return getattr(CONTEXT, name)


# `position` is in the coordinates of the region the event is made in, such as the 3D Viewport's
# in `view_3d()`. The window coordinates are worked out from where that region is in the window.
class Event:
    def __init__(
        self,
        kind: str,
        value: str = "NOTHING",
        position: tuple[int, int] = (0, 0),
        shift: bool = False,
        ctrl: bool = False,
        alt: bool = False,
    ) -> None:
        region = CONTEXT.region
        self.type = kind
        self.value = value
        self.mouse_region_x, self.mouse_region_y = position
        self.mouse_x = position[0] + (region.x if region is not None else 0)
        self.mouse_y = position[1] + (region.y if region is not None else 0)
        self.shift = shift
        self.ctrl = ctrl
        self.alt = alt


# The size of the 3D Viewport's region differs between Blender versions, so a test finds
# where a point of the scene is in it with this instead of using fixed coordinates.
def region_position(location: Sequence[float]) -> tuple[int, int]:
    position = view3d_utils.location_3d_to_region_2d(CONTEXT.region, CONTEXT.space_data.region_3d, location)

    if position is None:
        raise ValueError(f"{tuple(location)} is behind the view")

    return round(position.x), round(position.y)


# Blender runs a modal operator by calling `invoke`, then `modal` on each timer event until
# the operator ends, and this does the same. If `escape_when` is given, Esc is pressed once,
# before the first timer event at which `escape_when` returns `True` for the operator.
def drive_modal(cls: type, escape_when: Callable[[Any], bool] | None = None, **properties: Any) -> dict[str, Any]:
    reports: list[list[Any]] = []
    instance = plain_instance(cls, **properties)

    def report(kinds: set[str], text: str) -> None:
        reports.append([sorted(kinds), text])

    instance.report = report
    context = ModalContext()
    result = instance.invoke(context, Event("NONE"))
    deadline = time.monotonic() + MODAL_SECONDS
    escaped = False

    while result == {"RUNNING_MODAL"} and time.monotonic() < deadline:
        if escape_when is not None and not escaped and escape_when(instance):
            result = instance.modal(context, Event("ESC", "PRESS"))
            escaped = True

            if result != {"RUNNING_MODAL"}:
                break

        time.sleep(TIMER_STEP)
        result = instance.modal(context, Event("TIMER"))

    return {"result": sorted(result), "reports": reports, "calls": context.window_manager.calls}


# `results` holds what `invoke` returned, then what `modal` returned for each event after it.
class ModalRun:
    def __init__(self, operator: Any, context: ModalContext) -> None:
        self.operator = operator
        self.results: list[list[str]] = []
        self.reports: list[list[Any]] = []
        self.calls = context.window_manager.calls
        self.drawn: list[list[Any]] = []
        self.handlers_left = 0

    def summary(self) -> dict[str, Any]:
        return {
            "results": self.results,
            "reports": self.reports,
            "calls": self.calls,
            "drawn": self.drawn,
            "handlers_left": self.handlers_left,
        }


# The first event goes to `invoke`, and each one after it to `modal`, until the operator stops running. This
# runs in `view_3d()` or another editor, whose window the operator gets. If `draw` is set, every draw callback
# the operator has added is called after each event with `recorded_drawing`, and `drawn` holds what each step
# drew. A draw handler the operator did not remove by the end is counted in `handlers_left`, then removed.
def drive_events(cls: type, events: Sequence[Event], draw: bool = False, **properties: Any) -> ModalRun:
    context = ModalContext(CONTEXT.window)
    run = ModalRun(plain_instance(cls, **properties), context)

    def report(kinds: set[str], text: str) -> None:
        run.reports.append([sorted(kinds), text])

    run.operator.report = report

    with _draw_handlers() as handlers:
        for index, event in enumerate(events):
            if index > 0 and run.results[-1] != ["RUNNING_MODAL"]:
                break

            callback = run.operator.invoke if index == 0 else run.operator.modal
            run.results.append(sorted(callback(context, event)))

            if draw:
                run.drawn.append([_draw_handler(*handler) for handler in handlers.values()])

        run.handlers_left = len(handlers)

    return run


# Any error a draw handler raises is recorded as its result, for the test to report.
def _draw_handler(function: Callable[..., Any], arguments: tuple[Any, ...]) -> Any:
    with recorded_drawing() as calls:
        try:
            function(*arguments)
        except Exception as error:  # noqa: BLE001
            return f"{type(error).__name__}: {error}"

    return calls


# Background Blender never calls a draw handler, so the handlers an operator adds are collected here instead. Each
# space type's `draw_handler_add` and `draw_handler_remove` are wrapped, and any handler left is removed at the end.
@contextmanager
def _draw_handlers() -> Generator[dict[Any, tuple[Callable[..., Any], tuple[Any, ...]]]]:
    handlers: dict[Any, tuple[Callable[..., Any], tuple[Any, ...]]] = {}
    spaces = [
        getattr(bpy.types, name)
        for name in dir(bpy.types)
        if name.startswith("Space") and hasattr(getattr(bpy.types, name), "draw_handler_add")
    ]
    originals = {space: (space.draw_handler_add, space.draw_handler_remove) for space in spaces}
    added: list[tuple[Any, Any, str]] = []

    for space, (add, remove) in originals.items():
        def wrapped_add(
            function: Any, arguments: Any, region: str, kind: str, add: Any = add, space: Any = space,
        ) -> Any:
            handle = add(function, arguments, region, kind)
            handlers[handle] = (function, tuple(arguments))
            added.append((space, handle, region))

            return handle

        def wrapped_remove(handle: Any, region: str, remove: Any = remove) -> None:
            handlers.pop(handle, None)
            remove(handle, region)

        space.draw_handler_add = wrapped_add
        space.draw_handler_remove = wrapped_remove

    try:
        yield handlers
    finally:
        for space, (add, remove) in originals.items():
            space.draw_handler_add = add
            space.draw_handler_remove = remove

        for space, handle, region in added:
            if handle in handlers:
                space.draw_handler_remove(handle, region)


# Background Blender has no GPU, so every `gpu` call raises, and `blf.draw` crashes Blender. While
# this runs, the extension's modules use recorders instead of `gpu`, `gpu_extras` and `blf`, and
# the list it gives holds each call made to them, with its arguments. Other `blf` calls, such as
# `blf.dimensions`, work without a GPU, so they are still made and their results are returned.
@contextmanager
def recorded_drawing() -> Generator[list[list[Any]]]:
    calls: list[list[Any]] = []
    replaced: list[tuple[dict[str, Any], str, Any]] = []
    modules = [module for name, module in list(sys.modules.items()) if name.startswith(_module)]

    # If a cached function makes a shader while drawing is recorded, the cached shader is
    # a recorder, so the extension's caches are cleared before recording and after it.
    _clear_caches(modules)

    for module in modules:
        namespace = vars(module)

        for name, value in list(namespace.items()):
            recorder = _drawing_recorder(value, calls)

            if recorder is not None:
                replaced.append((namespace, name, value))
                namespace[name] = recorder

    try:
        yield calls
    finally:
        for namespace, name, value in replaced:
            namespace[name] = value

        _clear_caches(modules)


def _drawing_recorder(value: Any, calls: list[list[Any]]) -> Any:
    name = getattr(value, "__name__", "")

    if isinstance(value, ModuleType) and name == "blf":
        return _Recorder(name, calls, value)

    if isinstance(value, ModuleType) and name.split(".")[0] in DRAWING_MODULES:
        return _Recorder(name, calls)

    if isinstance(value, FunctionType | BuiltinFunctionType) and value.__module__.split(".")[0] in DRAWING_MODULES:
        return _Recorder(name, calls)

    return None


def _clear_caches(modules: list[ModuleType]) -> None:
    for module in modules:
        for value in vars(module).values():
            if callable(getattr(value, "cache_clear", None)) and getattr(value, "__module__", "") == module.__name__:
                value.cache_clear()


DRAWING_MODULES = {"gpu", "gpu_extras"}

# These `blf` functions draw, so they are only recorded.
BLF_DRAWING = {"draw"}


class _Recorder:
    def __init__(self, name: str, calls: list[list[Any]], real: Any = None) -> None:
        self._name = name
        self._calls = calls
        self._real = real

    def __repr__(self) -> str:
        return self._name

    def __getattr__(self, name: str) -> Any:
        return _Recorder(f"{self._name}.{name}", self._calls, getattr(self._real, name, None))

    def __call__(self, *arguments: Any, **options: Any) -> Any:
        self._calls.append([self._name, [_argument(argument) for argument in arguments]])

        if self._real is not None and self._name.rsplit(".", 1)[-1] not in BLF_DRAWING:
            return self._real(*arguments, **options)

        return _Recorder(f"{self._name}()", self._calls)


def _argument(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, str)):
        return value

    if isinstance(value, float):
        return round(value, 4)

    if isinstance(value, dict):
        return {str(key): _argument(item) for key, item in value.items()}

    if isinstance(value, _Recorder):
        return repr(value)

    if hasattr(value, "__len__") and hasattr(value, "__getitem__"):
        return [_argument(item) for item in value]

    return type(value).__name__
