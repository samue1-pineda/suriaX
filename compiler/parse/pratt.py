"""Motor Pratt: el punto de entrada de toda expresión, un bucle de precedencia binaria."""

from __future__ import annotations

try:
    from compiler.errors import ParseError
except ImportError:  # pragma: no cover - ejecucion directa
    import ParseError  # type: ignore
from .context import ParserContext
from compiler.syntax.t_types import Token, TokenType
from .cursor import Cursor
from .expressions.registry import BINDING_POWER, build_led, next_min_bp, parse_unary

try:
    from compiler.syntax import ast_nodes as ast
except ImportError:  # pragma: no cover - ejecucion directa
    from compiler.syntax import ast_nodes as ast  # type: ignore


def parse_expression(cursor: Cursor, ctx: ParserContext, min_bp: int = 0) -> ast.Expression:
    """Analiza una expresión; ``min_bp`` es el binding power que un infijo debe alcanzar para extenderla."""
    left = parse_unary(cursor, ctx)

    while True:
        op_tok, ocupa = _operador(cursor)
        prec = BINDING_POWER.get(op_tok.type)
        if prec is None:
            return left
        bp, assoc = prec
        if bp < min_bp:
            return left

        for _ in range(ocupa):
            cursor.advance()
        right = parse_expression(cursor, ctx, next_min_bp(bp, assoc))
        left = build_led(op_tok, left, right)


def _operador(cursor: Cursor):
    """El operador infijo en el cursor y cuántos tokens ocupa.

    ``>>``, ``>>=`` y ``??`` se forman aquí con dos tokens pegados (sin
    espacio); un ``?`` suelto termina la expresión.
    """
    tok = cursor.peek()
    if tok.type is TokenType.NULLABLE:
        sig = cursor.peek(1)
        if sig.type is TokenType.NULLABLE and sig.ln == tok.ln \
                and sig.col == tok.col + 1:
            return Token(TokenType.NULL_COALESCE, "??", "??", tok.ln, tok.col), 2
        if _looks_like_ternary(cursor):
            _foreign_operator(tok, "?")
    if tok.type in (TokenType.ADDRESS, TokenType.PIPE):
        sig = cursor.peek(1)
        if sig.type is tok.type and sig.ln == tok.ln \
                and sig.col == tok.col + 1:
            _foreign_operator(tok, tok.lexeme * 2)
    if tok.type is TokenType.GREATER:
        sig = cursor.peek(1)
        if sig.ln == tok.ln and sig.col == tok.col + 1:
            if sig.type is TokenType.GREATER:
                return Token(TokenType.SHIFT_RIGHT, ">>", ">>", tok.ln, tok.col), 2
            if sig.type is TokenType.GREATER_EQUAL:
                return Token(TokenType.SHIFT_RIGHT_ASSIGN, ">>=", ">>=", tok.ln, tok.col), 2
    return tok, 1


#: operadores de otros lenguajes -> lo que se escribe en suriaX
_FOREIGN_OPERATORS = {
    "?": ("el operador ternario 'c ? a : b' no existe en suriaX: usa "
          "'if (c) { ... } else { ... }'"),
    "&&": "'&&' no existe en suriaX: el 'y' logico es 'and' ('a and b')",
    "||": "'||' no existe en suriaX: el 'o' logico es 'or' ('a or b')",
}


#: donde termina, como muy tarde, la expresion que contiene el '?'
_TERNARY_STOPS = frozenset({TokenType.SEMICOLON, TokenType.L_BRACE,
                            TokenType.R_BRACE, TokenType.EOF})


def _looks_like_ternary(cursor: Cursor) -> bool:
    """¿El ``?`` suelto tiene un ``:`` detrás, al mismo nivel y antes del fin de la sentencia? No consume."""
    depth = 0
    offset = 1
    while True:
        kind = cursor.peek(offset).type
        if kind in _TERNARY_STOPS:
            return False
        if kind in (TokenType.L_PAREN, TokenType.L_BRACKET):
            depth += 1
        elif kind in (TokenType.R_PAREN, TokenType.R_BRACKET):
            if depth == 0:
                return False
            depth -= 1
        elif kind is TokenType.COLON and depth == 0:
            return True
        offset += 1


def _foreign_operator(tok: Token, written: str) -> None:
    """``PAR012`` con la forma de suriaX ante el ternario, ``&&`` o ``||`` (dos tokens pegados)."""
    raise ParseError.InvalidExpressionError(
        _FOREIGN_OPERATORS[written], line=tok.ln, column=tok.col)


__all__ = ["parse_expression"]
