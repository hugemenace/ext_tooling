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


import re

from pathlib import Path


CONTEXT_CLASS = re.compile(r"^class Context\(.*?(?=^class |\Z)", re.MULTILINE | re.DOTALL)
STUB_PATH = "site-packages/bpy-stubs/types/__init__.pyi"
STUB_GLOBS = (f"lib/python*/{STUB_PATH}", f"Lib/{STUB_PATH}")


def find_types_stub(venv: Path) -> Path | None:
    for pattern in STUB_GLOBS:
        for path in venv.glob(pattern):
            return path

    return None


def patch_context_properties(stub: str) -> str:
    # `fake-bpy-module` declares a `property` member on `Context`, which hides the builtin `property` inside
    # the class body. Every `@property` in the class then types as a method, so `context.scene` and the other
    # context members resolve to callables. The decorators are changed to `@builtins.property` to fix this.
    match = CONTEXT_CLASS.search(stub)

    if match is None or not re.search(r"^    property\b", match.group(0), re.MULTILINE):
        return stub

    patched = match.group(0).replace("    @property\n", "    @builtins.property\n")
    stub = stub[:match.start()] + patched + stub[match.end():]

    if not re.search(r"^import builtins$", stub, re.MULTILINE):
        stub = "import builtins\n" + stub

    return stub


def patch_stubs(venv: Path) -> bool:
    stub_path = find_types_stub(venv)

    if stub_path is None:
        return False

    stub = stub_path.read_text(encoding="utf-8")
    patched = patch_context_properties(stub)

    if patched != stub:
        stub_path.write_text(patched, encoding="utf-8")

    return True
