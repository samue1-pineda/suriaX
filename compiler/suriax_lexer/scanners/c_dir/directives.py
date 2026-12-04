"""Las directivas (#import, #export, #from, #extern, #test)."""

from __future__ import annotations

from suriax_errors import lex_error
from suriax_ast.t_types import DIRECTIVES, Token, TokenType
from ..ident import is_ident_continue, is_ident_start
from .extern_block import _peek_extern_cpp, _scan_extern_block


def scan_directive(lx):
    """Reconoce ``#nombre`` y emite un token DIRECTIVE.

    Caso especial: ``#extern cpp{ ... }`` captura el cuerpo como ``RAW_BLOCK``
    (ver :func:`_scan_extern_block`). En ese caso, este scanner agrega los tres
    tokens en orden (``DIRECTIVE('extern')``, ``IDENTIFIER('cpp')``,
    ``RAW_BLOCK``) directamente a ``lx.tokens`` y devuelve ``None``.
    """
    src = lx.source
    n = lx.length
    start = lx.pos
    start_col = lx.col

    pos = start + 1  # saltar '#'
    name_start = pos
    if pos < n and is_ident_start(src[pos]):
        pos += 1
        while pos < n and is_ident_continue(src[pos]):
            pos += 1

    name = src[name_start:pos]
    lexeme = src[start:pos]

    if name not in DIRECTIVES:
        lx.jump_to(pos)
        raise lex_error.InvalidDirectiveError(
            f"directiva no reconocida: '#{name}'",
            line=lx.ln,
            column=start_col,
            file=lx.file,
        )

    directive_tok = Token(TokenType.DIRECTIVE, lexeme, name, lx.ln, start_col)

    # '#extern cpp{ ... }': bloque crudo de interoperabilidad C++.
    if name == "extern" and _peek_extern_cpp(src, n, pos):
        lx.jump_to(pos)
        lx.tokens.append(directive_tok)   # DIRECTIVE('extern') va primero
        _scan_extern_block(lx)            # luego IDENTIFIER('cpp') + RAW_BLOCK
        return None

    lx.jump_to(pos)
    return directive_tok
