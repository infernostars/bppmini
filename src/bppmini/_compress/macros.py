from __future__ import annotations

from dataclasses import dataclass

from bxengine.parsing.nodes import Node, Nodes

from .parse import parse_nodes_or_raise
from .render import build_builtin_alias_map, render_program
from .spacing import compress_token_spacing
from .utils import (
    collect_candidate_occurrences,
    collect_macro_call_names,
    short_param_name,
)

_MAX_CANDIDATES_PER_PASS = 1


@dataclass(frozen=True)
class TemplateFunction:
    name: str
    children: tuple[object, ...]  # TemplateFunction | int


@dataclass(frozen=True)
class DefineWrapperMacro:
    name: str
    param_order: tuple[str, str]
    key_param: str
    value_param: str


def _peek_next_macro_name(used_macro_names: set[str], prefix: str, start_index: int = 0) -> tuple[str, int]:
    macro_index = start_index
    while True:
        candidate = f"{prefix}{macro_index}"
        key = f"@{candidate}".upper()
        if key not in used_macro_names:
            return candidate, macro_index
        macro_index += 1


def _claim_next_macro_name(used_macro_names: set[str], prefix: str, start_index: int = 0) -> tuple[str, int]:
    candidate, macro_index = _peek_next_macro_name(used_macro_names, prefix, start_index=start_index)
    used_macro_names.add(f"@{candidate}".upper())
    return candidate, macro_index + 1


def build_template_from_node(
    node: Node,
    placeholders: list[Node],
) -> object | None:
    if isinstance(node, (Nodes.StringNode, Nodes.Number)):
        placeholder_index = len(placeholders)
        placeholders.append(node)
        return placeholder_index
    if isinstance(node, Nodes.Function):
        children: list[object] = []
        for arg in node.arguments:
            built = build_template_from_node(arg, placeholders)
            if built is None:
                return None
            children.append(built)
        return TemplateFunction(node.name, tuple(children))
    return None


def render_template_body(template: object, parameter_names: list[str]) -> str:
    if isinstance(template, int):
        return f"[PARAM {parameter_names[template]}]"
    if isinstance(template, TemplateFunction):
        if not template.children:
            return f"[{template.name}]"
        rendered = " ".join(render_template_body(child, parameter_names) for child in template.children)
        return f"[{template.name} {rendered}]"
    raise TypeError(f"Unexpected template node: {type(template).__name__}")


def _contains_macro_param_access(node: Node) -> bool:
    if not isinstance(node, Nodes.Function):
        return False
    if node.name.upper() in {"PARAM", "PARAMS"}:
        return True
    return any(_contains_macro_param_access(arg) for arg in node.arguments)


def _iter_functions_with_context(
    nodes: list[Node],
    *,
    in_generated_macro_def: bool = False,
    generated_macro_names_upper: set[str] | None = None,
) -> list[tuple[Nodes.Function, bool]]:
    out: list[tuple[Nodes.Function, bool]] = []

    def walk(node: Node, inside_generated: bool) -> None:
        if not isinstance(node, Nodes.Function):
            return
        out.append((node, inside_generated))

        node_upper = node.name.upper()
        if node_upper == "MACRO" and len(node.arguments) >= 3 and isinstance(node.arguments[0], Nodes.StringNode):
            macro_name = node.arguments[0].value.strip()
            if macro_name.startswith("@"):
                macro_name = macro_name[1:]
            generated = (
                generated_macro_names_upper is not None
                and macro_name.upper() in generated_macro_names_upper
            )
            # Macro name + parameter list are still in current context.
            if len(node.arguments) > 0:
                walk(node.arguments[0], inside_generated)
            if len(node.arguments) > 1:
                walk(node.arguments[1], inside_generated)
            walk(node.arguments[2], inside_generated or generated)
            for extra in node.arguments[3:]:
                walk(extra, inside_generated or generated)
            return

        for arg in node.arguments:
            walk(arg, inside_generated)

    for root in nodes:
        walk(root, in_generated_macro_def)
    return out


def _collect_calls(node: Node) -> set[str]:
    calls: set[str] = set()

    def walk(current: Node) -> None:
        if not isinstance(current, Nodes.Function):
            return
        if current.name.startswith("@"):
            calls.add(current.name[1:].upper())
        for arg in current.arguments:
            walk(arg)

    walk(node)
    return calls


def _is_generated_macro_name(name: str, prefix: str) -> bool:
    if not name.startswith(prefix):
        return False
    suffix = name[len(prefix):]
    return suffix.isdigit() and suffix != ""


def _collect_define_wrapper_macros(nodes: list[Node], prefix: str) -> list[DefineWrapperMacro]:
    wrappers: list[DefineWrapperMacro] = []
    for fn, _inside_generated in _iter_functions_with_context(nodes):
        if fn.name.upper() != "MACRO" or len(fn.arguments) < 3:
            continue
        first = fn.arguments[0]
        params = fn.arguments[1]
        body = fn.arguments[2]
        if not isinstance(first, Nodes.StringNode):
            continue
        macro_name = first.value.lstrip("@")
        if not _is_generated_macro_name(macro_name, prefix):
            continue
        if not isinstance(params, Nodes.Function) or params.name.upper() != "ARRAY":
            continue
        if len(params.arguments) != 2:
            continue
        param_names: list[str] = []
        param_name_set: set[str] = set()
        for arg in params.arguments:
            if not isinstance(arg, Nodes.StringNode):
                param_names.clear()
                break
            param_names.append(arg.value)
            param_name_set.add(arg.value)
        if len(param_names) != 2:
            continue
        if not isinstance(body, Nodes.Function) or body.name.upper() != "DEFINE" or len(body.arguments) != 2:
            continue
        key_arg = body.arguments[0]
        value_arg = body.arguments[1]
        if not (
            isinstance(key_arg, Nodes.Function)
            and key_arg.name.upper() == "PARAM"
            and len(key_arg.arguments) == 1
            and isinstance(key_arg.arguments[0], Nodes.StringNode)
        ):
            continue
        if not (
            isinstance(value_arg, Nodes.Function)
            and value_arg.name.upper() == "PARAM"
            and len(value_arg.arguments) == 1
            and isinstance(value_arg.arguments[0], Nodes.StringNode)
        ):
            continue
        key_param = key_arg.arguments[0].value
        value_param = value_arg.arguments[0].value
        if key_param not in param_name_set or value_param not in param_name_set:
            continue
        wrappers.append(
            DefineWrapperMacro(
                name=macro_name,
                param_order=(param_names[0], param_names[1]),
                key_param=key_param,
                value_param=value_param,
            )
        )
    return wrappers


def _rewrite_defines_with_wrapper_macros(nodes: list[Node], wrappers: list[DefineWrapperMacro]) -> list[Node]:
    if not wrappers:
        return nodes

    alias_map = build_builtin_alias_map()

    def render_len(node: Node) -> int:
        return len(render_program([node], alias_map))

    def try_replace_define(fn: Nodes.Function) -> Nodes.Function:
        if fn.name.upper() != "DEFINE" or len(fn.arguments) != 2:
            return fn
        define_len = render_len(fn)
        best_call: Nodes.Function | None = None
        best_gain = 0
        for wrapper in wrappers:
            param_values: dict[str, Node] = {
                wrapper.key_param: fn.arguments[0],
                wrapper.value_param: fn.arguments[1],
            }
            call_args: list[Node] = []
            valid = True
            for param_name in wrapper.param_order:
                value = param_values.get(param_name)
                if value is None:
                    valid = False
                    break
                call_args.append(value)
            if not valid:
                continue
            call_node = Nodes.Function(f"@{wrapper.name}", call_args, fn.range)
            gain = define_len - render_len(call_node)
            if gain > best_gain:
                best_gain = gain
                best_call = call_node
        return best_call if best_call is not None else fn

    def walk(node: Node, *, in_macro_body: bool = False, macro_part: str | None = None) -> Node:
        if not isinstance(node, Nodes.Function):
            return node
        if node.name.upper() == "MACRO":
            new_args: list[Node] = []
            for index, arg in enumerate(node.arguments):
                part = "macro_body" if index >= 2 else ("macro_name" if index == 0 else "macro_params")
                new_args.append(
                    walk(
                        arg,
                        in_macro_body=in_macro_body or part == "macro_body",
                        macro_part=part,
                    )
                )
            return Nodes.Function(node.name, new_args, node.range)
        if in_macro_body or macro_part in {"macro_name", "macro_params"}:
            return Nodes.Function(
                node.name,
                [walk(arg, in_macro_body=in_macro_body, macro_part=macro_part) for arg in node.arguments],
                node.range,
            )
        candidate = try_replace_define(node)
        if candidate is not node:
            return candidate
        return Nodes.Function(
            node.name,
            [walk(arg, in_macro_body=False, macro_part=None) for arg in node.arguments],
            node.range,
        )

    return [walk(node) for node in nodes]


def _rewrite_node_with_macro_rename(node: Node, rename_map: dict[str, str]) -> Node:
    if not isinstance(node, Nodes.Function):
        return node

    new_name = node.name
    if node.name.startswith("@"):
        key = node.name[1:].upper()
        mapped = rename_map.get(key)
        if mapped is not None:
            new_name = f"@{mapped}"

    new_args = [_rewrite_node_with_macro_rename(arg, rename_map) for arg in node.arguments]
    if new_name.upper() == "MACRO" and new_args and isinstance(new_args[0], Nodes.StringNode):
        key = new_args[0].value.lstrip("@").upper()
        mapped = rename_map.get(key)
        if mapped is not None:
            new_args[0] = Nodes.StringNode(mapped, new_args[0].range)

    return Nodes.Function(new_name, new_args, node.range)


def optimize_generated_macros(code: str, prefix: str) -> str:
    _, nodes = parse_nodes_or_raise(code)

    generated_defs: dict[str, Nodes.Function] = {}
    generated_plain_by_upper: dict[str, str] = {}
    for fn, _inside_generated in _iter_functions_with_context(nodes):
        if fn.name.upper() != "MACRO" or not fn.arguments:
            continue
        first = fn.arguments[0]
        if not isinstance(first, Nodes.StringNode):
            continue
        name = first.value.lstrip("@")
        if not _is_generated_macro_name(name, prefix):
            continue
        name_upper = name.upper()
        generated_defs[name_upper] = fn
        generated_plain_by_upper[name_upper] = name

    if not generated_defs:
        return code

    # Build a generated-macro call graph and determine externally-reachable
    # generated macros. Only reachable generated macros are kept.
    call_graph: dict[str, set[str]] = {}
    for name_upper, macro_def in generated_defs.items():
        if len(macro_def.arguments) < 3:
            call_graph[name_upper] = set()
            continue
        calls = _collect_calls(macro_def.arguments[2])
        call_graph[name_upper] = {c for c in calls if c in generated_defs}

    external_roots: set[str] = set()
    for fn, inside_generated in _iter_functions_with_context(
        nodes,
        generated_macro_names_upper=set(generated_defs.keys()),
    ):
        if not fn.name.startswith("@"):
            continue
        called = fn.name[1:].upper()
        if called not in generated_defs:
            continue
        if not inside_generated:
            external_roots.add(called)

    reachable: set[str] = set()
    stack = list(external_roots)
    while stack:
        current = stack.pop()
        if current in reachable:
            continue
        reachable.add(current)
        stack.extend(call_graph.get(current, set()))

    if not reachable:
        return code

    # Usage counts for stable, size-biased renaming among reachable generated
    # macros: most-used macros get the shortest existing names.
    usage: dict[str, int] = {name: 0 for name in reachable}
    for fn, _inside_generated in _iter_functions_with_context(
        nodes,
        generated_macro_names_upper=set(generated_defs.keys()),
    ):
        if not fn.name.startswith("@"):
            continue
        called = fn.name[1:].upper()
        if called in usage:
            usage[called] += 1

    reachable_names = sorted(reachable)
    shortest_names_plain = sorted(
        (generated_plain_by_upper[name] for name in reachable_names),
        key=lambda n: (len(n), n),
    )
    by_usage = sorted(reachable_names, key=lambda n: (-usage[n], len(generated_plain_by_upper[n]), n))
    rename_upper_to_plain: dict[str, str] = {}
    for old_name, new_name_plain in zip(by_usage, shortest_names_plain):
        rename_upper_to_plain[old_name] = new_name_plain

    rewritten_nodes: list[Node] = []
    for node in nodes:
        if isinstance(node, Nodes.Function) and node.name.upper() == "MACRO" and node.arguments:
            first = node.arguments[0]
            if isinstance(first, Nodes.StringNode):
                key = first.value.lstrip("@").upper()
                if key in generated_defs and key not in reachable:
                    continue
        rewritten_nodes.append(_rewrite_node_with_macro_rename(node, rename_upper_to_plain))

    define_wrappers = _collect_define_wrapper_macros(rewritten_nodes, prefix)
    rewritten_nodes = _rewrite_defines_with_wrapper_macros(rewritten_nodes, define_wrappers)

    return render_program(rewritten_nodes, build_builtin_alias_map())


def pool_literals_once(code: str, prefix: str) -> str:
    _, nodes = parse_nodes_or_raise(code)
    used_macro_names = collect_macro_call_names(nodes)
    occurrences: dict[str, list[tuple[int, int]]] = {}

    def walk(node: Node, parent_name: str | None, macro_part: str | None = None) -> None:
        if isinstance(node, Nodes.Function):
            node_upper = node.name.upper()
            if node_upper == "MACRO":
                if len(node.arguments) > 0:
                    walk(node.arguments[0], None, "macro_name")
                if len(node.arguments) > 1:
                    walk(node.arguments[1], None, "macro_params")
                if len(node.arguments) > 2:
                    walk(node.arguments[2], None, "macro_body")
                return
            for arg in node.arguments:
                walk(arg, node_upper, macro_part)
            return
        if not isinstance(node, (Nodes.StringNode, Nodes.Number)):
            return
        if parent_name in {"DEFINE", "VAR", "PARAM", "PARAMS", "MACRO"}:
            return
        if macro_part in {"macro_name", "macro_params"}:
            return
        literal_slice = code[node.range.cursor_start : node.range.cursor_end]
        occurrences.setdefault(literal_slice, []).append((node.range.cursor_start, node.range.cursor_end))

    for root in nodes:
        walk(root, None, None)

    candidates = sorted(
        (
            (literal, spans)
            for literal, spans in occurrences.items()
            if len(spans) >= 2
        ),
        key=lambda item: (len(item[0]) * len(item[1]), len(item[0])),
        reverse=True,
    )
    if not candidates:
        return code

    next_macro_name, _ = _peek_next_macro_name(used_macro_names, prefix)
    call = f"[@{next_macro_name}]"

    ranked_by_gain: list[tuple[int, str, list[tuple[int, int]]]] = []
    for literal, spans in candidates:
        original_len = len(literal) * len(spans)
        definition = f"[MACRO {next_macro_name} [ARRAY] {literal}]"
        replacement_len = len(definition) + (len(call) * len(spans))
        gain = original_len - replacement_len
        if gain > 0:
            ranked_by_gain.append((gain, literal, spans))
    ranked_by_gain.sort(key=lambda item: (item[0], len(item[2])), reverse=True)

    occupied: list[tuple[int, int]] = []
    replacements: list[tuple[int, int, str]] = []
    definitions: list[str] = []
    macro_index = 0
    selected = 0
    for _gain, literal, spans in ranked_by_gain:
        if any(
            not (end <= used_start or start >= used_end)
            for start, end in spans
            for used_start, used_end in occupied
        ):
            continue
        macro_name, macro_index = _claim_next_macro_name(used_macro_names, prefix, start_index=macro_index)
        call_text = f"[@{macro_name}]"
        definition = f"[MACRO {macro_name} [ARRAY] {literal}]"
        definitions.append(definition)
        for start, end in spans:
            occupied.append((start, end))
            replacements.append((start, end, call_text))
        selected += 1
        if selected >= _MAX_CANDIDATES_PER_PASS:
            break

    if not replacements:
        return code
    updated = code
    for start, end, replacement in sorted(replacements, key=lambda entry: entry[0], reverse=True):
        updated = updated[:start] + replacement + updated[end:]
    return "".join(definitions) + updated


def extract_parameterized_macros_once(code: str, prefix: str) -> str:
    _, nodes = parse_nodes_or_raise(code)
    used_macro_names = collect_macro_call_names(nodes)

    occurrences_by_template: dict[tuple[object, int], list[tuple[int, int, tuple[str, ...], int]]] = {}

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
            and not (in_macro_body and _contains_macro_param_access(node))
        ):
            placeholders: list[Node] = []
            template = build_template_from_node(node, placeholders)
            if isinstance(template, TemplateFunction) and placeholders:
                values: list[str] = []
                for placeholder in placeholders:
                    values.append(code[placeholder.range.cursor_start : placeholder.range.cursor_end])
                key = (template, len(placeholders))
                span_len = node.range.cursor_end - node.range.cursor_start
                occurrences_by_template.setdefault(key, []).append(
                    (node.range.cursor_start, node.range.cursor_end, tuple(values), span_len)
                )

        for arg in node.arguments:
            walk(arg, macro_part)

    for root in nodes:
        walk(root, None)

    ranked = sorted(
        (
            (key, occs)
            for key, occs in occurrences_by_template.items()
            if len(occs) >= 2
        ),
        key=lambda item: (sum(o[3] for o in item[1]), len(item[1])),
        reverse=True,
    )

    candidate_name, _ = _peek_next_macro_name(used_macro_names, prefix)
    ranked_by_gain: list[tuple[int, object, int, list[tuple[int, int, tuple[str, ...], int]]]] = []
    for (template, placeholder_count), occs in ranked:
        parameter_names = [short_param_name(i) for i in range(placeholder_count)]
        body_text = render_template_body(template, parameter_names)
        params_array = " ".join(parameter_names)
        definition_text = f"[MACRO {candidate_name} [ARRAY {params_array}] {body_text}]"
        original_total = sum((end - start) for start, end, _, _ in occs)
        replacement_total = len(definition_text)
        for _, _, values, _ in occs:
            args_text = " ".join(values)
            replacement_total += len(f"[@{candidate_name} {args_text}]")
        gain = original_total - replacement_total
        if gain <= 0:
            continue
        ranked_by_gain.append((gain, template, placeholder_count, occs))
    ranked_by_gain.sort(key=lambda item: (item[0], len(item[3])), reverse=True)

    if not ranked_by_gain:
        return code

    updated = code
    occupied: list[tuple[int, int]] = []
    replacements: list[tuple[int, int, str]] = []
    definitions: list[str] = []
    macro_index = 0
    selected = 0
    for _gain, template, placeholder_count, occs in ranked_by_gain:
        occ_spans = [(start, end) for start, end, _, _ in occs]
        if any(
            not (end <= used_start or start >= used_end)
            for start, end in occ_spans
            for used_start, used_end in occupied
        ):
            continue
        macro_name, macro_index = _claim_next_macro_name(used_macro_names, prefix, start_index=macro_index)
        parameter_names = [short_param_name(i) for i in range(placeholder_count)]
        body_text = render_template_body(template, parameter_names)
        params_array = " ".join(parameter_names)
        definitions.append(f"[MACRO {macro_name} [ARRAY {params_array}] {body_text}]")

        for start, end, values, _ in occs:
            args_text = " ".join(values)
            replacements.append((start, end, f"[@{macro_name} {args_text}]"))
            occupied.append((start, end))
        selected += 1
        if selected >= _MAX_CANDIDATES_PER_PASS:
            break

    if not replacements:
        return code
    for start, end, replacement in sorted(replacements, key=lambda entry: entry[0], reverse=True):
        updated = updated[:start] + replacement + updated[end:]
    return "".join(definitions) + updated


def extract_macros_once(code: str, prefix: str) -> str:
    _, nodes = parse_nodes_or_raise(code)
    used_macro_names = collect_macro_call_names(nodes)
    occurrences = collect_candidate_occurrences(code, nodes)

    # Gross potential (ignoring macro definition overhead) for candidate ordering.
    ranked_candidates = sorted(
        (
            (snippet, spans)
            for snippet, spans in occurrences.items()
            if len(spans) >= 2
        ),
        key=lambda item: (len(item[0]) * (len(item[1]) - 1), len(item[0])),
        reverse=True,
    )

    if not ranked_candidates:
        return code

    candidate_name, _ = _peek_next_macro_name(used_macro_names, prefix)
    call_text = f"[@{candidate_name}]"
    ranked_by_gain: list[tuple[int, str, list[tuple[int, int]]]] = []
    for snippet, spans in ranked_candidates:
        definition_text = f"[MACRO {candidate_name} [ARRAY] {snippet}]"
        gain = (len(spans) * len(snippet)) - (len(definition_text) + len(spans) * len(call_text))
        if gain <= 0:
            continue
        ranked_by_gain.append((gain, snippet, spans))
    ranked_by_gain.sort(key=lambda item: (item[0], len(item[2])), reverse=True)

    if not ranked_by_gain:
        return code

    updated = code
    occupied: list[tuple[int, int]] = []
    replacements: list[tuple[int, int, str]] = []
    definitions: list[str] = []
    macro_index = 0
    selected = 0
    for _gain, snippet, spans in ranked_by_gain:
        if any(
            not (end <= used_start or start >= used_end)
            for start, end in spans
            for used_start, used_end in occupied
        ):
            continue
        macro_name, macro_index = _claim_next_macro_name(used_macro_names, prefix, start_index=macro_index)
        call_text = f"[@{macro_name}]"
        definitions.append(f"[MACRO {macro_name} [ARRAY] {snippet}]")
        for start, end in spans:
            replacements.append((start, end, call_text))
            occupied.append((start, end))
        selected += 1
        if selected >= _MAX_CANDIDATES_PER_PASS:
            break

    if not replacements:
        return code
    for start, end, replacement in sorted(replacements, key=lambda entry: entry[0], reverse=True):
        updated = updated[:start] + replacement + updated[end:]
    return "".join(definitions) + updated


def extract_macros_if_smaller(code: str, macro_prefix: str) -> str:
    current = code
    for _ in range(128):
        next_code = pool_literals_once(current, macro_prefix)
        next_code = extract_parameterized_macros_once(next_code, macro_prefix)
        next_code = extract_macros_once(next_code, macro_prefix)
        if next_code == current:
            break
        current = next_code
    optimized = optimize_generated_macros(current, macro_prefix)
    current_compact = compress_token_spacing(current, strip_whitespace_only_outer=False)
    optimized_compact = compress_token_spacing(optimized, strip_whitespace_only_outer=False)
    return optimized_compact if len(optimized_compact) <= len(current_compact) else current
