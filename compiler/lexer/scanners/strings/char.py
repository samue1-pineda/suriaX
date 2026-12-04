"""Escanear un literal de carácter."""

from __future__ import annotations

from compiler.errors import lex_error
from compiler.syntax.t_types import Token, TokenType
from .escapes import _ESCAPES, _char_end


def scan_char(lx) -> Token:
    """Reconoce ``'x'``: exactamente un code point Unicode (sin interpolacion)."""
    src = lx.source
    n = lx.length
    start = lx.pos
    start_col = lx.col

    pos = start + 1  # saltar la comilla de apertura
    chars: list[str] = []

    while pos < n:
        ch = src[pos]
        if ch == "'":
            pos += 1
            lexeme = src[start:pos]
            lx.jump_to(pos)
            value = "".join(chars)
            if len(value) != 1:
                raise lex_error.InvalidCharacterLiteralError(
                    "un literal de caracter debe contener exactamente un code point",
                    line=lx.ln,
                    column=start_col,
                    file=lx.file,
                )
            return Token(TokenType.CHAR_LIT, lexeme, value, lx.ln, start_col)

        if ch == "\n":
            break

        if ch == "\\":
            pos += 1
            if pos >= n:
                break
            esc = src[pos]
            if esc not in _ESCAPES:
                lx.jump_to(_char_end(src, n, pos + 1))
                raise lex_error.InvalidEscapeSequenceError(
                    f"secuencia de escape no reconocida: '\\{esc}'",
                    line=lx.ln,
                    column=start_col,
                    file=lx.file,
                )
            chars.append(_ESCAPES[esc])
            pos += 1
            continue

        chars.append(ch)
        pos += 1

    lx.jump_to(pos)
    raise lex_error.UnterminatedStringError(
        "literal sin delimitador de cierre",
        line=lx.ln,
        column=start_col,
        file=lx.file,
    )
