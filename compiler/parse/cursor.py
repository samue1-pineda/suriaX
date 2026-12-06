"""Cursor sobre ``list[Token]``: el único punto de acceso a la secuencia de tokens."""

from __future__ import annotations

from typing import Collection, List

try:
    from compiler.syntax.t_types import KEYWORDS, Token, TokenType
    from compiler.errors import ParseError
except ImportError:  # pragma: no cover - ejecucion directa
    from t_types import KEYWORDS, Token, TokenType  # type: ignore
    import ParseError  # type: ignore


class Cursor:
    """Recorrido lineal compartido por la gramática LL(k) y el motor Pratt."""

    __slots__ = ("tokens", "pos", "length")

    def __init__(self, tokens: List[Token]):
        self.tokens = tokens
        self.length = len(tokens)
        self.pos = 0

    def peek(self, offset: int = 0) -> Token:
        """Token en la posicion actual (+offset) sin consumirlo."""
        i = self.pos + offset
        if i < self.length:
            return self.tokens[i]
        return self.tokens[-1]  # siempre es EOF

    def advance(self) -> Token:
        """Devuelve el token actual y avanza el cursor."""
        tok = self.peek()
        if tok.type is not TokenType.EOF:
            self.pos += 1
        return tok

    def check(self, ttype: TokenType) -> bool:
        """¿El token actual es del tipo dado?"""
        return self.peek().type is ttype

    def check_any(self, ttypes: Collection[TokenType]) -> bool:
        """¿El token actual pertenece al conjunto dado?"""
        return self.peek().type in ttypes

    def match(self, ttype: TokenType) -> bool:
        """Consume el token actual si coincide; devuelve si lo hizo."""
        if self.check(ttype):
            self.advance()
            return True
        return False

    def expect(self, ttype: TokenType) -> Token:
        """Consume el token actual exigiendo un tipo; si no, lanza ParseError."""
        tok = self.peek()
        if tok.type is not ttype:
            if ttype is TokenType.IDENTIFIER and is_reserved_word(tok):
                raise reserved_word_error(tok)
            raise ParseError.ExpectedTokenError(
                f"se esperaba {ttype.name}, se encontro {tok.type.name}",
                line=tok.ln,
                column=tok.col,
            )
        return self.advance()

    def expect_name(self) -> Token:
        """Consume un nombre: ``IDENTIFIER`` o ``DUNDER``.

        Toda posición de nombre usa esto y no ``expect(IDENTIFIER)``: un
        ``DUNDER`` es gramaticalmente un identificador.
        """
        tok = self.peek()
        if tok.type is TokenType.IDENTIFIER or tok.type is TokenType.DUNDER:
            return self.advance()
        if is_reserved_word(tok):
            raise reserved_word_error(tok)
        raise ParseError.ExpectedTokenError(
            f"se esperaba un nombre (IDENTIFIER o DUNDER), se encontro {tok.type.name}",
            line=tok.ln,
            column=tok.col,
        )

    def at_end(self) -> bool:
        return self.peek().type is TokenType.EOF


def is_reserved_word(tok: Token) -> bool:
    """¿El token es una palabra reservada (``error``, ``if``, ``type``...)?"""
    return KEYWORDS.get(tok.lexeme) is tok.type


def reserved_word_error(tok: Token) -> ParseError.ParseError:
    """``PAR003`` para una palabra reservada donde va un nombre, dicho con la palabra y no con el nombre del token."""
    return ParseError.ExpectedTokenError(
        f"'{tok.lexeme}' es una palabra reservada del lenguaje y no puede "
        f"usarse como nombre; elige otro (p. ej. '{tok.lexeme}_' o "
        f"'mi_{tok.lexeme}')",
        line=tok.ln,
        column=tok.col,
    )
