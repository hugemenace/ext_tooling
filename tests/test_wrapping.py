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


from lib.formatting.shared import LINE_LIMIT
from lib.formatting.wrapping import format_wrapping


NAMES = [f"argument_{index:02}" for index in range(12)]
ARGUMENTS = ", ".join(NAMES)


def formatted(source: str) -> str:
    return format_wrapping(source).source


def test_a_long_call_fills_its_arguments_with_a_trailing_comma() -> None:
    source = f"result = compute({ARGUMENTS}, extra_keyword=True)\n"
    expected = (
        "result = compute(\n"
        f"    {', '.join(NAMES[:9])},\n"
        f"    {', '.join(NAMES[9:])}, extra_keyword=True,\n"
        ")\n"
    )

    assert formatted(source) == expected


def test_lines_that_fit_are_left_alone() -> None:
    source = "result = compute(\n    first, second\n)\nshort = call(a, b)\n"

    assert formatted(source) == source


def test_an_item_too_long_for_its_own_line_is_wrapped_the_same_way() -> None:
    source = f'TABLE = {{"key": make_entry({ARGUMENTS}, {ARGUMENTS}), "other": 1}}\n'
    result = formatted(source)

    assert result.splitlines()[:2] == ["TABLE = {", '    "key": make_entry(']
    assert '    ),\n    "other": 1,\n}\n' in result
    assert all(len(line) <= LINE_LIMIT for line in result.splitlines())


def test_an_entry_inside_a_wrapped_bracket_is_wrapped_at_its_indent() -> None:
    source = f'TABLE = {{\n    "key": make_entry({ARGUMENTS}, flag=True),\n}}\n'
    expected = (
        "TABLE = {\n"
        '    "key": make_entry(\n'
        f"        {', '.join(NAMES[:8])},\n"
        f"        {', '.join(NAMES[8:])}, flag=True,\n"
        "    ),\n"
        "}\n"
    )

    assert formatted(source) == expected


def test_a_trailing_comment_stays_on_the_first_line() -> None:
    source = f"    return bpy.ops.mesh.operator({ARGUMENTS})  # pyright: ignore[reportAttributeAccessIssue]\n"
    result = formatted("def f():\n" + source)

    assert result.splitlines()[1] == "    return bpy.ops.mesh.operator(  # pyright: ignore[reportAttributeAccessIssue]"
    assert result.splitlines()[-1] == "    )"


def test_a_single_item_in_grouping_parentheses_gets_no_trailing_comma() -> None:
    long_sum = " + ".join(f"value_{index:02}" for index in range(10))
    result = formatted(f"total = scale * ({long_sum})\n")

    assert result.startswith("total = scale * (\n")
    assert not result.splitlines()[-2].endswith(",")


def test_a_bare_generator_argument_gets_no_trailing_comma() -> None:
    names = " and ".join(f"check_{index:02}(item)" for index in range(6))
    result = formatted(f"found = any(item for item in collection if {names})\n")

    assert result == f"found = any(\n    item\n    for item in collection\n    if {names}\n)\n"


def test_the_bracket_holding_the_most_is_split() -> None:
    signature = "def find_paths(self, base_edge_indices: Sequence[int], boundary_angle: float, ignore_marks: bool)"
    source = f"if TYPE_CHECKING:\n    class Engine:\n        {signature} -> list[int]: ...\n"
    expected = (
        "if TYPE_CHECKING:\n"
        "    class Engine:\n"
        "        def find_paths(\n"
        "            self, base_edge_indices: Sequence[int], boundary_angle: float, ignore_marks: bool,\n"
        "        ) -> list[int]: ...\n"
    )

    assert formatted(source) == expected


def test_f_string_braces_are_never_split() -> None:
    fields = " ".join(f"{{value_{index:02}}}" for index in range(12))
    source = f'message = f"{fields}"\n'

    assert formatted(source) == source


def test_an_item_that_cannot_be_wrapped_leaves_the_line_alone() -> None:
    long_sum = " + ".join(f"value_{index:02}" for index in range(14))
    source = f"total = scale * ({long_sum})\n"

    assert formatted(source) == source


def test_lines_without_brackets_are_left_alone() -> None:
    conditions = " and ".join(f"condition_{index:02}" for index in range(12))
    source = f"if {conditions}:\n    pass\n"

    assert formatted(source) == source


def test_lines_inside_multi_line_strings_are_left_alone() -> None:
    source = f'TEXT = """\ncall({ARGUMENTS}, {ARGUMENTS})\n"""\n'

    assert formatted(source) == source


def test_a_line_where_a_multi_line_string_starts_is_left_alone() -> None:
    source = f'text = compute({ARGUMENTS}, {ARGUMENTS}) + """\nmore\n"""\n'

    assert formatted(source) == source


def test_a_line_continuing_an_earlier_bracket_is_left_alone() -> None:
    source = f"result = compute(first,\n    {ARGUMENTS}, {ARGUMENTS})\n"

    assert formatted(source) == source


def test_formatting_twice_changes_nothing() -> None:
    source = f'TABLE = {{"key": make_entry({ARGUMENTS}, {ARGUMENTS}), "other": compute({ARGUMENTS})}}\n'
    once = formatted(source)

    assert formatted(once) == once


def test_a_long_comprehension_puts_each_clause_on_its_own_line() -> None:
    source = (
        "nested = [[lookup[edge.index] for edge in mesh.verts[index].link_edges if edge.index in lookup_table_of_edges]"
        " for index in vertex_indices]\n"
    )
    expected = (
        "nested = [\n"
        "    [lookup[edge.index] for edge in mesh.verts[index].link_edges if edge.index in lookup_table_of_edges]\n"
        "    for index in vertex_indices\n"
        "]\n"
    )

    assert formatted(source) == expected


def test_a_comprehension_clause_too_long_for_its_line_is_split_further() -> None:
    source = f"kept = [transform(item) for item in fetch_items({ARGUMENTS}, {ARGUMENTS}) if item.visible]\n"
    expected = (
        "kept = [\n"
        "    transform(item)\n"
        "    for item in fetch_items(\n"
        f"        {', '.join(NAMES[:8])},\n"
        f"        {', '.join(NAMES[8:] + NAMES[:4])},\n"
        f"        {', '.join(NAMES[4:])},\n"
        "    )\n"
        "    if item.visible\n"
        "]\n"
    )

    assert formatted(source) == expected


def test_a_bracket_inside_a_chain_of_conditions_is_not_split() -> None:
    conditions = " and ".join(f"check_{index:02}(item)" for index in range(9))
    source = f"kept = [item for item in collection if {conditions}]\n"

    assert formatted(source) == source


def test_a_long_call_in_an_if_statement_is_split() -> None:
    source = f"if compute({ARGUMENTS}, extra_keyword=True):\n    pass\n"

    assert formatted(source).startswith("if compute(\n")
    assert "\n):\n    pass\n" in formatted(source)


def test_a_conditional_expression_stays_in_the_comprehension_element() -> None:
    source = (
        "labels = [describe_the_item(item) if item.is_visible_in_viewport else hidden_label(item)"
        " for item in collection_of_items_in_the_scene]\n"
    )
    expected = (
        "labels = [\n"
        "    describe_the_item(item) if item.is_visible_in_viewport else hidden_label(item)\n"
        "    for item in collection_of_items_in_the_scene\n"
        "]\n"
    )

    assert formatted(source) == expected
