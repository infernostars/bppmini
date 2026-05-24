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
from src.bppmini._compress.macros import optimize_generated_macros
from bxengine.parsing.parser import Parser, ParsingResult
from bxengine.runtime.executor import Executor, ExecutorResult
from bxengine.runtime.extensions.builtin import BuiltinExtension
from bxengine.tokenizer.tokenize import TokenizationResult, Tokenizer


def _evaluate(code: str) -> tuple:
    tok = Tokenizer.tokenize(code)
    if isinstance(tok, TokenizationResult.Error):
        return ("token_error",)

    par = Parser.parse(code, tok.tokens)
    if isinstance(par, ParsingResult.Error):
        return ("parse_error",)

    exe = Executor(extensions=[BuiltinExtension()])
    res = exe.execute(par.nodes)
    if isinstance(res, ExecutorResult.Error):
        return ("runtime_error", type(res.exception).__name__)

    return ("ok", res.output)


def _assert_runtime_equivalent(
    testcase: unittest.TestCase,
    code: str,
    **compress_options: object,
) -> str:
    compressed = compress_code(code, **compress_options)
    testcase.assertEqual(_evaluate(code), _evaluate(compressed))
    return compressed


class CompressionCompatibilityTests(unittest.TestCase):
    def test_default_compression_runtime_equivalence(self) -> None:
        samples = [
            'Hello [CONCAT "world" "!"] end',
            '[IF [COMPARE 5 ">" 3] "bigger" "smaller"]',
            '[DEFINE x 1][DEFINE y 2][MATH [VAR x] + [VAR y] * 5]',
            '[MACRO greet [ARRAY "name"] [CONCAT "hi " [PARAM name]]][@greet Bob]',
            '[CONCAT [ARRAY 1 2 3] [ARRAY 4 5]]',
            r'\\[escaped-open\\] [CONCAT "a" "b"]',
        ]
        for code in samples:
            with self.subTest(code=code):
                _assert_runtime_equivalent(self, code)

    def test_equivalence_with_size_options(self) -> None:
        code = (
            '[DEFINE fooA 10][DEFINE fooB 20]'
            '[CONCAT [VAR fooA] "-"][CONCAT [VAR fooB] "-"]'
            '[INDEX [ARRAY 12345678901234567890 12345678901234567890] 0]'
            '[INDEX [ARRAY 12345678901234567890 12345678901234567890] 1]'
        )
        _assert_runtime_equivalent(
            self,
            code,
            override_variable_prefix="foo",
            generated_macro_prefix="m",
        )

    def test_strip_comments_removes_side_effect_free_hash_and_slash_comments(self) -> None:
        code = '[# legacy comment][// new comment][ADD 1 2]'
        compressed = _assert_runtime_equivalent(self, code, strip_comments=True)
        self.assertNotIn("[#", compressed)
        self.assertNotIn("[//", compressed)

    def test_strip_comments_preserves_side_effectful_hash_comment(self) -> None:
        code = '[DEFINE x 1][# [DEFINE x 2]][VAR x]'
        compressed = _assert_runtime_equivalent(self, code, strip_comments=True)
        self.assertIn("[#", compressed)

    def test_strip_comments_keeps_conservative_slash_comment_with_nested_call(self) -> None:
        code = '[DEFINE x 1][// [DEFINE x 2]][VAR x]'
        compressed = _assert_runtime_equivalent(self, code, strip_comments=True)
        self.assertIn("[//", compressed)

    def test_strip_comments_after_constant_folding(self) -> None:
        code = '[IF 1 [# folded-comment] [# dead-branch]]'
        compressed = _assert_runtime_equivalent(self, code, strip_comments=True)
        self.assertNotIn("[#", compressed)

    def test_macro_extraction_does_not_rewrite_inside_macro_definitions(self) -> None:
        code = (
            '[MACRO ab [ARRAY a b] [CONCAT [PARAM a] [PARAM b]]][@ab x y]'
            '[MACRO cd [ARRAY c d] [CONCAT [PARAM c] [PARAM d]]][@cd m n]'
        )
        compressed = _assert_runtime_equivalent(self, code, generated_macro_prefix="_")
        self.assertIn("[MACRO ab", compressed)
        self.assertIn("[ARRAY a b]", compressed)
        self.assertIn("[PARAM a]", compressed)
        self.assertIn("[PARAM b]", compressed)

    def test_generated_macro_cleanup_removes_unreachable_and_renames(self) -> None:
        # m99 is used, m1 is not; cleanup should drop unreachable generated
        # macros. Remaining generated macro name may be reassigned.
        code = '[MACRO m99 [ARRAY] dead][MACRO m1 [ARRAY] live][@m1]'
        compressed = optimize_generated_macros(code, "m")
        self.assertEqual(_evaluate(code), _evaluate(compressed))
        self.assertNotIn("m99", compressed)
        self.assertIn("[MACRO m1", compressed)
        self.assertIn("[@m1]", compressed)

    def test_generated_macro_usage_weighted_renaming(self) -> None:
        code = (
            '[MACRO m1 [ARRAY] X][MACRO m99 [ARRAY] Y]'
            '[@m99][@m99][@m99][@m1]'
        )
        compressed = optimize_generated_macros(code, "m")
        self.assertEqual(_evaluate(code), _evaluate(compressed))
        self.assertGreaterEqual(compressed.count("[@m1]"), 3)

    def test_generated_define_wrapper_reused_outside_macro_bodies(self) -> None:
        code = (
            "[MACRO m9 [ARRAY a b] [DEFINE [PARAM a] [PARAM b]]]"
            "[@m9 seed 0]"
            "[DEFINE alpha 1]"
            "[DEFINE beta [MATH 2 + 3]]"
        )
        compressed = optimize_generated_macros(code, "m")
        self.assertEqual(_evaluate(code), _evaluate(compressed))
        self.assertIn("[@m9 seed 0]", compressed)
        self.assertIn("[@m9 alpha 1]", compressed)
        self.assertIn("[@m9 beta [MATH 2 + 3]]", compressed)
        self.assertNotIn("[DEFINE alpha 1]", compressed)
        self.assertNotIn("[DEFINE beta [MATH 2 + 3]]", compressed)

    def test_generated_define_wrapper_not_applied_inside_macro_body(self) -> None:
        code = (
            "[MACRO m9 [ARRAY a b] [DEFINE [PARAM a] [PARAM b]]]"
            "[MACRO keep [ARRAY p] [DEFINE x [PARAM p]]]"
            "[@keep 3]"
        )
        compressed = optimize_generated_macros(code, "m")
        self.assertEqual(_evaluate(code), _evaluate(compressed))
        self.assertIn("[MACRO keep [ARRAY p] [DEFINE x [PARAM p]]]", compressed)
        self.assertNotIn("[@m9 x [PARAM p]]", compressed)

    def test_no_numeric_fold_type_regression(self) -> None:
        # [COMPARE ...] produces a runtime numeric value; replacing it with a
        # numeric literal can change behavior in INDEXOF due to strict typing.
        code = '[INDEXOF [COMPARE 3 > 2] -49]'
        compressed = _assert_runtime_equivalent(self, code)
        self.assertEqual(_evaluate(code), ("runtime_error", "TypeError"))
        self.assertEqual(_evaluate(compressed), ("runtime_error", "TypeError"))

    def test_peephole_index_array_single_element(self) -> None:
        code = '[INDEX [ARRAY [CONCAT a b]] 0]'
        compressed = _assert_runtime_equivalent(self, code)
        self.assertNotIn("[INDEX [ARRAY", compressed)

    def test_peephole_index_array_single_element_preserves_side_effect(self) -> None:
        code = '[INDEX [ARRAY [DEFINE x 1]] 0][VAR x]'
        _assert_runtime_equivalent(self, code)

    def test_peephole_index_array_literal_multi(self) -> None:
        code = '[INDEX [ARRAY 10 20 30] 1]'
        compressed = _assert_runtime_equivalent(self, code)
        self.assertNotIn("[INDEX [ARRAY", compressed)

    def test_peephole_index_string_literal(self) -> None:
        code = '[INDEX "hello" 1]'
        compressed = _assert_runtime_equivalent(self, code)
        self.assertNotIn("[INDEX", compressed)

    def test_peephole_slice_array_literal(self) -> None:
        code = '[SLICE [ARRAY 1 2 3 4] 1 3]'
        compressed = _assert_runtime_equivalent(self, code)
        self.assertNotIn("[SLICE", compressed)

    def test_peephole_slice_string_literal(self) -> None:
        code = '[SLICE "abcdef" 1 4]'
        compressed = _assert_runtime_equivalent(self, code)
        self.assertNotIn("[SLICE", compressed)

    def test_peephole_slice_does_not_rewrite_invalid_step(self) -> None:
        code = '[SLICE "abc" 0 2 0]'
        _assert_runtime_equivalent(self, code)

    def test_large_integer_literal_preserved_in_stringy_math_pattern(self) -> None:
        code = (
            '[MATH 1+[CONCAT [MATH 111111111111-100^[RANDINT 0 0]]'
            '[SLICE [REPEAT 51000000000005101010101010 2]0 48]]]'
        )
        _assert_runtime_equivalent(self, code, generated_macro_prefix="m")

    def test_string_literals_00_01_can_render_unquoted(self) -> None:
        code = '[CONCAT "00" "01"]'
        compressed = _assert_runtime_equivalent(self, code)
        self.assertIn("00", compressed)
        self.assertIn("01", compressed)
        self.assertNotIn('"00"', compressed)
        self.assertNotIn('"01"', compressed)

    def test_scientific_notation_string_can_render_unquoted(self) -> None:
        code = '[CONCAT "1e70" "1e71"]'
        compressed = _assert_runtime_equivalent(self, code)
        self.assertIn("1e70", compressed)
        self.assertIn("1e71", compressed)
        self.assertNotIn('"1e70"', compressed)
        self.assertNotIn('"1e71"', compressed)


if __name__ == "__main__":
    unittest.main()
