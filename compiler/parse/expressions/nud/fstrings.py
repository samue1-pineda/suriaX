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
    """Analiza el texto crudo de un ``{expr}`` como una expresion completa.

    El lexer solo delimita el texto de la interpolacion (ver ``Interp`` en
    ``t_types.py``); su analisis es responsabilidad del parser (EBNF).
    Se re-tokeniza y re-parsea el fragmento de forma aislada (una interpolacion
    nunca cruza saltos de linea, ver ``scanners/strings/``). Los TOKENS del
    fragmento se llevan a su posicion real antes de parsearlos
    (:func:`_shift_tokens`), asi que cada nodo nace en su sitio: en
    ``f"{doble(mas_uno(3))}"`` cada llamada tiene su columna, y un error
    dentro de una interpolacion apunta a donde esta.
    """
    from compiler.lexer.lexer import Lexer as _Lexer

    # la linea de ESTA interpolacion: dos literales adyacentes en lineas
    # distintas son un solo token, con la linea del primero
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
        # sin esto el error lexico se perdia y quedaba un 'token inesperado
        # en expresion: ERROR' que no decia que paso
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
    """Lleva los tokens de un fragmento a su posicion en el archivo.

    El mini-lex de una interpolacion cuenta desde 1:1 y no cruza lineas: un
    token en la columna ``c`` del fragmento esta en la ``col + c - 1`` de la
    linea ``ln``. Se desplazan los TOKENS y no los nodos ya construidos (lo
    que se hacia antes, poniendolos TODOS en la posicion de la
    interpolacion): asi lo que el parser copia de fuera del fragmento —el
    receptor de un ``with`` en ``{.campo}``— conserva su posicion, y una
    f-string anidada recibe tambien la suya en sus interpolaciones."""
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
    """``'x!r:>8'`` -> ``('x', 'r', '>8')``; ``'n:08b'`` -> ``('n', '', '08b')``.

    El ``!`` y el ``:`` se buscan FUERA de parentesis, llaves, corchetes y
    literales: dentro de una interpolacion puede haber un literal de struct
    (``g{k: 1}``), una cadena con dos puntos o un ``!=``. El formato es
    ``None`` si no hay ``:``.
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


#: ``[0][ancho][.precision][tipo]`` de un ``{x:spec}``. Una sola fuente: la
#: usa el parser y la publica ``--emit-lang-info`` (para colorearla).
FORMAT_SPEC = r"0?([1-9][0-9]*)?(\.[0-9]+)?[dxXbof]?"


def formato_valido(formato: str) -> bool:
    """``[0][ancho][.precision][tipo]``: la sintaxis. Que el tipo del valor
    admita ese formato lo decide la Semantica."""
    import re
    return re.fullmatch(FORMAT_SPEC, formato) is not None


# Nombres que archivos anteriores de este paquete usan al ejecutar y que
# no podían importar al cargar sin formar un ciclo: se los da este archivo.
from . import literals as _literals_module  # noqa: E402
_literals_module._parse_interp = _parse_interp
