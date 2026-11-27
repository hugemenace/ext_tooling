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


# `archives` maps each platform to its archive in the tool's release. If the tool publishes no build for a platform,
# that platform is left out, and `source_install` gives the `cargo install` command that builds the tool there.
class CargoTool(NamedTuple):
    name: str
    version: str
    repository: str
    tag: str
    archives: dict[str, str]
    features: tuple[str, ...] = ()

    @property
    def source_install(self) -> str:
        features = f" --features {','.join(self.features)}" if self.features else ""

        return f"cargo install --locked{features} {self.name}@{self.version}"


# Each archive holds one folder, named after the archive, with the executable inside it.
def archive_folder(archive: str) -> str:
    return archive.removesuffix(".tar.gz").removesuffix(".tgz").removesuffix(".zip")


# Each is a release at least 7 days old.
CARGO_AUDIT = CargoTool(
    name="cargo-audit",
    version="0.22.2",
    repository="rustsec/rustsec",
    tag="cargo-audit/v0.22.2",
    archives={
        "linux-x64": "cargo-audit-x86_64-unknown-linux-musl-v0.22.2.tgz",
        "macos-arm64": "cargo-audit-aarch64-apple-darwin-v0.22.2.tgz",
        "macos-x64": "cargo-audit-x86_64-apple-darwin-v0.22.2.tgz",
        "windows-x64": "cargo-audit-x86_64-pc-windows-msvc-v0.22.2.zip",
    },
)
CARGO_ABOUT = CargoTool(
    name="cargo-about",
    version="0.9.3",
    repository="EmbarkStudios/cargo-about",
    tag="0.9.3",
    archives={
        "linux-x64": "cargo-about-0.9.3-x86_64-unknown-linux-musl.tar.gz",
        "macos-arm64": "cargo-about-0.9.3-aarch64-apple-darwin.tar.gz",
        "windows-arm64": "cargo-about-0.9.3-aarch64-pc-windows-msvc.tar.gz",
        "windows-x64": "cargo-about-0.9.3-x86_64-pc-windows-msvc.tar.gz",
    },
    features=("cli",),
)
CARGO_TOOLS = (CARGO_AUDIT, CARGO_ABOUT)

# An advisory that no crate can reach goes here, with a comment saying why it is not reachable.
IGNORED_ADVISORIES: tuple[str, ...] = ()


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
