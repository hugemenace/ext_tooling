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


from pathlib import Path
from lib.formatting.shared import LINE_LIMIT
from format import STEP_SUFFIXES, format_suffix
from lib.formatting.comments import format_comments
from lib.formatting.headers import Banner, format_header


SENTENCE = "The quick brown fox jumps over the lazy dog."


def formatted(source: str, suffix: str = ".py") -> str:
    return format_comments(source, suffix).source


def comment(sentences: int, indent: str = "") -> str:
    return f"{indent}# " + " ".join([SENTENCE] * sentences) + "\n"


def test_a_long_comment_wraps_onto_even_lines() -> None:
    lines = formatted(comment(3)).splitlines()

    assert [len(line) for line in lines] == [66, 71]
    assert " ".join(line.removeprefix("# ") for line in lines) == " ".join([SENTENCE] * 3)


def test_a_trailing_word_is_balanced_back_into_the_block() -> None:
    words = "word " * 40
    source = f"# {words[:115].strip()}\n# {words[115:].strip()}\n"
    lengths = [len(line) for line in formatted(source).splitlines()]

    assert len(lengths) == 2
    assert max(lengths) - min(lengths) <= len("word ")


def test_lines_never_pass_the_limit() -> None:
    source = comment(8, "        ")

    assert all(len(line) <= LINE_LIMIT for line in formatted(source).splitlines())


def test_a_block_that_fits_on_one_line_is_joined() -> None:
    source = "def f() -> None:\n    # Two short\n    # lines.\n    pass\n"

    assert formatted(source) == "def f() -> None:\n    # Two short lines.\n    pass\n"


def test_balanced_comments_are_left_alone() -> None:
    source = "# One line.\nx = 1\n" + formatted(comment(5))

    assert formatted(source) == source


def test_blocks_end_at_a_bare_marker_or_a_change_of_indent() -> None:
    source = "if x:\n    # a\n    # b\n    #\n    # c\n# d\n    pass\n"

    assert formatted(source) == "if x:\n    # a b\n    #\n    # c\n# d\n    pass\n"


def test_laid_out_comments_are_kept() -> None:
    source = (
        "# Steps:\n"
        "# - first\n"
        "#   continued\n"
        "# 1. numbered\n"
        "# pyright: basic\n"
        "#!not prose\n"
        "x = 1  # a trailing\n"
        "# comment stays put\n"
    )

    assert formatted(source) == source


def test_code_spans_are_never_split() -> None:
    span = "`tab: ui.tab_property(TABS)`"
    source = f"# {'a ' * 50}{span} {'b ' * 20}\n"

    assert any(span in line for line in formatted(source).splitlines())


def test_hashes_inside_strings_are_ignored() -> None:
    source = 'X = """\n# not\n# a comment\n"""\n'

    assert formatted(source) == source


def test_the_banner_is_left_alone() -> None:
    banner = Banner("Name", "A tagline")
    source = format_header("# body\n# text\n", ".py", banner, 2026).source

    assert formatted(source) == source.replace("# body\n# text\n", "# body text\n")


def test_rust_and_slang_comments_wrap_like_python() -> None:
    source = "fn f() {\n    // Two short\n    // lines.\n}\n"

    assert formatted(source, ".rs") == "fn f() {\n    // Two short lines.\n}\n"
    assert formatted(source, ".slang") == "fn f() {\n    // Two short lines.\n}\n"


def test_doc_comments_are_wrapped_apart_from_plain_comments() -> None:
    source = "//! Module\n//! notes.\n/// Item\n/// notes.\n// Plain\n// notes.\n//// not prose\n"

    assert formatted(source, ".rs") == "//! Module notes.\n/// Item notes.\n// Plain notes.\n//// not prose\n"


def test_laid_out_slash_comments_are_kept() -> None:
    source = "// Usage:\n//   cargo run -- <dump>\n// - first\n//no space\n"

    assert formatted(source, ".rs") == source


def test_slashes_inside_strings_and_block_comments_are_ignored() -> None:
    source = (
        'let a = "\n// not\n// a comment\n";\n'
        'let b = r#"a "quote\n// not\n// a comment\n"#;\n'
        'let c = "\\"\n// not\n// a comment\n";\n'
        "/* outer /* inner */\n// not\n// a comment\n*/\n"
        "let d = '\"';\n"
        'let e = r"\\";\n'
        "// a\n// comment\n"
    )

    assert formatted(source, ".rs") == source.replace("// a\n// comment\n", "// a comment\n")


def test_a_lifetime_does_not_start_a_character() -> None:
    source = "fn f<'a>(x: &'a str) {}\n// a\n// comment\n"

    assert formatted(source, ".rs") == "fn f<'a>(x: &'a str) {}\n// a comment\n"


def test_slang_block_comments_end_at_the_first_close() -> None:
    source = "/* outer /* inner */\n// a\n// comment\n"

    assert formatted(source, ".slang") == "/* outer /* inner */\n// a comment\n"


def test_a_trailing_slash_comment_stays_put() -> None:
    source = "let x = 1; // a trailing\n// comment stays put\n"

    assert formatted(source, ".rs") == source


def test_the_slang_banner_is_left_alone() -> None:
    banner = Banner("Name", "A tagline")
    source = format_header("// body\n// text\n", ".slang", banner, 2026).source

    assert formatted(source, ".slang") == source.replace("// body\n// text\n", "// body text\n")


def test_toml_and_yaml_comments_wrap_like_python() -> None:
    source = "# Two short\n# lines.\nkey = 1\n"

    for suffix in (".toml", ".yml", ".yaml"):
        assert formatted(source, suffix) == "# Two short lines.\nkey = 1\n"


def test_hashes_inside_toml_strings_are_ignored() -> None:
    source = (
        'a = """\n# not\n# a comment\n"""\n'
        "b = '''\n# not\n# a comment\n'''\n"
        'c = """ \\""" \n# not\n# a comment\n"""\n'
        "d = \"'''\" # a trailing comment with quotes '''\n"
        "e = '\"\"\"'\n"
        "# a\n# comment\n"
    )

    assert formatted(source, ".toml") == source.replace("# a\n# comment\n", "# a comment\n")


def test_hashes_inside_yaml_block_scalars_are_ignored() -> None:
    source = (
        "run: |\n  # not\n  # a comment\n\n  echo\n"
        "steps:\n  - run: >-  # a trailing comment\n      # not\n      # a comment\n"
        "  # a\n  # comment\n"
        "name: a|b\n# also a\n# comment\n"
    )
    expected = source.replace("  # a\n  # comment\n", "  # a comment\n").replace(
        "# also a\n# comment\n", "# also a comment\n"
    )

    assert formatted(source, ".yml") == expected


def test_a_template_is_formatted_as_the_file_it_names() -> None:
    assert format_suffix(Path("templates/ci.yml.template")) == ".yml"
    assert format_suffix(Path("templates/LICENSE.template")) == ""
    assert format_suffix(Path("rust-toolchain.toml")) == ".toml"


def test_a_file_named_with_a_leading_dot_is_formatted_by_its_name() -> None:
    assert format_suffix(Path("site/.npmrc")) == ".npmrc"
    assert format_suffix(Path("templates/.npmrc.template")) == ".npmrc"
    assert format_suffix(Path("Makefile")) == ""


def test_npmrc_comments_are_wrapped() -> None:
    source = "# a\n# comment\nignore-scripts=true\n"

    assert formatted(source, ".npmrc") == "# a comment\nignore-scripts=true\n"


def test_script_comments_wrap_like_python() -> None:
    source = "function f() {\n    // Two short\n    // lines.\n}\n"

    for suffix in (".ts", ".js", ".mjs", ".jsonc"):
        assert formatted(source, suffix) == "function f() {\n    // Two short lines.\n}\n"


def test_script_directives_are_kept() -> None:
    source = (
        '/// <reference types="vitest" />\n/// <reference types="node" />\n'
        "// @ts-expect-error\n// a comment after a directive\n"
        "// prettier-ignore\n// eslint-disable-next-line\n"
    )

    assert formatted(source, ".ts") == source


def test_slashes_inside_script_strings_and_block_comments_are_ignored() -> None:
    source = (
        "const a = `\n// not\n// a comment\n`;\n"
        "const b = `\\`\n// not\n// a comment\n`;\n"
        "/* outer /* inner */\n// a\n// comment\n"
        "/*\n// not\n// a comment\n*/\n"
        'const c = "//" + \'//\';\n'
        "const d = '\\\n// not\n// a comment\n';\n"
        "// also a\n// comment\n"
    )
    expected = source.replace("// a\n// comment\n", "// a comment\n").replace(
        "// also a\n// comment\n", "// also a comment\n"
    )

    assert formatted(source, ".ts") == expected


def test_an_unclosed_script_quote_ends_with_its_line() -> None:
    source = "const quote = /[\"']/;\n// a\n// comment\n"

    assert formatted(source, ".ts") == "const quote = /[\"']/;\n// a comment\n"


def test_a_script_suffix_is_formatted() -> None:
    assert all(suffix in STEP_SUFFIXES["comments"] for suffix in (".ts", ".js", ".mjs", ".jsonc"))
