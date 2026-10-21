# ████████╗ ██████╗  ██████╗ ██╗     ██╗███╗   ██╗ ██████╗
# ╚══██╔══╝██╔═══██╗██╔═══██╗██║     ██║████╗  ██║██╔════╝
#    ██║   ██║   ██║██║   ██║██║     ██║██╔██╗ ██║██║  ███╗
#    ██║   ██║   ██║██║   ██║██║     ██║██║╚██╗██║██║   ██║
#    ██║   ╚██████╔╝╚██████╔╝███████╗██║██║ ╚████║╚██████╔╝
#    ╚═╝    ╚═════╝  ╚═════╝ ╚══════╝╚═╝╚═╝  ╚═══╝ ╚═════╝
# Extension Tooling: Shared formatting, checks and release tooling for Huge Menace's Blender extensions
# Copyright (C) 2026 Tristan S. & Ian J. (Huge Menace)
# ~~~


import bpy
import json
import time
import importlib
import addon_utils

from typing import Any
from types import ModuleType
from contextlib import contextmanager
from bpy.types import Area, Mesh, Object
from collections.abc import Callable, Generator, Sequence


ERROR_REPORTED = "ERROR_REPORTED"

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


# The snapshot holds what a user or a saved file can see: class names and their placement, every property's identifier,
# type, default and items, the preferences, and the add-on's handlers. Only the add-on knows which Blender types it adds
# properties to and which menus it appends to, so its tests add those with `struct_properties` and `appended_draws`.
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

    return {
        "classes": classes,
        "preferences": struct_properties(preferences().bl_rna),
        "handlers": handlers,
    }


# An operator's own properties are on its RNA type, not on the class's `bl_rna`.
def _class_rna(cls: type) -> Any:
    if issubclass(cls, bpy.types.Operator):
        return operator(getattr(cls, "bl_idname")).get_rna_type()

    return getattr(cls, "bl_rna")


# Only the properties the add-on defines. Those of the base struct, such
# as `Panel` or `PropertyGroup`, are Blender's own and are left out.
def struct_properties(rna: Any) -> dict[str, Any]:
    return _struct_properties(rna, set())


def appended_draws(menu: Any) -> list[str]:
    return [_qualified_name(draw) for draw in menu._dyn_ui_initialize() if draw.__module__.startswith(_module)]


# The name is relative to the add-on's package, so a function in its root module has no module in front.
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
class LayoutRecorder:
    _context: Any
    _problems: list[str]
    _where: str

    def __init__(self, context: Any, problems: list[str], where: str) -> None:
        self.__dict__["_context"] = context
        self.__dict__["_problems"] = problems
        self.__dict__["_where"] = where

    def __getattr__(self, name: str) -> Any:
        if name in NESTING_METHODS:
            return self._nested

        if name in ITEM_METHODS:
            return self._item

        raise AttributeError(f"{self._where}: the recorder has no layout method {name}")

    def _nested(self, *arguments: Any, **options: Any) -> "LayoutRecorder":
        return LayoutRecorder(self._context, self._problems, self._where)

    def _item(self, *arguments: Any, **options: Any) -> None:
        pass

    def prop(self, data: Any, name: str, **options: Any) -> None:
        self._check_property(data, name)

    def prop_enum(self, data: Any, name: str, value: str, **options: Any) -> None:
        self._check_property(data, name)

        if not _has_property(data, name):
            return

        if value not in {item.identifier for item in data.bl_rna.properties[name].enum_items}:
            self._problems.append(f"{self._where}: {name} has no item {value}")

    def prop_search(self, data: Any, name: str, search_data: Any, search_name: str, **options: Any) -> None:
        self._check_property(data, name)
        self._check_property(search_data, search_name)

    def operator(self, idname: str, **options: Any) -> "OperatorRecorder":
        return OperatorRecorder(idname, self._problems, self._where)

    def operator_menu_enum(self, idname: str, name: str, **options: Any) -> None:
        if not OperatorRecorder(idname, self._problems, self._where).has_property(name):
            self._problems.append(f"{self._where}: {idname} has no property {name}")

    def template_ID(self, data: Any, name: str, **options: Any) -> None:
        self._check_property(data, name)

    def menu(self, idname: str, **options: Any) -> None:
        if not hasattr(bpy.types, idname):
            self._problems.append(f"{self._where}: no menu {idname}")

    def popover(self, idname: str, **options: Any) -> None:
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

        for index, item in enumerate(getattr(data, name, ())):
            layout = LayoutRecorder(self._context, self._problems, f"{list_type}[{index}]")
            drawer.draw_item(self._context, layout, data, item, 0, active_data, active_name, index)

    def _check_property(self, data: Any, name: str) -> None:
        if data is None:
            self._problems.append(f"{self._where}: {name} is drawn from None")
        elif not _has_property(data, name):
            self._problems.append(f"{self._where}: {data.bl_rna.identifier} has no property {name}")


# If a button sets a property its operator does not have, pressing the button fails, so the recorder reports it.
class OperatorRecorder:
    _problems: list[str]
    _where: str
    _properties: set[str]

    def __init__(self, idname: str, problems: list[str], where: str) -> None:
        self.__dict__["_problems"] = problems
        self.__dict__["_where"] = where
        self.__dict__["_properties"] = set()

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


def _has_property(data: Any, name: str) -> bool:
    return name in data.bl_rna.properties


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


# Blender's UI classes cannot be created from Python, so a plain class is made with the same
# methods. The methods of the class and of every add-on class it inherits from are copied.
def plain_class(cls: type) -> Any:
    methods: dict[str, Any] = {}

    for base in reversed(cls.__mro__):
        if base.__module__.startswith("bpy"):
            continue

        methods.update({name: value for name, value in vars(base).items() if not name.startswith("__")})

    return type(cls.__name__, (), methods)


def plain_instance(cls: type) -> Any:
    return plain_class(cls)()


# The entries the add-on appends to Blender's menus in `appended_to`, and every preferences tab, are drawn as
# well as its panels and menus. Menus have no editor of their own, so they are drawn as if in `menu_editor`.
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


def _draw(draw: Callable[..., Any], *arguments: Any) -> str:
    try:
        draw(*arguments)
    except Exception as error:
        return f"{type(error).__name__}: {error}"

    return "drawn"


# The preferences draw from their own properties, so every attribute except `layout` is read from the real preferences.
class _PreferencesProxy:
    def __init__(self, preferences: Any, layout: LayoutRecorder) -> None:
        self.__dict__["_preferences"] = preferences
        self.__dict__["layout"] = layout

    def __getattr__(self, name: str) -> Any:
        return getattr(self._preferences, name)


# The add-ons' modal operators add a timer that fires this often, and the driver waits as long between timer events.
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


class ModalContext:
    def __init__(self) -> None:
        self.window_manager = WindowManagerRecorder()
        self.window = None

    def __getattr__(self, name: str) -> Any:
        return getattr(CONTEXT, name)


class Event:
    def __init__(self, kind: str, value: str = "NOTHING") -> None:
        self.type = kind
        self.value = value


# Blender runs a modal operator by calling `invoke`, then `modal` on each timer event until
# the operator ends, and this does the same. If `escape_when` is given, Esc is pressed once,
# before the first timer event at which `escape_when` returns `True` for the operator.
def drive_modal(cls: type, escape_when: Callable[[Any], bool] | None = None, **properties: Any) -> dict[str, Any]:
    reports: list[list[Any]] = []
    instance = plain_instance(cls)

    def report(kinds: set[str], text: str) -> None:
        reports.append([sorted(kinds), text])

    instance.report = report

    for name, value in properties.items():
        setattr(instance, name, value)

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
