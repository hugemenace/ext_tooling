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
import difflib
import traceback

from typing import Any
from pathlib import Path
from contextlib import contextmanager
from collections.abc import Callable, Generator


sys.path.insert(0, str(Path(__file__).parent))

import blender_scenes as scenes  # noqa: E402


# Blender's own menus are drawn as if in the editor their name starts with, and any other menu as if in the 3D Viewport.
MENU_EDITORS = {"VIEW3D": "VIEW_3D", "IMAGE": "IMAGE_EDITOR", "NODE": "NODE_EDITOR"}


def main() -> None:
    *_, module, output = sys.argv

    try:
        with _recorded_registration():
            scenes.start(module, output)

        document = _document()
    except Exception:  # noqa: BLE001
        # Any error is written to the output, so the command can report it with its traceback.
        Path(output).write_text(json.dumps({"error": traceback.format_exc()}), encoding="utf-8")

        return

    Path(output).write_text(json.dumps(document), encoding="utf-8")


# The classes the extension registers, in the order it registers them.
REGISTERED: list[type] = []


# Blender lists panels and subpanels in the order they were registered, which only the registration itself shows.
@contextmanager
def _recorded_registration() -> Generator[None]:
    register = bpy.utils.register_class

    def record(cls: type) -> None:
        register(cls)
        REGISTERED.append(cls)

    bpy.utils.register_class = record

    try:
        yield
    finally:
        bpy.utils.register_class = register


def _document() -> dict[str, Any]:
    classes = _in_registration_order(scenes.addon_classes())
    preferences = scenes.preferences()
    structs = {cls.bl_rna.identifier: _struct(cls.bl_rna) for cls in _property_groups()}

    if preferences is not None:
        structs[preferences.bl_rna.identifier] = _struct(preferences.bl_rna)

    attachments = _attachments(set(structs))
    instances = _instances(attachments, preferences)
    _use_initial_values(structs, instances)
    panels = {name: cls for name, cls in classes.items() if issubclass(cls, bpy.types.Panel)}
    menus = {name: cls for name, cls in classes.items() if issubclass(cls, bpy.types.Menu)}
    appended = _appended_functions()
    tabs = _tabs(preferences)
    targets: dict[str, Callable[[], dict[str, Any]]] = {}

    for name, cls in panels.items():
        context = scenes.ContextProxy(getattr(cls, "bl_space_type"))
        targets[f"panel {name}"] = _drawer(cls, "draw", context)

        if hasattr(scenes.plain_class(cls), "draw_header"):
            targets[f"header {name}"] = _drawer(cls, "draw_header", context)

    for name, cls in menus.items():
        targets[f"menu {name}"] = _drawer(cls, "draw", scenes.ContextProxy("VIEW_3D"))

    for name, functions in appended.items():
        for index, function in enumerate(functions):
            targets[f"appended {name} {index}"] = _appended_drawer(name, function)

    for tab in tabs:
        targets[f"tab {tab}"] = _tab_drawer(preferences, tab)

    drawn = _explore(targets, instances)

    return {
        "blender": bpy.app.version_string,
        "operators": {
            getattr(cls, "bl_idname"): _operator(cls)
            for cls in classes.values()
            if issubclass(cls, bpy.types.Operator)
        },
        "panels": {name: _panel(name, cls, drawn) for name, cls in panels.items()},
        "menus": {
            name: {"label": getattr(cls, "bl_label", ""), **drawn[f"menu {name}"]} for name, cls in menus.items()
        },
        "appended": {
            name: {
                "label": getattr(getattr(bpy.types, name), "bl_label", ""),
                "draws": [
                    {"function": function.__name__, **drawn[f"appended {name} {index}"]}
                    for index, function in enumerate(functions)
                ],
            }
            for name, functions in appended.items()
        },
        "structs": structs,
        "attachments": attachments,
        "preferences": (
            None
            if preferences is None
            else {
                "struct": preferences.bl_rna.identifier,
                "tabs": {tab: drawn[f"tab {tab}"]["items"] for tab in tabs},
            }
        ),
        "keymaps": _keymaps(),
    }


# A class registered again, such as by a reload, keeps its first place.
def _in_registration_order(classes: dict[str, type]) -> dict[str, type]:
    positions: dict[type, int] = {}

    for index, cls in enumerate(REGISTERED):
        positions.setdefault(cls, index)

    return dict(sorted(classes.items(), key=lambda item: positions.get(item[1], len(positions))))


# A setting's declared default can differ from the value it starts with, such as a setting computed from another
# one by its getter. So each default is replaced by the value an instance of the setting's property group starts
# with, where the extension has one before anything is changed. Each property group's first instance is read.
def _use_initial_values(structs: dict[str, dict[str, Any]], instances: list[Any]) -> None:
    read: set[str] = set()

    for instance in instances:
        identifier = instance.bl_rna.identifier

        if identifier in read:
            continue

        read.add(identifier)
        properties = structs.get(identifier, {})

        for prop in _own_properties(instance):
            entry = properties.get(prop.identifier)

            if entry is None or "default" not in entry or getattr(prop, "is_array", False):
                continue

            value = getattr(instance, prop.identifier)
            entry["default"] = sorted(value) if isinstance(value, set) else _plain(value)


# Blender does not add a registered property group to `bpy.types`, so the extension's are found among the subclasses.
def _property_groups() -> list[type]:
    module = scenes.module_name()
    found: list[type] = []
    pending: list[type] = [bpy.types.PropertyGroup]

    while pending:
        cls = pending.pop()
        pending.extend(cls.__subclasses__())

        if cls.__module__.startswith(module) and hasattr(cls, "bl_rna"):
            found.append(cls)

    return sorted(found, key=lambda cls: str(getattr(cls, "bl_rna").identifier))


def _operator(cls: type) -> dict[str, Any]:
    rna = scenes.operator(getattr(cls, "bl_idname")).get_rna_type()

    return {
        "label": getattr(cls, "bl_label", ""),
        "description": getattr(cls, "bl_description", ""),
        "options": sorted(getattr(cls, "bl_options", ())),
        "properties": _struct(rna),
    }


def _panel(name: str, cls: type, drawn: dict[str, dict[str, Any]]) -> dict[str, Any]:
    entry = {
        "label": getattr(cls, "bl_label", ""),
        "space": getattr(cls, "bl_space_type"),
        "region": getattr(cls, "bl_region_type"),
        "category": getattr(cls, "bl_category", None),
        "parent": getattr(cls, "bl_parent_id", None),
        "order": getattr(cls, "bl_order", 0),
        "options": sorted(getattr(cls, "bl_options", ())),
    }

    if f"header {name}" in drawn:
        entry["header"] = drawn[f"header {name}"]

    return {**entry, **drawn[f"panel {name}"]}


def _drawer(cls: type, method: str, context: Any) -> Callable[[], dict[str, Any]]:
    return lambda: _drawn(cls, method, context)


# A panel or menu is drawn even if its poll fails, so its layout is still documented. If drawing it needs a
# context that the empty scene does not have, its draw function raises, and the error is recorded instead.
def _drawn(cls: type, method: str, context: Any) -> dict[str, Any]:
    poll = getattr(cls, "poll", None)
    items: list[Any] = []
    drawer = scenes.plain_instance(cls)
    drawer.layout = scenes.LayoutRecorder(context, [], cls.__name__, items, ACTIVE_INDICES)
    polls = None

    try:
        polls = poll is None or bool(poll(context))
        getattr(drawer, method)(context)
        error = None
    except Exception as exception:  # noqa: BLE001
        # A poll or draw function that needs a context the empty scene does not have can raise any error.
        error = f"{type(exception).__name__}: {exception}"

    return {"polls": polls, "items": items, "error": error}


# Blender keeps the draw functions appended to one of its menus, panels or headers in `_draw_funcs` on its `draw`.
def _appended_functions() -> dict[str, list[Any]]:
    appended: dict[str, list[Any]] = {}
    module = scenes.module_name()

    for name in sorted(dir(bpy.types)):
        cls = getattr(bpy.types, name, None)
        functions = getattr(getattr(cls, "draw", None), "_draw_funcs", None) or []
        ours = [function for function in functions if getattr(function, "__module__", "").startswith(module)]

        if ours:
            appended[name] = ours

    return appended


def _appended_drawer(name: str, function: Any) -> Callable[[], dict[str, Any]]:
    editor = MENU_EDITORS.get(name.split("_")[0], "VIEW_3D")

    def draw() -> dict[str, Any]:
        items: list[Any] = []
        holder = _Holder(
            scenes.LayoutRecorder(scenes.ContextProxy(editor), [], function.__name__, items, ACTIVE_INDICES),
        )

        try:
            function(holder, scenes.ContextProxy(editor))
            error = None
        except Exception as exception:  # noqa: BLE001
            # A draw function that needs a context the empty scene does not have can raise any error.
            error = f"{type(exception).__name__}: {exception}"

        return {"items": items, "error": error}

    return draw


class _Holder:
    def __init__(self, layout: Any) -> None:
        self.layout = layout


# An extension adds its settings to a Blender data-block, such as `scene.uven`, with a pointer to
# one of its property groups. Each data-block type is searched for a pointer to one of `structs`.
def _attachments(structs: set[str]) -> dict[str, dict[str, str]]:
    attachments: dict[str, dict[str, str]] = {}

    for name in sorted(dir(bpy.types)):
        cls = getattr(bpy.types, name, None)

        if not isinstance(cls, type) or not issubclass(cls, bpy.types.ID):
            continue

        rna: Any = cls.bl_rna

        for prop in rna.properties:
            if prop.type == "POINTER" and prop.fixed_type.identifier in structs:
                attachments.setdefault(rna.identifier, {})[prop.identifier] = prop.fixed_type.identifier

    return attachments


# The preferences draw from their own properties, so every attribute except `layout` is read from the real preferences.
class _PreferencesProxy:
    def __init__(self, preferences: Any, layout: Any) -> None:
        self.__dict__["_preferences"] = preferences
        self.__dict__["layout"] = layout

    def __getattr__(self, name: str) -> Any:
        return getattr(self._preferences, name)


# Preferences with a `tab` property are drawn once for each tab.
def _tabs(preferences: Any) -> list[str]:
    if preferences is None:
        return []

    tab_property = preferences.bl_rna.properties.get("tab")

    return [item.identifier for item in tab_property.enum_items] if tab_property is not None else [""]


def _tab_drawer(preferences: Any, tab: str) -> Callable[[], dict[str, Any]]:
    def draw() -> dict[str, Any]:
        if tab:
            preferences.tab = tab

        items: list[Any] = []
        proxy = _PreferencesProxy(
            preferences, scenes.LayoutRecorder(scenes.CONTEXT, [], "preferences", items, ACTIVE_INDICES),
        )
        type(preferences).draw(proxy, scenes.CONTEXT)

        return {"items": items}

    return draw


# A panel only draws some of its items in some states, such as a setting that only applies in one mode. So
# everything is drawn in the default state, then in a fuller state, in which every list has an item and
# every set of options has every option on, then with each of the extension's settings changed in turn from
# each of the two. The drawings are merged, the fuller one first, since it draws the most in the order the
# panel draws it. Each item records the states it was drawn in, and `_resolve` turns those into its `when`.
FULLER = {"state": "fuller"}

# The setting that holds each list's active item, as each drawing finds it. The fuller state
# sets a number that is 0 to 1, which selects no item in a list of one. So each list's index
# is kept at its default, and is never changed, since it only selects another item.
ACTIVE_INDICES: set[tuple[str, str]] = set()


def _explore(
    targets: dict[str, Callable[[], dict[str, Any]]],
    instances: list[Any],
) -> dict[str, dict[str, Any]]:
    drawn = {key: draw() for key, draw in targets.items()}
    default_drawings = {key: _signature(value["items"]) for key, value in drawn.items()}

    for value in drawn.values():
        for item in value["items"]:
            _record(item, ("default", None))

    default = _snapshot(instances)

    for instance in instances:
        _fill(instance)

    # A list that only the fuller state draws is only found by drawing it, so its index is reset after that drawing.
    for draw in targets.values():
        draw()

    _reset_active_indices(_instances_below(instances))
    fuller_drawings: dict[str, str] = {}

    for key, draw in targets.items():
        items = draw()["items"]
        fuller_drawings[key] = _signature(items)
        _merge(drawn[key]["items"], items, ("fuller", None))

    _vary(drawn, targets, _instances_below(instances), "fuller change", fuller_drawings)
    _restore(default)
    _vary(drawn, targets, instances, "default change", default_drawings)

    for value in drawn.values():
        _resolve(value["items"])

    return drawn


def _reset_active_indices(instances: list[Any]) -> None:
    for instance in instances:
        for prop in _own_properties(instance):
            if (instance.bl_rna.identifier, prop.identifier) in ACTIVE_INDICES:
                setattr(instance, prop.identifier, prop.default)


# Most changes draw the same as the state they are made from, such as a pie menu slot's operator on every panel but
# the pie menu. Such a drawing records nothing new, so it is compared with `unchanged` and only merged if it differs.
def _vary(
    drawn: dict[str, dict[str, Any]],
    targets: dict[str, Callable[[], dict[str, Any]]],
    instances: list[Any],
    phase: str,
    unchanged: dict[str, str],
) -> None:
    for instance in instances:
        for prop in _variable_properties(instance):
            for value in _alternatives(instance, prop):
                when = {"struct": instance.bl_rna.identifier, "property": prop.identifier, "value": _plain(value)}

                with _changed(instance, prop, value) as changed:
                    if not changed:
                        continue

                    for key, draw in targets.items():
                        items = draw()["items"]

                        if _signature(items) != unchanged[key]:
                            _merge(drawn[key]["items"], items, (phase, when))


def _signature(items: list[Any]) -> str:
    return json.dumps(items, sort_keys=True, default=str)


# The default state is saved before the fuller state is made, and restored
# after it, so that each change is also made from the default state.
def _snapshot(instances: list[Any]) -> list[tuple[Any, Any, Any]]:
    saved: list[tuple[Any, Any, Any]] = []

    for instance in instances:
        for prop in _variable_properties(instance):
            value = getattr(instance, prop.identifier)

            if prop.type == "COLLECTION":
                saved.append((instance, prop, len(value)))
            elif not getattr(prop, "is_array", False) and prop.type != "POINTER":
                saved.append((instance, prop, set(value) if isinstance(value, set) else value))

    return saved


def _restore(saved: list[tuple[Any, Any, Any]]) -> None:
    for instance, prop, value in saved:
        if prop.type == "COLLECTION":
            collection = getattr(instance, prop.identifier)

            while len(collection) > value:
                collection.remove(len(collection) - 1)
            continue

        try:
            setattr(instance, prop.identifier, value)
        except (TypeError, ValueError, AttributeError, RuntimeError):
            continue


# The settings the extension keeps on Blender's data, such as `scene.uven`, and its preferences.
def _instances(attachments: dict[str, dict[str, str]], preferences: Any) -> list[Any]:
    context = scenes.CONTEXT
    obj = context.active_object
    candidates = [context.scene, context.window_manager, obj, getattr(obj, "data", None), context.scene.world]
    roots = [
        getattr(candidate, name)
        for candidate in candidates
        if candidate is not None
        for name in attachments.get(candidate.bl_rna.identifier, {})
    ]

    return _instances_below([*roots, *([preferences] if preferences is not None else [])])


# Each instance, and every property group below it, through pointers and the items of collections.
def _instances_below(roots: list[Any]) -> list[Any]:
    found: list[Any] = []
    pending = list(roots)

    while pending:
        instance = pending.pop(0)

        if any(instance == existing for existing in found):
            continue

        found.append(instance)

        for prop in _own_properties(instance):
            if prop.type == "POINTER" and _is_property_group(prop.fixed_type):
                child = getattr(instance, prop.identifier)

                if child is not None:
                    pending.append(child)
            elif prop.type == "COLLECTION" and _is_property_group(prop.fixed_type):
                pending.extend(getattr(instance, prop.identifier))

    return found


def _own_properties(instance: Any) -> list[Any]:
    rna = instance.bl_rna
    inherited = {prop.identifier for prop in rna.base.properties} if rna.base is not None else set()

    return [prop for prop in rna.properties if prop.identifier != "rna_type" and prop.identifier not in inherited]


def _is_property_group(rna: Any) -> bool:
    base = rna.base

    while base is not None:
        if base.identifier == "PropertyGroup":
            return True

        base = base.base

    return False


# The preferences' tab is drawn tab by tab already, so it is not changed, and neither is a list's index.
def _variable_properties(instance: Any) -> list[Any]:
    return [
        prop
        for prop in _own_properties(instance)
        if (prop.type == "COLLECTION" or not prop.is_readonly)
        and not (prop.identifier == "tab" and isinstance(instance, bpy.types.AddonPreferences))
        and (instance.bl_rna.identifier, prop.identifier) not in ACTIVE_INDICES
    ]


# A setting with more choices than this picks a value, such as the operator a pie
# menu slot runs, rather than a mode that changes what is drawn. Trying each of
# its choices would multiply the drawings for no new items, so it is not changed.
MOST_CHOICES = 16


def _alternatives(instance: Any, prop: Any) -> list[Any]:
    if prop.type == "COLLECTION":
        return ["ITEM"] if _is_property_group(prop.fixed_type) else []

    if getattr(prop, "is_array", False) or prop.type == "POINTER":
        return []

    current = getattr(instance, prop.identifier)

    if prop.type == "BOOLEAN":
        return [not current]

    if prop.type == "ENUM":
        items = [item.identifier for item in prop.enum_items]

        if prop.is_enum_flag:
            return [{item} for item in items]

        return [item for item in items if item != current] if len(items) <= MOST_CHOICES else []

    if prop.type in ("INT", "FLOAT"):
        value = 1 if current == 0 else 0

        return [value] if prop.hard_min <= value <= prop.hard_max else []

    if prop.type == "STRING":
        return ["example" if current == "" else ""]

    return []


# A collection gets one item for the change. Any other setting is set to the value. If
# Blender refuses the value, or the setting's update function fails, the change is skipped.
@contextmanager
def _changed(instance: Any, prop: Any, value: Any) -> Generator[bool]:
    name = prop.identifier

    if prop.type == "COLLECTION":
        collection = getattr(instance, name)
        collection.add()

        try:
            yield True
        finally:
            collection.remove(len(collection) - 1)

        return

    previous = getattr(instance, name)
    previous = set(previous) if isinstance(previous, set) else previous

    try:
        setattr(instance, name, value)
    except (TypeError, ValueError, AttributeError, RuntimeError):
        yield False

        return

    try:
        yield True
    finally:
        try:
            setattr(instance, name, previous)
        except (TypeError, ValueError, AttributeError, RuntimeError):
            pass


# The fuller state gives every empty list an item, turns on every option of each set
# of options, fills every empty text setting, and sets every number that is 0 to 1.
def _fill(instance: Any) -> None:
    for prop in _variable_properties(instance):
        name = prop.identifier

        try:
            if prop.type == "COLLECTION" and _is_property_group(prop.fixed_type):
                collection = getattr(instance, name)

                if len(collection) == 0:
                    _fill(collection.add())
            elif prop.type == "ENUM" and prop.is_enum_flag:
                setattr(instance, name, {item.identifier for item in prop.enum_items})
            elif prop.type == "STRING" and getattr(instance, name) == "":
                setattr(instance, name, "example")
            elif prop.type in ("INT", "FLOAT") and not prop.is_array and getattr(instance, name) == 0:
                if prop.hard_min <= 1 <= prop.hard_max:
                    setattr(instance, name, 1)
        except (TypeError, ValueError, AttributeError, RuntimeError):
            continue


# Items are matched by what they draw, and a nested layout by its kind and its first item. The settings of a layout,
# such as `enabled`, and the icon of an item, such as a toggle's, change between states, so they are not compared.
UNCOMPARED = {"settings", "rows", "items", "when", "_seen", "icon"}


def _key(item: dict[str, Any]) -> str:
    if "layout" in item:
        children = item.get("items") or []

        return f"layout {item['layout']} {_key(children[0]) if children else ''}"

    return json.dumps({key: value for key, value in item.items() if key not in UNCOMPARED}, sort_keys=True)


# The items of `drawn` that `merged` does not have are added to it, after the item before them. Every
# item of `drawn` records `state`: the phase it was drawn in, and the change it was drawn after, if any.
#
# A nested layout can start with a different item in another state, such as a grid of buttons for only the maps that
# were baked. So a nested layout with no match is merged into a layout of the same kind that shares an item with it.
def _merge(merged: list[Any], drawn: list[Any], state: tuple[str, dict[str, Any] | None]) -> None:
    matcher = difflib.SequenceMatcher(None, [_key(item) for item in merged], [_key(item) for item in drawn], False)
    matched = {id(merged[low + offset]) for low, _, size in matcher.get_matching_blocks() for offset in range(size)}
    result: list[Any] = []

    for tag, low, high, drawn_low, drawn_high in matcher.get_opcodes():
        result.extend(merged[low:high])

        if tag == "equal":
            for old, new in zip(merged[low:high], drawn[drawn_low:drawn_high], strict=True):
                _merge_into(old, new, state)
        elif tag in ("insert", "replace"):
            for new in drawn[drawn_low:drawn_high]:
                twin = _twin(merged, new, matched)

                if twin is None:
                    _record(new, state)
                    result.append(new)
                else:
                    matched.add(id(twin))
                    _merge_into(twin, new, state)

    merged[:] = result


def _merge_into(old: dict[str, Any], new: dict[str, Any], state: tuple[str, dict[str, Any] | None]) -> None:
    old.setdefault("_seen", []).append(state)

    if old.get("items") is not None and new.get("items") is not None:
        _merge(old["items"], new["items"], state)


def _twin(merged: list[Any], new: dict[str, Any], matched: set[int]) -> dict[str, Any] | None:
    if "layout" not in new:
        return None

    leaves = _leaves(new)

    return next(
        (
            old
            for old in merged
            if id(old) not in matched and old.get("layout") == new["layout"] and leaves & _leaves(old)
        ),
        None,
    )


def _leaves(item: dict[str, Any]) -> set[str]:
    if "layout" not in item:
        return {_key(item)}

    return {leaf for child in item.get("items") or [] for leaf in _leaves(child)}


def _record(item: dict[str, Any], state: tuple[str, dict[str, Any] | None]) -> None:
    item["_seen"] = [state]

    for child in item.get("items") or []:
        _record(child, state)


# An item drawn in the default state is always drawn, so it has no `when`. Otherwise, its `when` is
# each change from the default state it was drawn after. If there are none, it is the fuller state,
# if it was drawn there, and otherwise each change from the fuller state it was drawn after. An
# item nested in another is only given a `when` that differs from the one it is nested in.
def _resolve(items: list[Any], parent: list[dict[str, Any]] | None = None) -> None:
    for item in items:
        seen = item.pop("_seen", [])
        phases = {phase for phase, _ in seen}
        changes = {"default change": [], "fuller change": []}

        for phase, when in seen:
            if when is not None and when not in changes[phase]:
                changes[phase].append(when)

        if "default" in phases:
            when = None
        elif changes["default change"]:
            when = changes["default change"]
        elif "fuller" in phases:
            when = [FULLER]
        else:
            when = changes["fuller change"] or None

        if when is not None and when != parent:
            item["when"] = when

        _resolve(item.get("items") or [], when or parent)


# The extension's keymap items are in the add-on key configuration. Only the properties a keymap item sets are listed.
def _keymaps() -> list[dict[str, Any]]:
    keyconfig = scenes.CONTEXT.window_manager.keyconfigs.addon
    items: list[dict[str, Any]] = []
    operators = set(scenes.operator_classes())
    menus = {name for name, cls in scenes.addon_classes().items() if issubclass(cls, bpy.types.Menu)}

    for keymap in keyconfig.keymaps if keyconfig is not None else []:
        for item in keymap.keymap_items:
            values = _set_properties(item.properties)

            if item.idname not in operators and values.get("name") not in menus:
                continue

            items.append(
                {
                    "keymap": keymap.name,
                    "space": keymap.space_type,
                    "idname": item.idname,
                    "type": item.type,
                    "value": item.value,
                    "modifiers": [name for name in ("ctrl", "shift", "alt", "oskey") if getattr(item, name)],
                    "active": item.active,
                    "properties": values,
                },
            )

    return items


def _set_properties(properties: Any) -> dict[str, Any]:
    if properties is None:
        return {}

    return {
        prop.identifier: _plain(getattr(properties, prop.identifier))
        for prop in properties.bl_rna.properties
        if prop.identifier != "rna_type" and properties.is_property_set(prop.identifier)
    }


def _struct(rna: Any) -> dict[str, Any]:
    inherited = {prop.identifier for prop in rna.base.properties} if rna.base is not None else set()

    return {
        prop.identifier: _property(prop)
        for prop in rna.properties
        if prop.identifier != "rna_type" and prop.identifier not in inherited
    }


def _property(prop: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {"type": prop.type, "name": prop.name, "description": prop.description}

    if prop.is_hidden:
        entry["hidden"] = True

    if prop.type in ("BOOLEAN", "INT", "FLOAT"):
        entry["default"] = _plain(prop.default_array) if prop.is_array else _plain(prop.default)
        entry["subtype"] = prop.subtype

    if prop.type in ("INT", "FLOAT"):
        entry["range"] = [_plain(prop.hard_min), _plain(prop.hard_max)]
        entry["soft_range"] = [_plain(prop.soft_min), _plain(prop.soft_max)]

    if prop.type == "FLOAT":
        entry["unit"] = prop.unit
        entry["precision"] = prop.precision

    if prop.type == "STRING":
        entry["default"] = prop.default
        entry["subtype"] = prop.subtype

    if prop.type == "ENUM":
        entry["items"] = [
            {"id": item.identifier, "name": item.name, "description": item.description, "icon": item.icon}
            for item in prop.enum_items
        ]
        entry["flag"] = prop.is_enum_flag
        entry["default"] = sorted(prop.default_flag) if prop.is_enum_flag else prop.default

    if prop.type in ("POINTER", "COLLECTION"):
        entry["target"] = prop.fixed_type.identifier

    return entry


# Floats are rounded, so a default stored in single precision, such as 0.1, is written as it was declared.
def _plain(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 6)

    if isinstance(value, (set, frozenset)):
        return sorted(value)

    if isinstance(value, str) or not hasattr(value, "__len__"):
        return value

    return [_plain(item) for item in value]


main()
