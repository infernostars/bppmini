from __future__ import annotations

import re

_BX_NUMBER_LITERAL_RE = re.compile(r"^[+-]?(?:0|[1-9]\d*)(?:\.\d+)?$")


def escape_outer_text(text: str) -> str:
    escaped_parts: list[str] = []
    for ch in text:
        if ch in "\\[]":
            escaped_parts.append("\\")
        escaped_parts.append(ch)
    return "".join(escaped_parts)


def is_safe_unquoted_string(value: str) -> bool:
    if value == "":
        return False
    if any(ch in value for ch in '[]\\ \n\t\r"“”'):
        return False

    # Keep quotes only for tokens that bxengine actually parses as Number.
    # Examples kept unquoted on purpose: 00, 01, 1e70.
    if _BX_NUMBER_LITERAL_RE.match(value):
        return False
    return True


def render_string_literal(value: str) -> str:
    if is_safe_unquoted_string(value):
        return value
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'
