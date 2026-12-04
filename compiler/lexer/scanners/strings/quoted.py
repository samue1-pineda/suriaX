"""Escanear una cadena o una f-string entre comillas."""

from __future__ import annotations

from compiler.errors import lex_error
from compiler.syntax.t_types import Interp, StringValue, Token, TokenType
from .escapes import _ESCAPES, _string_end
from .interpolation import find_interpolation_end


def scan_string(lx) -> Token:
    """Cadena PLANA ``"..."``: sin interpolacion, ``{``/``}`` literales."""
    return _scan_quoted(lx, interpolate=False, prefix_len=0)


def scan_fstring(lx) -> Token:
    """F-string ``f"..."`` (``lx.pos`` en la ``f``): interpolación ``{expr}`` y escapes ``{{`` ``}}``."""
    return _scan_quoted(lx, interpolate=True, prefix_len=1)


def _scan_quoted(lx, *, interpolate: bool, prefix_len: int) -> Token:
    """Núcleo de ``scan_string``/``scan_fstring``; ``prefix_len`` cuenta el prefijo, incluido en el lexema."""
    src = lx.source
    n = lx.length
    start = lx.pos
    start_col = lx.col

    pos = start + prefix_len + 1  # saltar prefijo + comilla de apertura
    parts: list = []          # segmentos finales (str | Interp)
    buf: list[str] = []       # texto literal acumulado

    def flush_literal() -> None:
        if buf:
            parts.append("".join(buf))
            buf.clear()

    while pos < n:
        ch = src[pos]

        if ch == '"':
            pos += 1
            flush_literal()
            lexeme = src[start:pos]
            lx.jump_to(pos)
            return Token(
                TokenType.STRING_LIT, lexeme, StringValue(tuple(parts)),
                lx.ln, start_col,
            )

        if ch == "\n":
            break  # salto de linea sin cerrar -> error abajo

        if ch == "\\":
            pos += 1
            if pos >= n:
                break
            esc = src[pos]
            if esc not in _ESCAPES:
                # se reanuda tras el cierre del literal: en mitad, su comilla de
                # cierre abriría otro literal (un LEX003 en cascada)
                lx.jump_to(_string_end(src, n, pos + 1))
                raise lex_error.InvalidEscapeSequenceError(
                    f"secuencia de escape no reconocida: '\\{esc}'",
                    line=lx.ln,
                    column=start_col,
                    file=lx.file,
                )
            buf.append(_ESCAPES[esc])
            pos += 1
            continue

        if interpolate and ch == "{":
            if pos + 1 < n and src[pos + 1] == "{":
                buf.append("{")
                pos += 2
                continue
            flush_literal()
            expr_start = pos + 1
            j, backslash = find_interpolation_end(src, n, expr_start)
            if backslash >= 0:
                # se reanuda tras la cadena entera: quien escapa las comillas
                # de dentro las escribió como texto, y el recorrido con escapes
                # encuentra su cierre de verdad
                bad_col = backslash - lx._line_start + 1
                lx.jump_to(_string_end(src, n, expr_start))
                raise lex_error.InvalidEscapeSequenceError(
                    "'\\' dentro de una interpolacion: lo que va entre '{' y "
                    "'}' es CODIGO, no texto de la cadena, y sus literales se "
                    "escriben tal cual, sin escapar las comillas: "
                    "f\"{len(\"ab\")}\", no f\"{len(\\\"ab\\\")}\"",
                    line=lx.ln,
                    column=bad_col,
                    file=lx.file,
                )
            if j < 0:
                lx.jump_to(_string_end(src, n, expr_start))
                raise lex_error.InvalidTokenError(
                    "interpolacion sin cerrar: falta '}'",
                    line=lx.ln,
                    column=start_col,
                    file=lx.file,
                )
            raw = src[expr_start:j]
            expr = raw.strip()
            if not expr:
                lx.jump_to(_string_end(src, n, j + 1))
                raise lex_error.InvalidTokenError(
                    "interpolacion vacia: '{}'",
                    line=lx.ln,
                    column=start_col,
                    file=lx.file,
                )
            # la posición es la del primer carácter de la expresión, sin los
            # espacios de delante: el parser cuenta desde ahí las columnas
            first = expr_start + (len(raw) - len(raw.lstrip()))
            parts.append(Interp(expr, first - lx._line_start + 1, lx.ln))
            pos = j + 1
            continue

        if interpolate and ch == "}":
            if pos + 1 < n and src[pos + 1] == "}":
                buf.append("}")
                pos += 2
                continue
            lx.jump_to(_string_end(src, n, pos + 1))
            raise lex_error.InvalidTokenError(
                "'}' suelto en una f-string; usa '}}' para una llave literal",
                line=lx.ln,
                column=start_col,
                file=lx.file,
            )

        buf.append(ch)
        pos += 1

    lx.jump_to(pos)
    raise lex_error.UnterminatedStringError(
        "literal sin delimitador de cierre",
        line=lx.ln,
        column=start_col,
        file=lx.file,
    )
