from __future__ import annotations

from .comments import drop_top_level_comment_nodes, strip_comment_blocks_source
from .fold import fold_constants
from .macros import extract_macros_if_smaller
from .parse import parse_nodes_or_raise, parse_tokens_or_raise
from .peephole import apply_peephole_optimizations
from .render import build_builtin_alias_map, render_program
from .spacing import compress_token_spacing
from .utils import normalize_macro_prefix
from .variables import build_variable_override_map, build_variable_override_spans


def compress_code(
    code: str,
    *,
    strip_comments: bool = False,
    strip_hash_comments: bool = False,
    enable_peephole_optimizations: bool = True,
    strip_whitespace_only_outer: bool = False,
    override_variable_prefix: str | None = None,
    minify_all_variables: bool = False,
    generated_macro_prefix: str | None = None,
) -> str:
    should_strip_comments = strip_comments or strip_hash_comments
    if should_strip_comments:
        code = strip_comment_blocks_source(code)

    tokens = parse_tokens_or_raise(code)

    variable_replacements: dict[tuple[int, int], str] = {}
    if override_variable_prefix is not None or minify_all_variables:
        name_map = build_variable_override_map(
            code,
            tokens,
            override_variable_prefix,
            minify_all_variables=minify_all_variables,
        )
        variable_replacements = build_variable_override_spans(code, tokens, name_map)

    compressed = compress_token_spacing(
        code,
        strip_whitespace_only_outer=strip_whitespace_only_outer,
        variable_replacements=variable_replacements,
    )

    _, normalized_nodes = parse_nodes_or_raise(compressed)
    unfolded_nodes = normalized_nodes
    folded_nodes = fold_constants(normalized_nodes)

    if enable_peephole_optimizations:
        unfolded_nodes = apply_peephole_optimizations(unfolded_nodes)
        folded_nodes = apply_peephole_optimizations(folded_nodes)

    alias_map = build_builtin_alias_map()
    unfolded_rendered = compress_token_spacing(
        render_program(unfolded_nodes, alias_map),
        strip_whitespace_only_outer=strip_whitespace_only_outer,
    )
    folded_rendered = compress_token_spacing(
        render_program(folded_nodes, alias_map),
        strip_whitespace_only_outer=strip_whitespace_only_outer,
    )
    compressed = folded_rendered if len(folded_rendered) <= len(unfolded_rendered) else unfolded_rendered

    if should_strip_comments:
        _, comment_nodes = parse_nodes_or_raise(compressed)
        comment_nodes = drop_top_level_comment_nodes(comment_nodes)
        compressed = compress_token_spacing(
            render_program(comment_nodes, alias_map),
            strip_whitespace_only_outer=strip_whitespace_only_outer,
        )

    if generated_macro_prefix is not None:
        compressed = extract_macros_if_smaller(
            compressed,
            normalize_macro_prefix(generated_macro_prefix),
        )
        compressed = compress_token_spacing(
            compressed,
            strip_whitespace_only_outer=strip_whitespace_only_outer,
        )
    return compressed
