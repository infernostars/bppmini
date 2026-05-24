from __future__ import annotations

from bxengine.tokenizer.tokenize import TokenizationResult, Tokenizer
from bxengine.tokenizer.tokens import Tokens

from .parse import token_source_slice
from .text import escape_outer_text


def compress_token_spacing(
    code: str,
    *,
    strip_whitespace_only_outer: bool,
    variable_replacements: dict[tuple[int, int], str] | None = None,
) -> str:
    tokenization = Tokenizer.tokenize(code)
    if isinstance(tokenization, TokenizationResult.Error):
        raise ValueError(f"{tokenization.message}\n\n{tokenization.range.debug_info()}")
    tokens = tokenization.tokens
    replacements = variable_replacements or {}

    output: list[str] = []
    previous_was_atom = False

    for token in tokens:
        if isinstance(token, Tokens.EndOfFile):
            break

        if isinstance(token, Tokens.OuterString):
            if strip_whitespace_only_outer and token.value.strip() == "":
                previous_was_atom = False
                continue
            output.append(escape_outer_text(token.value))
            previous_was_atom = False
            continue

        if isinstance(token, Tokens.OpenBracket):
            output.append("[")
            previous_was_atom = False
            continue

        if isinstance(token, Tokens.CloseBracket):
            output.append("]")
            previous_was_atom = False
            continue

        if isinstance(token, (Tokens.QuotedString, Tokens.UnquotedString, Tokens.Number)):
            if previous_was_atom:
                output.append(" ")
            replacement = replacements.get((token.range.cursor_start, token.range.cursor_end))
            output.append(replacement if replacement is not None else token_source_slice(code, token))
            previous_was_atom = True
            continue

        raise TypeError(f"Unsupported token type in compressor: {type(token).__name__}")

    return "".join(output)
