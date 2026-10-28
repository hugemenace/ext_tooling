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


import pytest
import datetime

from lib.formatting.comments import format_comments
from pin_requirements import REQUIREMENTS, PinError, Requirement, wheel_hashes, parse_requirements, render_requirements


NOW = datetime.datetime(2026, 10, 26, tzinfo=datetime.timezone.utc)
OLD = "2026-10-01T00:00:00.000000Z"
DIGEST_A = "a" * 64
DIGEST_B = "b" * 64


def wheel(digest: str, uploaded: str = OLD) -> dict[str, object]:
    return {
        "filename": f"package-{digest[0]}.whl",
        "packagetype": "bdist_wheel",
        "upload_time_iso_8601": uploaded,
        "digests": {"sha256": digest},
    }


def test_a_requirement_reads_with_its_marker_and_hashes() -> None:
    text = f'# A comment\n\ncolorama==0.4.6 ; sys_platform == "win32" \\\n    --hash=sha256:{DIGEST_A}\nruff==0.17.0\n'

    assert parse_requirements(text) == [
        Requirement("colorama", "0.4.6", 'sys_platform == "win32"', (DIGEST_A,)),
        Requirement("ruff", "0.17.0", None, ()),
    ]


def test_an_unpinned_requirement_is_refused() -> None:
    for line in ("ruff", "ruff>=0.17", "ruff==0.17.0 --hash=sha512:abc"):
        with pytest.raises(PinError, match="is not pinned"):
            parse_requirements(line)


def test_the_rendered_requirements_read_back_the_same() -> None:
    requirements = [
        Requirement("colorama", "0.4.6", 'sys_platform == "win32"', (DIGEST_A, DIGEST_B)),
        Requirement("ruff", "0.17.0", None, (DIGEST_B,)),
    ]

    assert parse_requirements(render_requirements(requirements)) == requirements


def test_the_committed_requirements_pin_every_package_with_hashes() -> None:
    requirements = parse_requirements(REQUIREMENTS.read_text("utf-8"))

    assert requirements
    assert all(requirement.hashes for requirement in requirements)


# `format.py` does not format `.txt` files, so the comments in the requirements
# are checked here. A requirements file marks comments with `#` as TOML does.
def test_the_requirements_comments_are_wrapped_as_format_py_would() -> None:
    for source in (render_requirements([]), REQUIREMENTS.read_text("utf-8")):
        assert format_comments(source, ".toml").source == source


def test_every_wheels_hash_is_taken_and_other_files_are_left_out() -> None:
    sdist = {**wheel(DIGEST_A), "packagetype": "sdist", "digests": {"sha256": "c" * 64}}
    release: dict[str, object] = {"urls": [wheel(DIGEST_B), sdist, wheel(DIGEST_A)]}

    assert wheel_hashes(release, Requirement("ruff", "0.17.0", None, ()), NOW) == (DIGEST_A, DIGEST_B)


def test_a_version_with_a_recent_wheel_is_refused() -> None:
    release: dict[str, object] = {"urls": [wheel(DIGEST_A), wheel(DIGEST_B, "2026-10-22T00:00:00.000000Z")]}

    with pytest.raises(PinError, match="less than 7 days ago"):
        wheel_hashes(release, Requirement("ruff", "0.17.0", None, ()), NOW)


def test_a_version_without_wheels_is_refused() -> None:
    with pytest.raises(PinError, match="has no wheels"):
        wheel_hashes({"urls": []}, Requirement("ruff", "0.17.0", None, ()), NOW)
