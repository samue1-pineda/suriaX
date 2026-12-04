"""Nombres cualificados (a.b.C)."""

from __future__ import annotations

from compiler.syntax.t_types import TokenType
from ...cursor import Cursor


def _qualified_name(cursor: Cursor, head: str) -> str:
    """``head { "." NAME }`` -> ``"dt"`` / ``"dt.int8"`` / ``"d_types.dt.int8"``.

    El primer nombre ya viene consumido. Sin puntos (el caso comun) no se
    construye ninguna lista: se devuelve ``head`` tal cual.
    """
    if not cursor.check(TokenType.DOT):
        return head
    parts = [head]
    while cursor.match(TokenType.DOT):
        parts.append(cursor.expect_name().lexeme)
    return ".".join(parts)
