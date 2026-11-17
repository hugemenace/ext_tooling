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
import math
import ctypes
import tempfile
import traceback
import addon_utils

from typing import Any
from pathlib import Path
from dataclasses import dataclass
from collections.abc import Callable
from collections.abc import Iterator


BASE_PROPERTIES = frozenset({"rna_type", "bl_idname", "name"})

# If its soft range allows it, a number preference is changed by this amount.
STEP = 1

# If a float has a narrow range, such as a 0 to 1 factor, it is set to one of these
# fractions of the range instead. These fractions are unlikely to be a default value.
FRACTIONS = (0.37, 0.63)

# Blender stores floats in single precision, so values this close are treated as equal.
TOLERANCE = 1e-6

# Blender's C code buffers its output, so the C library's buffers are flushed before and after each
# capture. `ctypes.CDLL(None)` does not work on Windows, so only Python's buffers are flushed there.
LIBC = ctypes.CDLL(None) if os.name == "posix" else None


class SmokeError(Exception):
    pass


@dataclass(frozen=True)
class Registrations:
    classes: frozenset[str]
    handlers: dict[str, int]
    keymap_items: int
    properties: dict[str, frozenset[str]]


def main() -> None:
    *_, mode, module, directory = sys.argv
    state = Path(directory)
    problems: list[str] = []
    preferences = 0

    try:
        if mode == "change":
            preferences = _change_run(module, state / "expected.json", problems)
        else:
            preferences = _verify_run(module, state / "expected.json", problems)
    except SmokeError as error:
        problems.append(str(error))

    result = {"blender": bpy.app.version_string, "preferences": preferences, "problems": problems}
    (state / f"{mode}.json").write_text(json.dumps(result), encoding="utf-8")


def _change_run(module: str, expected: Path, problems: list[str]) -> int:
    before = _registrations()
    _enable(module)
    _disable(module)
    problems.extend(_leaks(before, _registrations()))
    _enable(module)
    preferences = _preferences(module)
    values: dict[str, Any] | None = None
    changed = 0

    if preferences is not None:
        changed = _change(preferences)
        values = _snapshot(preferences)

    expected.write_text(json.dumps({"changed": changed, "values": values}), encoding="utf-8")
    _disable(module)
    problems.extend(_leaks(before, _registrations()))

    return changed


def _verify_run(module: str, expected: Path, problems: list[str]) -> int:
    saved = json.loads(expected.read_text(encoding="utf-8"))
    before = _registrations()
    _enable(module)
    preferences = _preferences(module)

    if saved["values"] is not None and preferences is None:
        problems.append("The extension's preferences disappeared after a restart")
    elif saved["values"] is not None and preferences is not None:
        problems.extend(_differences(saved["values"], _snapshot(preferences), "preferences"))

    _disable(module)
    problems.extend(_leaks(before, _registrations()))

    return saved["changed"]


def _enable(module: str) -> None:
    errors: list[BaseException] = []

    def enable() -> None:
        # The stubs type `handle_error` as taking no arguments, but Blender passes it the exception.
        addon_utils.enable(module, default_set=True, handle_error=errors.append)  # pyright: ignore[reportArgumentType]

    output = _captured(enable)

    if errors:
        raise SmokeError(f"Enabling the extension failed:\n{_traceback(errors[0])}")

    if module not in _addons():
        printed = f"Blender printed:\n{output}" if output else "Blender printed nothing"
        raise SmokeError(f"Enabling the extension failed without an error. {printed}")

    if output:
        raise SmokeError(f"Enabling the extension printed to Blender's output:\n{output}")


def _disable(module: str) -> None:
    errors: list[BaseException] = []

    def disable() -> None:
        # The stubs type `handle_error` as taking no arguments, but Blender passes it the exception.
        addon_utils.disable(module, default_set=True, handle_error=errors.append)  # pyright: ignore[reportArgumentType]

    output = _captured(disable)

    if errors:
        raise SmokeError(f"Disabling the extension failed:\n{_traceback(errors[0])}")

    if output:
        raise SmokeError(f"Disabling the extension printed to Blender's output:\n{output}")


# Blender prints some problems without raising, such as an annotation it cannot resolve while registering
# a class. Enabling and disabling should print nothing, so anything printed is reported. The output is
# caught at the file descriptors, so it includes what Blender's C code prints, not only Python's output.
def _captured(action: Callable[[], object]) -> str:
    saved = {descriptor: os.dup(descriptor) for descriptor in (1, 2)}

    with tempfile.TemporaryFile() as file:
        _flush()

        for descriptor in saved:
            os.dup2(file.fileno(), descriptor)

        try:
            action()
        finally:
            _flush()

            for descriptor, original in saved.items():
                os.dup2(original, descriptor)
                os.close(original)

        file.seek(0)

        return file.read().decode("utf-8", errors="replace").rstrip()


def _flush() -> None:
    sys.stdout.flush()
    sys.stderr.flush()

    if LIBC is not None:
        LIBC.fflush(None)


def _traceback(error: BaseException) -> str:
    return "".join(traceback.format_exception(error)).rstrip()


def _preferences(module: str) -> bpy.types.AddonPreferences | None:
    addon = _addons().get(module)

    return addon.preferences if addon is not None else None


def _addons() -> bpy.types.Addons:
    preferences = bpy.context.preferences
    assert preferences is not None

    return preferences.addons


def _registrations() -> Registrations:
    structs = {name: getattr(bpy.types, name) for name in dir(bpy.types)}
    structs = {name: struct for name, struct in structs.items() if hasattr(struct, "bl_rna")}
    handlers = {name: getattr(bpy.app.handlers, name) for name in dir(bpy.app.handlers)}
    window_manager = bpy.context.window_manager
    assert window_manager is not None
    keyconfig = window_manager.keyconfigs.addon
    keymaps = keyconfig.keymaps if keyconfig is not None else []

    return Registrations(
        classes=frozenset(structs),
        handlers={name: len(handler) for name, handler in handlers.items() if isinstance(handler, list)},
        keymap_items=sum(len(keymap.keymap_items) for keymap in keymaps),
        properties={name: frozenset(struct.bl_rna.properties.keys()) for name, struct in structs.items()},
    )


def _leaks(before: Registrations, after: Registrations) -> list[str]:
    leaks = [f"{name} is still registered after disabling" for name in sorted(after.classes - before.classes)]

    for name, count in sorted(after.handlers.items()):
        if count > before.handlers.get(name, 0):
            leaks.append(f"bpy.app.handlers.{name} still holds a handler after disabling")

    if after.keymap_items > before.keymap_items:
        leaks.append(f"{after.keymap_items - before.keymap_items} keymap items are left after disabling")

    for name, properties in sorted(after.properties.items()):
        for identifier in sorted(properties - before.properties.get(name, frozenset())):
            leaks.append(f"{name}.{identifier} is still registered after disabling")

    return leaks


def _savable(group: bpy.types.bpy_struct) -> Iterator[bpy.types.Property]:
    for prop in group.bl_rna.properties:
        if prop.identifier not in BASE_PROPERTIES and not prop.is_skip_save:
            yield prop


def _snapshot(group: bpy.types.bpy_struct) -> dict[str, Any]:
    values: dict[str, Any] = {}

    for prop in _savable(group):
        value = getattr(group, prop.identifier)

        if isinstance(value, bpy.types.PropertyGroup):
            values[prop.identifier] = _snapshot(value)
        elif prop.type not in ("POINTER", "COLLECTION") and not prop.is_readonly:
            values[prop.identifier] = _plain(value)

    return values


def _change(group: bpy.types.bpy_struct) -> int:
    changed = 0

    for prop in _savable(group):
        value = getattr(group, prop.identifier)

        if isinstance(value, bpy.types.PropertyGroup):
            changed += _change(value)
            continue

        new = None if prop.is_readonly else _changed_value(prop, value)

        if new is not None:
            setattr(group, prop.identifier, new)
            changed += 1

    return changed


def _changed_value(prop: bpy.types.Property, value: Any) -> Any:
    if isinstance(prop, bpy.types.BoolProperty):
        return _changed_elements(prop, value, lambda current: not current)

    if isinstance(prop, bpy.types.IntProperty):
        low, high = prop.soft_min, prop.soft_max

        return _changed_elements(prop, value, lambda current: _changed_int(current, low, high))

    if isinstance(prop, bpy.types.FloatProperty):
        low, high = prop.soft_min, prop.soft_max

        return _changed_elements(prop, value, lambda current: _changed_float(current, low, high))

    if isinstance(prop, bpy.types.EnumProperty):
        items = [item.identifier for item in prop.enum_items]

        if prop.is_enum_flag:
            first = next(iter(items), None)

            return set(value) ^ {first} if first is not None else None

        return next((item for item in items if item != value), None)

    if isinstance(prop, bpy.types.StringProperty):
        return "smoke" if value != "smoke" else "test"

    return None


def _changed_elements(
    prop: bpy.types.BoolProperty | bpy.types.IntProperty | bpy.types.FloatProperty,
    value: Any,
    change: Callable[[Any], Any],
) -> Any:
    if not prop.array_length:
        return change(value)

    _, *inner_sizes = prop.array_dimensions

    if any(inner_sizes):
        return None

    first, *rest = value
    changed = change(first)

    return [changed, *rest] if changed is not None else None


def _changed_int(current: int, low: int, high: int) -> int | None:
    if current + STEP <= high:
        return current + STEP

    if current - STEP >= low:
        return current - STEP

    return None


def _changed_float(current: float, low: float, high: float) -> float | None:
    if current + STEP <= high:
        return current + STEP

    if current - STEP >= low:
        return current - STEP

    candidates = (low + (high - low) * fraction for fraction in FRACTIONS)
    distinct = (candidate for candidate in candidates if not math.isclose(candidate, current, abs_tol=TOLERANCE))

    return next(distinct, None)


def _plain(value: Any) -> Any:
    if isinstance(value, (bool, int, float, str)):
        return value

    if isinstance(value, set):
        return sorted(value)

    return [_plain(element) for element in value]


def _differences(expected: dict[str, Any], actual: dict[str, Any], path: str) -> list[str]:
    differences: list[str] = []

    for key, value in expected.items():
        name = f"{path}.{key}"

        if key not in actual:
            differences.append(f"{name} no longer exists")
        elif isinstance(value, dict):
            differences.extend(_differences(value, actual[key], name))
        elif not _same(value, actual[key]):
            differences.append(f"{name} came back as {actual[key]!r} after a restart, not {value!r}")

    return differences


def _same(expected: Any, actual: Any) -> bool:
    if isinstance(expected, list) or isinstance(actual, list):
        if not isinstance(expected, list) or not isinstance(actual, list) or len(expected) != len(actual):
            return False

        return all(_same(*pair) for pair in zip(expected, actual, strict=True))

    if isinstance(expected, float) or isinstance(actual, float):
        return math.isclose(expected, actual, rel_tol=TOLERANCE, abs_tol=TOLERANCE)

    return expected == actual


if __name__ == "__main__":
    main()
