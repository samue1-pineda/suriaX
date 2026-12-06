"""``block = "{" { statement } "}"``, con el ``;`` opcional tras la ``}`` consumido aquí, en un solo sitio."""

from __future__ import annotations

try:
    from compiler.syntax import ast_nodes as ast
    from compiler.syntax.t_types import TokenType
except ImportError:  # pragma: no cover - ejecucion directa
    from compiler.syntax import ast_nodes as ast  # type: ignore
    from t_types import TokenType  # type: ignore

from ..context import ParserContext
from ..cursor import Cursor


def parse_block(cursor: Cursor, ctx: ParserContext, *,
                trailing_semicolon: bool = True) -> ast.Block:
    """Analiza un bloque; ``trailing_semicolon=False`` en el cuerpo de una lambda, cuyo ``;`` es de la sentencia."""
    open_tok = cursor.expect(TokenType.L_BRACE)

    from .statements import parse_statement  # import diferido: rompe el ciclo block<->statements
    statements = []
    while not cursor.check(TokenType.R_BRACE) and not cursor.at_end():
        statements.append(parse_statement(cursor, ctx))

    cursor.expect(TokenType.R_BRACE)
    if trailing_semicolon:
        cursor.match(TokenType.SEMICOLON)  # ';' opcional tras '}'
    return ast.Block(ln=open_tok.ln, col=open_tok.col, statements=statements)


__all__ = ["parse_block"]
