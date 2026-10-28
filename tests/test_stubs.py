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


from lib.stubs import patch_context_properties


STUB = """\"\"\"Types.\"\"\"

import typing

class Area:
    @property
    def width(self) -> int: ...

class Context(bpy_struct):
    @property
    def scene(self) -> Scene | None: ...
    property: typing.Any | None

class Scene:
    @property
    def name(self) -> str: ...
"""


def test_only_context_properties_are_patched() -> None:
    patched = patch_context_properties(STUB)

    assert "class Context(bpy_struct):\n    @builtins.property\n    def scene" in patched
    assert patched.count("@builtins.property") == 1
    assert patched.startswith("import builtins\n")


def test_patching_twice_changes_nothing() -> None:
    patched = patch_context_properties(STUB)

    assert patch_context_properties(patched) == patched


def test_stub_without_the_shadowing_member_is_unchanged() -> None:
    stub = STUB.replace("    property: typing.Any | None\n", "")

    assert patch_context_properties(stub) == stub


def test_context_as_the_last_class_is_patched() -> None:
    stub = STUB[:STUB.index("class Scene")]

    assert "@builtins.property" in patch_context_properties(stub)
