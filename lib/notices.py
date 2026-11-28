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


import tempfile
import subprocess

from pathlib import Path
from collections.abc import Sequence

from .project import Project
from .native import Platform, native_crates
from .cargo_tools import CARGO_ABOUT, tool_command


NOTICES_NAME = "THIRD_PARTY_LICENSES.txt"
RUST_CONFIGS = Path(__file__).resolve().parent.parent / "configs" / "rust"
ABOUT_CONFIG = RUST_CONFIGS / "about.toml"
ABOUT_TEMPLATE = RUST_CONFIGS / "about.hbs"


class NoticesError(Exception):
    pass


# Each zip holds the binary for its own platforms, so only the crates linked for those targets are listed.
def about_config(platforms: Sequence[Platform]) -> str:
    targets = ", ".join(f'"{target.rust_target}"' for target in platforms)

    return ABOUT_CONFIG.read_text(encoding="utf-8").rstrip("\n") + f"\n\ntargets = [{targets}]\n"


def generate_command(tool: str, crate: Path, config: Path, output: Path) -> list[str]:
    manifest = str(crate / "Cargo.toml")

    return [
        tool, "generate", "--manifest-path", manifest, "--config", str(config), "--locked", "--fail",
        "--output-file", str(output), str(ABOUT_TEMPLATE),
    ]


# With `--fail`, cargo-about stops if a crate's license cannot be
# found or is not accepted, so nothing ships without its notice.
def third_party_notices(project: Project, platforms: Sequence[Platform]) -> bytes | None:
    crates = native_crates(project)

    if not crates:
        return None

    tool = tool_command(CARGO_ABOUT)
    notices: list[str] = []

    with tempfile.TemporaryDirectory() as temporary:
        config = Path(temporary) / "about.toml"
        config.write_text(about_config(platforms), encoding="utf-8")

        for index, crate in enumerate(crates):
            output = Path(temporary) / f"notices-{index}.txt"
            result = subprocess.run(
                generate_command(tool, crate, config, output), capture_output=True, text=True, encoding="utf-8",
                errors="replace",
            )

            if result.returncode != 0:
                raise NoticesError(f"cargo-about failed in {crate}:\n{result.stdout}{result.stderr}".rstrip())

            notices.append(output.read_text(encoding="utf-8"))

    return "\n".join(notices).encode("utf-8")
