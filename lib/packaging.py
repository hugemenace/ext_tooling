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
import fnmatch

from .native import Platform
from .versions import Version, VersionError, stamp_metadata, stamp_manifest


# A `*` in a pattern also matches `/`, so `common/*.py` also matches the files in
# `common/tests`. These folders are always excluded to keep them out of the zip.
ALWAYS_EXCLUDED = ("tooling", "tests", "__pycache__")
MANIFEST_PLATFORMS = re.compile(r"^platforms\s*=\s*\[[^\]]*\]\n?", re.MULTILINE)
MANIFEST_VERSION_LINE = re.compile(r"^version\s*=.*\n", re.MULTILINE)
FORMAL_RELEASE = "formal_release"


def is_included(path: str, patterns: tuple[str, ...]) -> bool:
    if any(part in ALWAYS_EXCLUDED for part in path.split("/")):
        return False

    return any(_matches(path, pattern) for pattern in patterns)


def zip_name(extension_id: str, version: Version, rev: int | None, target: Platform | None) -> str:
    parts = [extension_id, str(version)]

    if rev is not None:
        parts.append(f"rev{rev}")

    if target is not None:
        parts.append(target.zip_suffix)

    return "-".join(parts) + ".zip"


def packaged_manifest(manifest: str, version: Version, platforms: list[Platform]) -> str:
    manifest = stamp_manifest(manifest, version)

    if not platforms:
        return manifest

    line = "platforms = [" + ", ".join(f'"{target.name}"' for target in platforms) + "]\n"

    if MANIFEST_PLATFORMS.search(manifest):
        return MANIFEST_PLATFORMS.sub(lambda _: line, manifest, count=1)

    match = MANIFEST_VERSION_LINE.search(manifest)

    if match is None:
        raise VersionError("blender_manifest.toml has no version")

    return manifest[:match.end()] + line + manifest[match.end():]


# An extension made before formal releases existed has no `formal_release` in its `METADATA`. Only a formal
# release needs the key, so any other build does not require it, and sets it to `False` if it is there.
def packaged_init(init: str, version: Version, commit_hash: str, rev: int | None, formal_release: bool = False) -> str:
    init = stamp_metadata(init, version)
    init = _stamp_metadata_value(init, "hash", f'"{commit_hash}"')
    init = _stamp_metadata_value(init, "rev", "None" if rev is None else str(rev))

    if formal_release or _metadata_value(FORMAL_RELEASE).search(init):
        init = _stamp_metadata_value(init, FORMAL_RELEASE, str(formal_release))

    return init


def _stamp_metadata_value(init: str, key: str, value: str) -> str:
    result, count = _metadata_value(key).subn(lambda match: match.group("prefix") + value, init, count=1)

    if count == 0:
        raise VersionError(f'METADATA in __init__.py has no "{key}"')

    return result


def _metadata_value(key: str) -> re.Pattern[str]:
    return re.compile(rf'(?P<prefix>^METADATA\b.*?"{key}":\s*)[^,\n}}]+', re.MULTILINE | re.DOTALL)


def _matches(path: str, pattern: str) -> bool:
    if pattern.endswith("/**"):
        return path.startswith(pattern.removesuffix("**"))

    return fnmatch.fnmatchcase(path, pattern)
