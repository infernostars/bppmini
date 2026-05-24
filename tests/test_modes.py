from __future__ import annotations

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BPPMINI_SRC = os.path.join(ROOT, "src")
BXENGINE_SRC = os.path.join(ROOT, "bxengine_src", "src")

for path in (BPPMINI_SRC, BXENGINE_SRC, ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)

from bppmini.compress import compress_code
from src.bppmini._compress.modes import mode_names, resolve_mode_options


class CompressionModeTests(unittest.TestCase):
    def test_mode_names_include_program_and_library(self) -> None:
        names = mode_names()
        self.assertIn("program", names)
        self.assertIn("library", names)

    def test_program_mode_defaults(self) -> None:
        options = resolve_mode_options(mode="program")
        self.assertTrue(options.strip_comments)
        self.assertFalse(options.strip_whitespace_only_outer)
        self.assertTrue(options.minify_all_variables)
        self.assertEqual(options.generated_macro_prefix, "m")
        self.assertTrue(options.enable_peephole_optimizations)

    def test_library_mode_defaults(self) -> None:
        options = resolve_mode_options(mode="library")
        self.assertTrue(options.strip_comments)
        self.assertTrue(options.strip_whitespace_only_outer)
        self.assertTrue(options.minify_all_variables)
        self.assertEqual(options.generated_macro_prefix, "m")
        self.assertTrue(options.enable_peephole_optimizations)

    def test_mode_profile_changes_outer_whitespace_behavior(self) -> None:
        code = "  [# comment][DEFINE foo 1][VAR foo]  "

        program_opts = resolve_mode_options(mode="program")
        compressed_program = compress_code(
            code,
            strip_comments=program_opts.strip_comments,
            strip_whitespace_only_outer=program_opts.strip_whitespace_only_outer,
            minify_all_variables=program_opts.minify_all_variables,
            generated_macro_prefix=program_opts.generated_macro_prefix,
            enable_peephole_optimizations=program_opts.enable_peephole_optimizations,
        )

        library_opts = resolve_mode_options(mode="library")
        compressed_library = compress_code(
            code,
            strip_comments=library_opts.strip_comments,
            strip_whitespace_only_outer=library_opts.strip_whitespace_only_outer,
            minify_all_variables=library_opts.minify_all_variables,
            generated_macro_prefix=library_opts.generated_macro_prefix,
            enable_peephole_optimizations=library_opts.enable_peephole_optimizations,
        )

        self.assertIn(" ", compressed_program)
        self.assertEqual(compressed_library, "[DEFINE _0 1][VAR _0]")

    def test_disable_minify_overrides_program_mode(self) -> None:
        options = resolve_mode_options(mode="program", minify_all_variables=False)
        self.assertFalse(options.minify_all_variables)

        code = '[DEFINE foo 1][VAR foo]'
        compressed = compress_code(
            code,
            strip_comments=options.strip_comments,
            strip_whitespace_only_outer=options.strip_whitespace_only_outer,
            minify_all_variables=options.minify_all_variables,
            generated_macro_prefix=options.generated_macro_prefix,
            enable_peephole_optimizations=options.enable_peephole_optimizations,
        )
        self.assertEqual(compressed, "[DEFINE foo 1][VAR foo]")

    def test_disable_generated_macros_override(self) -> None:
        options = resolve_mode_options(mode="program", disable_generated_macros=True)
        self.assertIsNone(options.generated_macro_prefix)

    def test_disable_peephole_override(self) -> None:
        options = resolve_mode_options(mode="program", enable_peephole_optimizations=False)
        self.assertFalse(options.enable_peephole_optimizations)


if __name__ == "__main__":
    unittest.main()
