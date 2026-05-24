from __future__ import annotations

from bxengine.parsing.nodes import Node, Nodes
from bxengine.runtime.extensions.builtin import BuiltinExtension

from .text import escape_outer_text, render_string_literal


def build_builtin_alias_map() -> dict[str, str]:
    alias_map: dict[str, str] = {}
    extension = BuiltinExtension()

    for attr_name in dir(extension):
        if attr_name.startswith("_"):
            continue
        attr = getattr(extension, attr_name, None)
        if not callable(attr) or not getattr(attr, "_is_bpp_function", False):
            continue
        primary = str(getattr(attr, "_bpp_function_name", attr_name))
        aliases = [str(a) for a in getattr(attr, "_bpp_function_aliases", ())]
        candidates = [primary, *aliases]
        shortest = min(candidates, key=lambda s: (len(s), s.upper()))
        for candidate in candidates:
            key = candidate.upper()
            current = alias_map.get(key)
            if current is None or (len(shortest), shortest.upper()) < (len(current), current.upper()):
                alias_map[key] = shortest

    return alias_map


def render_node(node: Node, alias_map: dict[str, str]) -> str:
    if isinstance(node, Nodes.OuterText):
        return escape_outer_text(node.value)
    if isinstance(node, Nodes.Number):
        return node.value
    if isinstance(node, Nodes.StringNode):
        return render_string_literal(node.value)
    if isinstance(node, Nodes.Function):
        fn_name = node.name
        if not fn_name.startswith("@"):
            fn_name = alias_map.get(fn_name.upper(), fn_name)
        if not node.arguments:
            return f"[{fn_name}]"
        rendered_args = " ".join(render_node(arg, alias_map) for arg in node.arguments)
        return f"[{fn_name} {rendered_args}]"
    raise TypeError(f"Unsupported node type while rendering: {type(node).__name__}")


def render_program(nodes: list[Node], alias_map: dict[str, str]) -> str:
    parts: list[str] = []
    for node in nodes:
        if isinstance(node, (Nodes.OuterText, Nodes.Function)):
            parts.append(render_node(node, alias_map))
            continue
        if isinstance(node, Nodes.StringNode):
            parts.append(escape_outer_text(node.value))
            continue
        if isinstance(node, Nodes.Number):
            parts.append(escape_outer_text(node.value))
            continue
        parts.append(render_node(node, alias_map))
    return "".join(parts)
