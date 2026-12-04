"""Los decoradores (@nombre)."""

from __future__ import annotations

from suriax_errors import lex_error
from suriax_ast.t_types import Token, TokenType
from ..ident import is_ident_continue, is_ident_start


def scan_decorator(lx) -> Token:
    """Reconoce ``@nombre`` y emite un token DECORATOR.

    A diferencia de OWNER/ADDRESS, el decorador exige un identificador valido
    justo despues del ``@``. Si falta, produce
    :class:`InvalidDecoratorError` (LEX013).
    """
    src = lx.source
    n = lx.length
    start = lx.pos
    start_col = lx.col

    pos = start + 1  # saltar '@'
    name_start = pos
    if pos < n and is_ident_start(src[pos]):
        pos += 1
        while pos < n and is_ident_continue(src[pos]):
            pos += 1
    else:
        lx.jump_to(pos)
        raise lex_error.InvalidDecoratorError(
            "se esperaba un identificador despues de '@'",
            line=lx.ln,
            column=start_col,
            file=lx.file,
        )

    name = src[name_start:pos]
    lexeme = src[start:pos]
    lx.jump_to(pos)
    return Token(TokenType.DECORATOR, lexeme, name, lx.ln, start_col)
