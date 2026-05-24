from __future__ import annotations

from bxengine.parsing.nodes import Node, Nodes

from .parse import parse_nodes_or_raise

COMMENT_FN_NAMES = {"#", "//"}


def _is_side_effect_free_comment_argument(node: Node) -> bool:
    if isinstance(node, (Nodes.StringNode, Nodes.Number)):
        return True
    if isinstance(node, Nodes.Function):
        return False
    return False


def _is_safe_comment_node(node: Node) -> bool:
    if not (isinstance(node, Nodes.Function) and node.name in COMMENT_FN_NAMES):
        return False
    return all(_is_side_effect_free_comment_argument(arg) for arg in node.arguments)


def strip_comment_blocks_source(code: str) -> str:
    _, nodes = parse_nodes_or_raise(code)

    spans: list[tuple[int, int]] = []
    for node in nodes:
        if _is_safe_comment_node(node):
            spans.append((node.range.cursor_start, node.range.cursor_end))

    if not spans:
        return code

    updated = code
    for start, end in sorted(spans, key=lambda span: span[0], reverse=True):
        updated = updated[:start] + updated[end:]
    return updated


def drop_top_level_comment_nodes(nodes: list[Node]) -> list[Node]:
    return [
        node
        for node in nodes
        if not _is_safe_comment_node(node)
    ]


def strip_hash_comments_source(code: str) -> str:
    # Backward-compatible alias.
    return strip_comment_blocks_source(code)


def drop_top_level_hash_comment_nodes(nodes: list[Node]) -> list[Node]:
    # Backward-compatible alias.
    return drop_top_level_comment_nodes(nodes)
