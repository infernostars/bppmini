from __future__ import annotations

import math
import re

from bxengine.parsing.nodes import Node, Nodes
from bxengine.runtime.extensions.builtin import BuiltinExtension


_INTEGER_LITERAL_RE = re.compile(r"^[+-]?\d+$")


def _parse_number_literal(value: str) -> int | float:
    if _INTEGER_LITERAL_RE.match(value):
        return int(value)
    return float(value)


def _number_to_text(value: int | float) -> str | None:
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, int):
        return str(value)
    if not math.isfinite(value):
        return None
    text = str(value)
    if "e" in text or "E" in text:
        return None
    return text


def _dummy_span() -> "SpanData":
    from bxengine.spans import SpanData

    return SpanData(0, 0, "")


def _value_to_node(value: object) -> Node | None:
    span = _dummy_span()
    if isinstance(value, str):
        return Nodes.StringNode(value, span)
    # Important: numeric literals and runtime numeric values are not fully
    # interchangeable in bxengine (some functions branch on runtime type).
    # Replacing function calls with Number nodes can change semantics.
    if isinstance(value, (int, float)):
        return None
    if isinstance(value, list):
        children: list[Node] = []
        for element in value:
            converted = _value_to_node(element)
            if converted is None:
                return None
            children.append(converted)
        return Nodes.Function("ARRAY", children, span)
    return None


def _literal_value(node: Node) -> tuple[bool, object]:
    if isinstance(node, Nodes.StringNode):
        return True, node.value
    if isinstance(node, Nodes.Number):
        return True, _parse_number_literal(node.value)
    if isinstance(node, Nodes.Function) and node.name.upper() == "ARRAY":
        values: list[object] = []
        for arg in node.arguments:
            ok, value = _literal_value(arg)
            if not ok:
                return False, None
            values.append(value)
        return True, values
    return False, None


PURE_BUILTINS: dict[str, object] = {
    "MATH": BuiltinExtension.MATH,
    "CONCAT": BuiltinExtension.CONCAT,
    "LENGTH": BuiltinExtension.LENGTH,
    "REPLACE": BuiltinExtension.REPLACE,
    "INDEXOF": BuiltinExtension.INDEXOF,
    "JOIN": BuiltinExtension.JOIN,
    "INDEX": BuiltinExtension.INDEX,
    "SLICE": BuiltinExtension.SLICE,
    "CHAR": BuiltinExtension.CHAR,
    "UNICODE": BuiltinExtension.UNICODE,
    "REPEAT": BuiltinExtension.REPEAT,
    "TYPE": BuiltinExtension.TYPE,
    "COMPARE": BuiltinExtension.COMPARE,
    "ABS": BuiltinExtension.ABS,
    "MOD": BuiltinExtension.MOD,
    "LOG": BuiltinExtension.LOG,
    "FACTORIAL": BuiltinExtension.FACTORIAL,
    "FLOOR": BuiltinExtension.FLOOR,
    "CEIL": BuiltinExtension.CEIL,
    "ROUND": BuiltinExtension.ROUND,
    "SIN": BuiltinExtension.SIN,
    "COS": BuiltinExtension.COS,
    "TAN": BuiltinExtension.TAN,
    "MIN": BuiltinExtension.MIN,
    "MAX": BuiltinExtension.MAX,
}


def fold_function_once(node: Nodes.Function) -> Node:
    name_upper = node.name.upper()
    if name_upper == "IF" and len(node.arguments) in (2, 3):
        condition = fold_node(node.arguments[0])
        ok, condition_value = _literal_value(condition)
        if ok:
            if condition_value not in (0, "0"):
                return fold_node(node.arguments[1])
            if len(node.arguments) == 3:
                return fold_node(node.arguments[2])
            return Nodes.StringNode("", _dummy_span())
        tail = [arg for arg in node.arguments[1:]]
        return Nodes.Function(node.name, [condition, *tail], node.range)

    folded_args = [fold_node(arg) for arg in node.arguments]
    folded = Nodes.Function(node.name, folded_args, node.range)

    if name_upper not in PURE_BUILTINS:
        return folded
    if name_upper in {"DEFINE", "VAR", "PARAM", "PARAMS", "GLOBAL", "TRY", "THROW", "TIME", "RANDOM", "RANDINT"}:
        return folded

    literal_args: list[object] = []
    for arg in folded_args:
        ok, value = _literal_value(arg)
        if not ok:
            return folded
        literal_args.append(value)

    try:
        result = PURE_BUILTINS[name_upper](*literal_args)  # type: ignore[misc]
    except Exception:
        return folded

    if name_upper == "CHAR":
        if not isinstance(result, str):
            return folded
        if len(result) != 1:
            return folded
        if (not result.isprintable()) or result == "\\":
            return folded

    converted = _value_to_node(result)
    return converted if converted is not None else folded


def fold_node(node: Node) -> Node:
    if isinstance(node, Nodes.Function):
        return fold_function_once(node)
    return node


def fold_constants(nodes: list[Node]) -> list[Node]:
    return [fold_node(node) for node in nodes]
