from __future__ import annotations

from typing import Iterable

from bxengine.parsing.nodes import Node, Nodes
from bxengine.parsing.parser import Parser, ParsingResult
from bxengine.tokenizer.tokenize import TokenizationResult, Tokenizer
from bxengine.tokenizer.tokens import Token


def token_source_slice(code: str, token: Token) -> str:
    return code[token.range.cursor_start : token.range.cursor_end]


def parse_tokens_or_raise(code: str) -> tuple[Token, ...]:
    tokenization = Tokenizer.tokenize(code)
    if isinstance(tokenization, TokenizationResult.Error):
        raise ValueError(f"{tokenization.message}\n\n{tokenization.range.debug_info()}")
    return tokenization.tokens


def parse_nodes_or_raise(code: str) -> tuple[tuple[Token, ...], list[Node]]:
    tokens = parse_tokens_or_raise(code)
    parse_result = Parser.parse(code, tokens)
    if isinstance(parse_result, ParsingResult.Error):
        raise ValueError(f"{parse_result.message}\n\n{parse_result.range.debug_info()}")
    return tokens, parse_result.nodes


def iter_functions(nodes: Iterable[Node]) -> Iterable[Nodes.Function]:
    for node in nodes:
        if isinstance(node, Nodes.Function):
            yield node
            yield from iter_functions(node.arguments)
