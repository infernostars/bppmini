from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CompressionModeDefaults:
    strip_comments: bool
    strip_whitespace_only_outer: bool
    minify_all_variables: bool
    generated_macro_prefix: str | None
    enable_peephole_optimizations: bool


@dataclass(frozen=True)
class CompressionModeOptions:
    strip_comments: bool
    strip_whitespace_only_outer: bool
    minify_all_variables: bool
    generated_macro_prefix: str | None
    enable_peephole_optimizations: bool


MODE_DEFAULTS: dict[str, CompressionModeDefaults] = {
    # Program mode keeps outer whitespace intact, but enables every other
    # built-in compression pass by default.
    "program": CompressionModeDefaults(
        strip_comments=True,
        strip_whitespace_only_outer=False,
        minify_all_variables=True,
        generated_macro_prefix="m",
        enable_peephole_optimizations=True,
    ),
    # Library mode enables all current compression passes by default.
    "library": CompressionModeDefaults(
        strip_comments=True,
        strip_whitespace_only_outer=True,
        minify_all_variables=True,
        generated_macro_prefix="m",
        enable_peephole_optimizations=True,
    ),
}


def mode_names() -> tuple[str, ...]:
    return tuple(MODE_DEFAULTS.keys())


def mode_defaults(mode: str) -> CompressionModeDefaults:
    try:
        return MODE_DEFAULTS[mode]
    except KeyError as exc:
        known = ", ".join(MODE_DEFAULTS.keys())
        raise ValueError(f"unknown compression mode {mode!r}; known modes: {known}") from exc


def resolve_mode_options(
    *,
    mode: str,
    strip_comments: bool | None = None,
    strip_hash_comments: bool = False,
    strip_outer_whitespace: bool | None = None,
    minify_all_variables: bool | None = None,
    enable_peephole_optimizations: bool | None = None,
    generated_macro_prefix: str | None = None,
    disable_generated_macros: bool = False,
) -> CompressionModeOptions:
    defaults = mode_defaults(mode)
    resolved_strip_comments = defaults.strip_comments if strip_comments is None else strip_comments
    if strip_hash_comments:
        resolved_strip_comments = True

    resolved_strip_outer_whitespace = (
        defaults.strip_whitespace_only_outer
        if strip_outer_whitespace is None
        else strip_outer_whitespace
    )
    resolved_minify_all_variables = (
        defaults.minify_all_variables
        if minify_all_variables is None
        else minify_all_variables
    )
    resolved_peephole_optimizations = (
        defaults.enable_peephole_optimizations
        if enable_peephole_optimizations is None
        else enable_peephole_optimizations
    )
    resolved_generated_macro_prefix = None
    if not disable_generated_macros:
        resolved_generated_macro_prefix = (
            generated_macro_prefix
            if generated_macro_prefix is not None
            else defaults.generated_macro_prefix
        )

    return CompressionModeOptions(
        strip_comments=resolved_strip_comments,
        strip_whitespace_only_outer=resolved_strip_outer_whitespace,
        minify_all_variables=resolved_minify_all_variables,
        generated_macro_prefix=resolved_generated_macro_prefix,
        enable_peephole_optimizations=resolved_peephole_optimizations,
    )
