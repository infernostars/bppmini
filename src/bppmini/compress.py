from __future__ import annotations

import argparse
import os
import sys


def _bootstrap_import_path() -> None:
    try:
        import bxengine  # noqa: F401
        return
    except Exception:
        pass

    here = os.path.abspath(__file__)
    project_src = os.path.dirname(os.path.dirname(here))
    package_dir = os.path.dirname(here)

    for candidate in (project_src, package_dir):
        if candidate and candidate not in sys.path:
            sys.path.insert(0, candidate)


_bootstrap_import_path()

try:
    from ._compress import compress_code
    from ._compress.modes import mode_names, resolve_mode_options
except ImportError:
    from _compress import compress_code
    from _compress.modes import mode_names, resolve_mode_options


def main() -> int:
    parser = argparse.ArgumentParser(description="Compress B++ code")
    parser.add_argument("file", nargs="?", help="Path to a B++ file")
    parser.add_argument("-e", "--eval", metavar="CODE", help="Inline code to compress")
    parser.add_argument(
        "-m",
        "--mode",
        choices=mode_names(),
        default="program",
        help='Compression mode preset. "program" keeps outer whitespace; "library" strips it.',
    )
    parser.add_argument("-o", "--output", help="Write compressed code to this file")
    parser.add_argument(
        "--strip-outer-whitespace",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Enable or disable dropping whitespace-only top-level text segments",
    )
    parser.add_argument(
        "--strip-comments",
        action=argparse.BooleanOptionalAction,
        default=None,
        help='Enable or disable dropping top-level side-effect-free comment blocks ("[# ...]" / "[// ...]")',
    )
    parser.add_argument(
        "--strip-hash-comments",
        action="store_true",
        help='Alias for --strip-comments; kept for compatibility',
    )
    parser.add_argument(
        "--override-variable-prefix",
        metavar="ID",
        help='Rename DEFINE/VAR names that start with this prefix into "_0", "_1", ...',
    )
    parser.add_argument(
        "--minify-all-variables",
        action=argparse.BooleanOptionalAction,
        default=None,
        help='Enable or disable renaming all literal DEFINE/VAR names into "_0", "_1", ...',
    )
    parser.add_argument(
        "--generated-macro-prefix",
        metavar="PREFIX",
        help="Generate macros for repeated literals and function blocks when it shrinks output",
    )
    parser.add_argument(
        "--no-generated-macros",
        action="store_true",
        help="Disable generated macro extraction regardless of mode defaults",
    )
    parser.add_argument(
        "--peephole-optimizations",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Enable or disable safe peephole optimizations",
    )
    args = parser.parse_args()

    if args.eval is None and args.file is None:
        parser.error("provide either --eval CODE or a file path")

    if args.eval is not None:
        source = args.eval
    else:
        with open(args.file, "r", encoding="utf-8") as f:
            source = f.read()

    if args.no_generated_macros and args.generated_macro_prefix is not None:
        parser.error("cannot combine --no-generated-macros with --generated-macro-prefix")

    mode_options = resolve_mode_options(
        mode=args.mode,
        strip_comments=args.strip_comments,
        strip_hash_comments=args.strip_hash_comments,
        strip_outer_whitespace=args.strip_outer_whitespace,
        minify_all_variables=args.minify_all_variables,
        enable_peephole_optimizations=args.peephole_optimizations,
        generated_macro_prefix=args.generated_macro_prefix,
        disable_generated_macros=args.no_generated_macros,
    )
    resolved_macro_prefix = mode_options.generated_macro_prefix
    if resolved_macro_prefix is not None:
        resolved_macro_prefix = str(resolved_macro_prefix)

    try:
        compressed = compress_code(
            source,
            strip_comments=mode_options.strip_comments,
            strip_whitespace_only_outer=mode_options.strip_whitespace_only_outer,
            override_variable_prefix=args.override_variable_prefix,
            minify_all_variables=mode_options.minify_all_variables,
            generated_macro_prefix=resolved_macro_prefix,
            enable_peephole_optimizations=mode_options.enable_peephole_optimizations,
        )
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(compressed)
    else:
        print(compressed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
