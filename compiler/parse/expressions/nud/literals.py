"""Literales: enteros, flotantes, caracteres, booleanos, null y cadenas."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from compiler.syntax.t_types import StringValue
from typing import List, Union
from ...context import ParserContext
from ...cursor import Cursor


def _lit_int(cursor: Cursor, ctx: ParserContext) -> ast.Expression:
    tok = cursor.advance()
    return ast.Literal(ln=tok.ln, col=tok.col, value=tok.value, literal_kind="int")


def _lit_float(cursor: Cursor, ctx: ParserContext) -> ast.Expression:
    tok = cursor.advance()
    return ast.Literal(ln=tok.ln, col=tok.col, value=tok.value, literal_kind="float")


def _lit_char(cursor: Cursor, ctx: ParserContext) -> ast.Expression:
    tok = cursor.advance()
    return ast.Literal(ln=tok.ln, col=tok.col, value=tok.value, literal_kind="char")


def _lit_true(cursor: Cursor, ctx: ParserContext) -> ast.Expression:
    tok = cursor.advance()
    return ast.Literal(ln=tok.ln, col=tok.col, value=True, literal_kind="bool")


def _lit_false(cursor: Cursor, ctx: ParserContext) -> ast.Expression:
    tok = cursor.advance()
    return ast.Literal(ln=tok.ln, col=tok.col, value=False, literal_kind="bool")


def _lit_null(cursor: Cursor, ctx: ParserContext) -> ast.Expression:
    tok = cursor.advance()
    return ast.Literal(ln=tok.ln, col=tok.col, value=None, literal_kind="null")


def _lit_string(cursor: Cursor, ctx: ParserContext) -> ast.Expression:
    """Sin interpolación da un ``Literal``; con ella, un ``InterpolatedString`` con cada ``{expr}`` analizado."""
    tok = cursor.advance()
    sv: StringValue = tok.value
    if not sv.is_interpolated:
        return ast.Literal(ln=tok.ln, col=tok.col, value=sv.flat(), literal_kind="str")

    parts: List[Union[str, ast.Expression]] = []
    for part in sv.parts:
        parts.append(part if isinstance(part, str) else _fstrings._parse_interp(part, tok, ctx))
    return ast.InterpolatedString(ln=tok.ln, col=tok.col, parts=parts)


from . import fstrings as _fstrings  # noqa: E402  (al final: el ciclo se cierra con el módulo ya completo)
