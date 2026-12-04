"""Scanner de identificadores, palabras reservadas y nombres ``__x__`` (``DUNDER``).

Un ``DUNDER`` se reconoce por la forma, para cualquier nombre; su
``Token.value`` es el nombre sin los guiones (``"free"`` para ``__free__``).
"""

from __future__ import annotations

try:
    from compiler.syntax.t_types import KEYWORDS, Token, TokenType
except ImportError:  # pragma: no cover
    from t_types import KEYWORDS, Token, TokenType  # type: ignore


def is_ident_start(ch: str) -> bool:
    """Caracter valido para INICIAR un identificador (XID_Start o '_')."""
    return ch == "_" or ch.isidentifier()


def is_ident_continue(ch: str) -> bool:
    """Caracter valido para CONTINUAR un identificador (XID_Continue)."""
    # ('a' + ch).isidentifier() captura XID_Continue sin tablas propias.
    return ch == "_" or ch.isalnum() or ("a" + ch).isidentifier()


def scan(lx) -> Token:
    """Lee un identificador y lo clasifica: ``DUNDER``, palabra reservada o ``IDENTIFIER``."""
    src = lx.source
    n = lx.length
    start = lx.pos
    start_col = lx.col

    pos = start + 1  # el primer caracter ya fue validado por el dispatcher
    while pos < n:
        ch = src[pos]
        if ch == "_" or ch.isalnum() or ("a" + ch).isidentifier():
            pos += 1
        else:
            break

    lexeme = src[start:pos]
    lx.jump_to(pos)

    if len(lexeme) > 4 and lexeme.startswith("__") and lexeme.endswith("__"):
        return Token(TokenType.DUNDER, lexeme, lexeme[2:-2], lx.ln, start_col)

    ttype = KEYWORDS.get(lexeme, TokenType.IDENTIFIER)
    return Token(ttype, lexeme, lexeme, lx.ln, start_col)
