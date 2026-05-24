from __future__ import annotations

import os
import random
import string
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BPPMINI_SRC = os.path.join(ROOT, "src")
BXENGINE_SRC = os.path.join(ROOT, "bxengine_src", "src")

for path in (BPPMINI_SRC, BXENGINE_SRC, ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)

from bppmini.compress import compress_code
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


def _rand_word(rng: random.Random) -> str:
    size = rng.randint(1, 6)
    return "".join(rng.choice(string.ascii_lowercase) for _ in range(size))


def _rand_literal(rng: random.Random) -> str:
    if rng.random() < 0.5:
        return str(rng.randint(-50, 50))
    return _rand_word(rng)


def _rand_expr(rng: random.Random, depth: int) -> str:
    if depth <= 0:
        return _rand_literal(rng)

    choice = rng.randint(0, 8)
    if choice == 0:
        return f'[CONCAT {_rand_expr(rng, depth - 1)} {_rand_expr(rng, depth - 1)}]'
    if choice == 1:
        return f'[LENGTH {_rand_expr(rng, depth - 1)}]'
    if choice == 2:
        return f'[REPLACE {_rand_expr(rng, depth - 1)} {_rand_literal(rng)} {_rand_literal(rng)}]'
    if choice == 3:
        return f'[INDEXOF {_rand_expr(rng, depth - 1)} {_rand_literal(rng)}]'
    if choice == 4:
        return f'[IF {rng.randint(0, 1)} {_rand_expr(rng, depth - 1)} {_rand_expr(rng, depth - 1)}]'
    if choice == 5:
        return f'[ARRAY {_rand_literal(rng)} {_rand_literal(rng)} {_rand_literal(rng)}]'
    if choice == 6:
        return f'[INDEX [ARRAY {_rand_literal(rng)} {_rand_literal(rng)} {_rand_literal(rng)}] {rng.randint(0, 2)}]'
    if choice == 7:
        return f'[SLICE {_rand_expr(rng, depth - 1)} 0 {rng.randint(0, 4)}]'
    return f'[COMPARE {rng.randint(0, 5)} {rng.choice(["<", ">", "=", "!="]) } {rng.randint(0, 5)}]'


def _build_program(rng: random.Random) -> str:
    parts: list[str] = []

    # Optional comments of both kinds.
    if rng.random() < 0.4:
        parts.append(f'[# {_rand_word(rng)} {_rand_word(rng)}]')
    if rng.random() < 0.4:
        parts.append(f'[// {_rand_word(rng)} {_rand_word(rng)}]')

    # Add repeated blocks to exercise macro extraction.
    block = f'[CONCAT {_rand_literal(rng)} {_rand_literal(rng)}]'
    repeat = rng.randint(1, 4)
    parts.extend([block] * repeat)

    # Main expression payload.
    for _ in range(rng.randint(2, 5)):
        parts.append(_rand_expr(rng, depth=2))

    # Occasional macro definition/use to exercise macro-sensitive paths.
    if rng.random() < 0.5:
        parts.append('[MACRO fuzz [ARRAY a b] [CONCAT [PARAM a] [PARAM b]]]')
        parts.append(f'[@fuzz {_rand_literal(rng)} {_rand_literal(rng)}]')

    return "".join(parts)


class CompressionFuzzEquivalenceTests(unittest.TestCase):
    def test_seeded_random_programs_equivalent(self) -> None:
        rng = random.Random(1337)
        for i in range(120):
            code = _build_program(rng)
            compressed = compress_code(
                code,
                strip_comments=True,
                strip_whitespace_only_outer=True,
                minify_all_variables=True,
                generated_macro_prefix="m",
            )
            with self.subTest(case=i):
                self.assertEqual(_evaluate(code), _evaluate(compressed))


if __name__ == "__main__":
    unittest.main()
