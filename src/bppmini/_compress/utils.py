from __future__ import annotations

import re
from typing import Iterable

from bxengine.parsing.nodes import Node, Nodes

from .parse import iter_functions


def is_valid_macro_name_part(text: str) -> bool:
    return text != "" and re.search(r'[\\\s\[\]"“”]', text) is None


def normalize_macro_prefix(prefix: str) -> str:
    normalized = prefix.lstrip("@")
    if not is_valid_macro_name_part(normalized):
        raise ValueError(
            "generated macro prefix must be non-empty and cannot contain spaces, brackets, quotes, or backslashes"
        )
    return normalized


def has_overlap(span: tuple[int, int], occupied: list[tuple[int, int]]) -> bool:
    start, end = span
    for used_start, used_end in occupied:
        if not (end <= used_start or start >= used_end):
            return True
    return False


def short_param_name(index: int) -> str:
    # a..z, aa..az, ba.. etc (base-26 alpha, 1-indexed style)
    alphabet = "abcdefghijklmnopqrstuvwxyz"
    n = index
    out: list[str] = []
    while True:
        out.append(alphabet[n % 26])
        n = (n // 26) - 1
        if n < 0:
            break
    return "".join(reversed(out))


def collect_macro_call_names(nodes: Iterable[Node]) -> set[str]:
    used: set[str] = set()
    for fn in iter_functions(nodes):
        if fn.name.startswith("@"):
            used.add(fn.name.upper())
        if fn.name.upper() == "MACRO" and fn.arguments:
            first = fn.arguments[0]
            if isinstance(first, Nodes.StringNode):
                raw = first.value.strip()
                if raw.startswith("@"):
                    raw = raw[1:]
                if raw != "":
                    used.add(f"@{raw.upper()}")
    return used


def collect_candidate_occurrences(
    code: str,
    nodes: Iterable[Node],
) -> dict[str, list[tuple[int, int]]]:
    occurrences: dict[str, list[tuple[int, int]]] = {}

    def contains_macro_param_access(node: Node) -> bool:
        if not isinstance(node, Nodes.Function):
            return False
        if node.name.upper() in {"PARAM", "PARAMS"}:
            return True
        return any(contains_macro_param_access(arg) for arg in node.arguments)

    def walk(node: Node, macro_part: str | None = None) -> None:
        if not isinstance(node, Nodes.Function):
            return

        node_name_upper = node.name.upper()
        if node_name_upper == "MACRO":
            if len(node.arguments) > 0:
                walk(node.arguments[0], "macro_name")
            if len(node.arguments) > 1:
                walk(node.arguments[1], "macro_params")
            if len(node.arguments) > 2:
                walk(node.arguments[2], "macro_body")
            return

        in_macro_name_or_params = macro_part in {"macro_name", "macro_params"}
        in_macro_body = macro_part == "macro_body"

        if (
            not node.name.startswith("@")
            and not in_macro_name_or_params
            and not (in_macro_body and contains_macro_param_access(node))
        ):
            start = node.range.cursor_start
            end = node.range.cursor_end
            snippet = code[start:end]
            occurrences.setdefault(snippet, []).append((start, end))

        for arg in node.arguments:
            walk(arg, macro_part)

    for node in nodes:
        walk(node)

    return occurrences
