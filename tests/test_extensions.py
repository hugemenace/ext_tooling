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

from lib.extensions import Extension, ConfigError, parse_extensions


def test_a_tag_pins_an_extension() -> None:
    text = '[[extensions]]\nid = "relay"\nrepository = "hugemenace/ext_relay"\ntag = "v1.0.0"\n'

    assert parse_extensions(text, pins=True) == [Extension("relay", "hugemenace/ext_relay", "v1.0.0")]


def test_a_tag_is_unknown_without_pins() -> None:
    with pytest.raises(ConfigError, match="unknown keys: tag"):
        parse_extensions('[[extensions]]\nid = "relay"\nrepository = "hugemenace/ext_relay"\ntag = "v1.0.0"\n')


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "lists no"),
        ('[[extensions]]\nid = "relay"\n', "missing keys: repository"),
        ('[[extensions]]\nid = "relay"\nrepository = "a/b"\nslug = "relay"\n', "unknown keys: slug"),
        ('[[extensions]]\nid = "relay"\nrepository = "a/b"\ntag = 1\n', "non-string keys: tag"),
        ('[[extensions]]\nid = "Relay"\nrepository = "a/b"\n', "invalid id: 'Relay'"),
        ('[[extensions]]\nid = "relay"\nrepository = "ext_relay"\n', "invalid repository: 'ext_relay'"),
        ('[[extensions]]\nid = "relay"\nrepository = "a/b"\ntag = "1.0.0"\n', "invalid tag: '1.0.0'"),
        ('[[extensions]]\nid = "relay"\nrepository = "a/b"\ntag = "v1.0.0-rev1"\n', "invalid tag"),
        (
            '[[extensions]]\nid = "relay"\nrepository = "a/b"\n\n[[extensions]]\nid = "relay"\nrepository = "a/c"\n',
            "relay more",
        ),
    ],
)
def test_invalid_entries_are_rejected(text: str, message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        parse_extensions(text, pins=True)
