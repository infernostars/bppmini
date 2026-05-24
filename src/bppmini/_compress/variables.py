from __future__ import annotations

from bxengine.parsing.nodes import Nodes
from bxengine.parsing.parser import Parser, ParsingResult
from bxengine.tokenizer.tokens import Token

from .parse import iter_functions


def build_variable_override_map(
    code: str,
    tokens: tuple[Token, ...],
    source_prefix: str | None,
    minify_all_variables: bool = False,
) -> dict[str, str]:
    parse_result = Parser.parse(code, tokens)
    if isinstance(parse_result, ParsingResult.Error):
        raise ValueError(f"{parse_result.message}\n\n{parse_result.range.debug_info()}")

    all_variable_names: set[str] = set()
    target_names: set[str] = set()
    for fn in iter_functions(parse_result.nodes):
        name_upper = fn.name.upper()
        if name_upper not in {"DEFINE", "VAR"} or not fn.arguments:
            continue
        first_arg = fn.arguments[0]
        if not isinstance(first_arg, Nodes.StringNode):
            continue
        var_name = first_arg.value
        all_variable_names.add(var_name)
        if minify_all_variables or (source_prefix is not None and var_name.startswith(source_prefix)):
            target_names.add(var_name)

    name_map: dict[str, str] = {}
    reserved = all_variable_names - target_names
    next_id = 0
    for var_name in sorted(target_names):
        while True:
            candidate = f"_{next_id}"
            next_id += 1
            if candidate not in reserved and candidate not in name_map.values():
                name_map[var_name] = candidate
                break
    return name_map


def build_variable_override_spans(
    code: str,
    tokens: tuple[Token, ...],
    name_map: dict[str, str],
) -> dict[tuple[int, int], str]:
    parse_result = Parser.parse(code, tokens)
    if isinstance(parse_result, ParsingResult.Error):
        raise ValueError(f"{parse_result.message}\n\n{parse_result.range.debug_info()}")

    replacements: dict[tuple[int, int], str] = {}
    for fn in iter_functions(parse_result.nodes):
        name_upper = fn.name.upper()
        if name_upper not in {"DEFINE", "VAR"} or not fn.arguments:
            continue
        first_arg = fn.arguments[0]
        if not isinstance(first_arg, Nodes.StringNode):
            continue
        original_name = first_arg.value
        mapped = name_map.get(original_name)
        if mapped is None:
            continue
        replacements[(first_arg.range.cursor_start, first_arg.range.cursor_end)] = mapped
    return replacements
