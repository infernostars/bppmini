from __future__ import annotations

from bxengine.parsing.nodes import Node, Nodes


def _is_literal_node(node: Node) -> bool:
    return isinstance(node, (Nodes.StringNode, Nodes.Number))


def _parse_whole_number(node: Node) -> int | None:
    if not isinstance(node, Nodes.Number):
        return None
    try:
        value = float(node.value)
    except ValueError:
        return None
    if value != int(value):
        return None
    return int(value)


def _is_zero_number(node: Node) -> bool:
    whole = _parse_whole_number(node)
    return whole == 0


def _rewrite_index_array_literal(
    arr_node: Nodes.Function,
    idx_node: Node,
) -> Node | None:
    if arr_node.name.upper() != "ARRAY":
        return None
    if not all(_is_literal_node(arg) for arg in arr_node.arguments):
        return None
    idx = _parse_whole_number(idx_node)
    if idx is None:
        return None
    try:
        return arr_node.arguments[idx]
    except IndexError:
        return None


def _rewrite_index_string_literal(
    string_node: Nodes.StringNode,
    idx_node: Node,
) -> Node | None:
    idx = _parse_whole_number(idx_node)
    if idx is None:
        return None
    try:
        value = string_node.value[idx]
    except IndexError:
        return None
    return Nodes.StringNode(value, string_node.range)


def _slice_from_nodes(
    start_node: Node | None,
    end_node: Node | None,
    step_node: Node | None,
) -> slice | None:
    start = _parse_whole_number(start_node) if start_node is not None else None
    if start_node is not None and start is None:
        return None
    end = _parse_whole_number(end_node) if end_node is not None else None
    if end_node is not None and end is None:
        return None
    step = _parse_whole_number(step_node) if step_node is not None else None
    if step_node is not None and step is None:
        return None
    if step == 0:
        return None
    return slice(start, end, step)


def _rewrite_slice_array_literal(
    arr_node: Nodes.Function,
    args: list[Node],
) -> Node | None:
    if arr_node.name.upper() != "ARRAY":
        return None
    if not all(_is_literal_node(arg) for arg in arr_node.arguments):
        return None
    slicer = _slice_from_nodes(
        args[1] if len(args) > 1 else None,
        args[2] if len(args) > 2 else None,
        args[3] if len(args) > 3 else None,
    )
    if slicer is None:
        return None
    sliced = arr_node.arguments[slicer]
    return Nodes.Function("ARRAY", list(sliced), arr_node.range)


def _rewrite_slice_string_literal(
    str_node: Nodes.StringNode,
    args: list[Node],
) -> Node | None:
    slicer = _slice_from_nodes(
        args[1] if len(args) > 1 else None,
        args[2] if len(args) > 2 else None,
        args[3] if len(args) > 3 else None,
    )
    if slicer is None:
        return None
    return Nodes.StringNode(str_node.value[slicer], str_node.range)


def _rewrite_once(node: Node) -> Node:
    if not isinstance(node, Nodes.Function):
        return node

    rewritten_args = [_rewrite_once(arg) for arg in node.arguments]
    rewritten = Nodes.Function(node.name, rewritten_args, node.range)

    # Safe peephole: INDEX(ARRAY(x), 0) == x with identical evaluation count.
    # Only apply when ARRAY has exactly one element.
    if rewritten.name.upper() == "INDEX" and len(rewritten.arguments) == 2:
        subject_node, idx_node = rewritten.arguments
        if (
            isinstance(subject_node, Nodes.Function)
            and subject_node.name.upper() == "ARRAY"
            and len(subject_node.arguments) == 1
            and _is_zero_number(idx_node)
        ):
            return subject_node.arguments[0]

        if isinstance(subject_node, Nodes.Function):
            literal_index = _rewrite_index_array_literal(subject_node, idx_node)
            if literal_index is not None:
                return literal_index
        if isinstance(subject_node, Nodes.StringNode):
            literal_index = _rewrite_index_string_literal(subject_node, idx_node)
            if literal_index is not None:
                return literal_index

    # Safe peephole: literal-only slice of literal-only array/string.
    if rewritten.name.upper() == "SLICE" and len(rewritten.arguments) in {1, 2, 3, 4}:
        subject_node = rewritten.arguments[0]
        if isinstance(subject_node, Nodes.Function):
            literal_slice = _rewrite_slice_array_literal(subject_node, rewritten.arguments)
            if literal_slice is not None:
                return literal_slice
        if isinstance(subject_node, Nodes.StringNode):
            literal_slice = _rewrite_slice_string_literal(subject_node, rewritten.arguments)
            if literal_slice is not None:
                return literal_slice

    return rewritten


def apply_peephole_optimizations(nodes: list[Node]) -> list[Node]:
    return [_rewrite_once(node) for node in nodes]
