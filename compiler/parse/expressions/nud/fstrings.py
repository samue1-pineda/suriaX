"""El interior de una f-string: expresiones interpoladas y su formato."""

from __future__ import annotations

from compiler.errors import ParseError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.t_types import Interp, StringValue, Token, TokenType
from typing import List
from ...context import ParserContext
from ...cursor import Cursor


def _parse_interp(interp: Interp, string_tok: Token,
                  ctx: ParserContext) -> ast.Expression:
    """Analiza el texto crudo de un ``{expr}``: lo re-tokeniza aislado, con los tokens ya en su posición real."""
    from compiler.lexer.lexer import Lexer as _Lexer

    # la línea de esta interpolación: dos literales adyacentes en líneas
    # distintas son un solo token, con la línea del primero
    ln = interp.ln or string_tok.ln
    col = interp.col

    texto, conversion, formato = split_format_spec(interp.expr)
    if formato is not None and not formato_valido(formato):
        raise ParseError.InvalidExpressionError(
            f"interpolacion invalida: el formato ':{formato}' no se entiende; "
            "es [0][ancho][.precision][tipo], con tipo d, x, X, b, o o f",
            line=ln, column=col,
        )
    sub_lexer = _Lexer(texto)
    sub_tokens = sub_lexer.tokenize()
    if sub_lexer.errors:
        # el error léxico se reporta tal cual, no como un token ERROR inesperado
        first = sub_lexer.errors[0]
        raise ParseError.InvalidExpressionError(
            f"interpolacion invalida: {first.message}",
            line=ln, column=col + (first.column or 1) - 1,
        )
    _shift_tokens(sub_tokens, ln, col)
    sub_cursor = Cursor(sub_tokens)
    sub_ctx = ParserContext()
    # '{.campo}' dentro de un 'with' se refiere a su receptor
    sub_ctx.with_receivers = list(ctx.with_receivers)

    from ... import pratt
    try:
        expr = pratt.parse_expression(sub_cursor, sub_ctx)
    except ParseError.ParseError as exc:
        raise ParseError.InvalidExpressionError(
            f"interpolacion invalida: {exc.message}",
            line=exc.line, column=exc.column,
        ) from exc
    if not sub_cursor.at_end():
        extra = sub_cursor.peek()
        raise ParseError.InvalidExpressionError(
            "la interpolacion contiene mas de una expresion",
            line=extra.ln, column=extra.col,
        )

    if conversion or formato:
        return ast.FormattedValue(ln=ln, col=col, value=expr,
                                  conversion=conversion, format_spec=formato or "")
    return expr


def _shift_tokens(tokens: List[Token], ln: int, col: int) -> None:
    """Lleva los tokens de un fragmento a su posición en el archivo (columna ``c`` -> ``col + c - 1``, línea ``ln``)."""
    for tok in tokens:
        tok.ln = ln + tok.ln - 1
        tok.col = col + tok.col - 1
        value = tok.value
        if tok.type is TokenType.STRING_LIT and value.is_interpolated:
            tok.value = StringValue(tuple(
                Interp(p.expr, col + p.col - 1, ln + (p.ln or 1) - 1)
                if isinstance(p, Interp) else p
                for p in value.parts))


def split_format_spec(texto: str):
    """``'x!r:>8'`` -> ``('x', 'r', '>8')``; ``'n:08b'`` -> ``('n', '', '08b')``; formato ``None`` sin ``:``.

    El ``!`` y el ``:`` se buscan fuera de delimitadores y literales
    (``g{k: 1}``, ``a != b``).
    """
    profundidad = 0
    i, n = 0, len(texto)
    while i < n:
        c = texto[i]
        if c in "\"'":
            i += 1
            while i < n and texto[i] != c:
                i += 2 if texto[i] == "\\" else 1
            i += 1
            continue
        if c in "([{":
            profundidad += 1
        elif c in ")]}":
            profundidad -= 1
        elif profundidad == 0 and c == "!" and texto[i + 1:i + 2] == "r" \
                and (i + 2 == n or texto[i + 2] == ":"):
            return texto[:i], "r", (texto[i + 3:] if i + 2 < n else None)
        elif profundidad == 0 and c == ":":
            return texto[:i], "", texto[i + 1:]
        i += 1
    return texto, "", None


#: ``[0][ancho][.precision][tipo]`` de un ``{x:spec}``; también la publica ``--emit-lang-info``.
FORMAT_SPEC = r"0?([1-9][0-9]*)?(\.[0-9]+)?[dxXbof]?"


def formato_valido(formato: str) -> bool:
    """¿``formato`` cumple ``[0][ancho][.precision][tipo]``? Si el tipo del valor lo admite lo decide la semántica."""
    import re
    return re.fullmatch(FORMAT_SPEC, formato) is not None


# nombres que otros archivos del paquete usan al ejecutar y no pueden importar
# al cargar sin formar un ciclo
from . import literals as _literals_module  # noqa: E402
_literals_module._parse_interp = _parse_interp
