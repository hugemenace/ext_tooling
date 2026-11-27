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


import sys
import platform
import importlib.util

from pathlib import Path
from types import ModuleType
from dataclasses import dataclass

from .project import Project, ProjectError, load_project, submodule_paths


@dataclass(frozen=True)
class Platform:
    name: str
    rust_target: str
    extension: str
    runner: str
    cross_compiled: bool = False

    @property
    def binary_name(self) -> str:
        return f"_native-{self.name}{self.extension}"

    @property
    def zip_suffix(self) -> str:
        return self.name.replace("-", "_")

    # The value is `linux`, `macos` or `windows`.
    @property
    def system(self) -> str:
        return self.name.partition("-")[0]

    def executable(self, name: str) -> str:
        return f"{name}.exe" if self.system == "windows" else name


# A Linux binary needs at least the glibc version of the machine that built it. Runners are pinned to a version
# instead of `-latest` to keep that minimum fixed. The `macos-x64` build cross-compiles on an Apple Silicon runner.
PLATFORMS = {
    "linux-x64": Platform("linux-x64", "x86_64-unknown-linux-gnu", ".so", "ubuntu-24.04"),
    "macos-arm64": Platform("macos-arm64", "aarch64-apple-darwin", ".so", "macos-15"),
    "macos-x64": Platform("macos-x64", "x86_64-apple-darwin", ".so", "macos-15", cross_compiled=True),
    "windows-arm64": Platform("windows-arm64", "aarch64-pc-windows-msvc", ".pyd", "windows-11-arm"),
    "windows-x64": Platform("windows-x64", "x86_64-pc-windows-msvc", ".pyd", "windows-2025"),
}

HOST_PLATFORMS = {
    ("linux", "x86_64"): "linux-x64",
    ("darwin", "arm64"): "macos-arm64",
    ("darwin", "x86_64"): "macos-x64",
    ("win32", "amd64"): "windows-x64",
    ("win32", "arm64"): "windows-arm64",
}


def host_platform() -> Platform:
    key = (sys.platform, platform.machine().lower())

    if key not in HOST_PLATFORMS:
        raise ProjectError(f"{sys.platform} on {platform.machine()} isn't a platform Blender extensions support")

    return PLATFORMS[HOST_PLATFORMS[key]]


def is_host(target: Platform) -> bool:
    try:
        return target == host_platform()
    except ProjectError:
        return False


def platform_named(name: str) -> Platform:
    if name not in PLATFORMS:
        raise ProjectError(f"Unknown platform '{name}'; Blender's are {', '.join(PLATFORMS)}")

    return PLATFORMS[name]


def project_platforms(project: Project) -> list[Platform]:
    return [platform_named(name) for name in project.platforms]


# CI runs the tests on Linux, so a repository whose only crates are test crates is built for Linux there.
TEST_PLATFORM = "linux-x64"


def native_crates(project: Project) -> list[Path]:
    crates = [project.root / crate for crate in project.crates]

    for submodule in submodule_paths(project.root):
        directory = project.root / submodule

        if directory.name == "tooling" or not (directory / "ext.toml").is_file():
            continue

        crates.extend(directory / crate for crate in load_project(directory).crates)

    return crates


# A test crate is built for this repository's own tests only, so it is never read from a submodule or
# packaged. The tests load it on the machine they run on, so it is only built for that machine's platform.
def built_crates(project: Project, target: Platform) -> list[Path]:
    test_crates = [project.root / crate for crate in project.test_crates] if is_host(target) else []

    return [*native_crates(project), *test_crates]


def binary_member(names: list[str]) -> str | None:
    members = [name for name in names if Path(name).name.startswith("_native") and Path(name).suffix in (".so", ".pyd")]

    return members[0] if len(members) == 1 else None


# An extension's package imports `bpy`, which cannot be imported under pytest. So
# the extension's tests load the binary with this instead of through the package.
def load_binary(crate: Path) -> ModuleType:
    path = crate / host_platform().binary_name

    if not path.is_file():
        raise ImportError(f"No native module at {path}; build it with build_native.py")

    # The spec must use the name that the module was compiled with, so that Python can find its init function.
    spec = importlib.util.spec_from_file_location("_native", path)

    if spec is None or spec.loader is None:
        raise ImportError(f"Native module couldn't be loaded: {path}")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    return module
