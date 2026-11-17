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


import shutil

from typing import NamedTuple


class CargoTool(NamedTuple):
    name: str
    version: str
    repository: str
    tag: str
    archive: str

    # Each archive holds one folder, named after the archive, with the executable inside it.
    @property
    def folder(self) -> str:
        return self.archive.removesuffix(".tar.gz").removesuffix(".tgz")


# Each is the Linux build of a release at least 7 days old. The tools only run where
# the checks and packaging run, which is Linux, in CI and on a developer's machine.
CARGO_AUDIT = CargoTool(
    name="cargo-audit",
    version="0.22.2",
    repository="rustsec/rustsec",
    tag="cargo-audit/v0.22.2",
    archive="cargo-audit-x86_64-unknown-linux-musl-v0.22.2.tgz",
)
CARGO_ABOUT = CargoTool(
    name="cargo-about",
    version="0.9.3",
    repository="EmbarkStudios/cargo-about",
    tag="0.9.3",
    archive="cargo-about-0.9.3-x86_64-unknown-linux-musl.tar.gz",
)
CARGO_TOOLS = (CARGO_AUDIT, CARGO_ABOUT)

# Both advisories are in pyo3 0.23, which every native module uses until the move to a
# current pyo3. Neither is reachable, since no crate calls `PyString::from_object` or
# `PyCFunction::new_closure`. Both can go once every crate is on pyo3 0.29 or later.
IGNORED_ADVISORIES = ("RUSTSEC-2025-0020", "RUSTSEC-2026-0177")


class CargoToolError(Exception):
    pass


def tool_command(tool: CargoTool) -> str:
    path = shutil.which(tool.name)

    if path is None:
        raise CargoToolError(
            f"{tool.name} {tool.version} is not on PATH. Install it with `install_cargo_tools.py --into <folder>`, "
            "and add each folder it prints to PATH",
        )

    return path


# A crate with a known vulnerability fails the check. A warning, such as an unmaintained crate, is printed and passes.
def audit_command(tool: str) -> list[str]:
    ignored = [argument for advisory in IGNORED_ADVISORIES for argument in ("--ignore", advisory)]

    return [tool, "audit", "--file", "Cargo.lock", *ignored]
