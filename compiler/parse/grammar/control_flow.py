"""Control de flujo: ``if``/``else``, ``while``, ``match``/``case``, ``return``, ``break``, ``continue``.

::
    if_stmt    = "if" "(" expression ")" block [ "else" ( block | if_stmt ) ]
    while_stmt = "while" "(" expression ")" block
    match_stmt = "match" "(" expression ")" "{" { case_arm } "}"
    case_arm   = "case" expression ":" ( statement | block )
    return_stmt   = "return" [ expression ] ";"
    break_stmt    = "break" ";"
    continue_stmt = "continue" ";"

En ``case_arm`` el ``:`` es obligatorio solo si no sigue un ``{``.
"""

from __future__ import annotations

try:
    from compiler.syntax import ast_nodes as ast
    from compiler.syntax.t_types import TokenType
    from compiler.errors import ParseError
except ImportError:  # pragma: no cover - ejecucion directa
    from compiler.syntax import ast_nodes as ast  # type: ignore
    from t_types import TokenType  # type: ignore
    import ParseError  # type: ignore

from .. import pratt
from ..context import ParserContext
from ..cursor import Cursor
from .block import parse_block


def parse_if_stmt(cursor: Cursor, ctx: ParserContext) -> ast.IfStmt:
    tok = cursor.expect(TokenType.IF)
    cursor.expect(TokenType.L_PAREN)
    condition = pratt.parse_expression(cursor, ctx)
    cursor.expect(TokenType.R_PAREN)
    then_block = parse_block(cursor, ctx)

    else_branch = None
    if cursor.match(TokenType.ELSE):
        if cursor.check(TokenType.IF):
            else_branch = parse_if_stmt(cursor, ctx)
        else:
            else_branch = parse_block(cursor, ctx)

    return ast.IfStmt(ln=tok.ln, col=tok.col, condition=condition,
                       then_block=then_block, else_branch=else_branch)


def parse_while_stmt(cursor: Cursor, ctx: ParserContext) -> ast.WhileStmt:
    tok = cursor.expect(TokenType.WHILE)
    cursor.expect(TokenType.L_PAREN)
    condition = pratt.parse_expression(cursor, ctx)
    cursor.expect(TokenType.R_PAREN)
    ctx.enter_loop()
    try:
        body = parse_block(cursor, ctx)
    finally:
        ctx.exit_loop()
    return ast.WhileStmt(ln=tok.ln, col=tok.col, condition=condition, body=body)


def parse_match_stmt(cursor: Cursor, ctx: ParserContext) -> ast.MatchStmt:
    tok = cursor.expect(TokenType.MATCH)
    cursor.expect(TokenType.L_PAREN)
    subject = pratt.parse_expression(cursor, ctx)
    cursor.expect(TokenType.R_PAREN)
    cursor.expect(TokenType.L_BRACE)

    cases = []
    while cursor.check(TokenType.CASE):
        cases.append(_parse_case_arm(cursor, ctx))

    cursor.expect(TokenType.R_BRACE)
    cursor.match(TokenType.SEMICOLON)  # ';' opcional tras el 'match' completo
    return ast.MatchStmt(ln=tok.ln, col=tok.col, subject=subject, cases=cases)


def _parse_case_arm(cursor: Cursor, ctx: ParserContext) -> ast.CaseArm:
    tok = cursor.expect(TokenType.CASE)
    # el '{' tras el patrón abre el cuerpo de la rama, no un literal de struct
    previous = ctx.no_struct_literal
    ctx.no_struct_literal = True
    try:
        pattern = pratt.parse_expression(cursor, ctx)
    finally:
        ctx.no_struct_literal = previous

    # con un bloque valen 'case X { }' y 'case X: { }'; un bloque no es un
    # 'statement', así que ':{' se atiende aquí
    if cursor.check(TokenType.COLON) \
            and cursor.peek(1).type is TokenType.L_BRACE:
        cursor.advance()
    if cursor.check(TokenType.L_BRACE):
        body: ast.Statement = parse_block(cursor, ctx)
    else:
        cursor.expect(TokenType.COLON)
        from .statements import parse_statement  # import diferido: rompe el ciclo con statements
        body = parse_statement(cursor, ctx)

    return ast.CaseArm(ln=tok.ln, col=tok.col, pattern=pattern, body=body)


def parse_return_stmt(cursor: Cursor, ctx: ParserContext) -> ast.ReturnStmt:
    tok = cursor.expect(TokenType.RETURN)
    if ctx.in_finally():
        raise ParseError.ExitFromFinallyError(
            "'return' dentro de un 'finally': reemplazaria la salida que ya "
            "estaba en curso (y se tragaria una excepcion en vuelo). Devuelve "
            "el valor desde el 'try' o desde el 'catch'",
            line=tok.ln, column=tok.col,
        )
    value = None
    if not cursor.check(TokenType.SEMICOLON):
        value = pratt.parse_expression(cursor, ctx)
    cursor.expect(TokenType.SEMICOLON)
    return ast.ReturnStmt(ln=tok.ln, col=tok.col, value=value)


def _jump_out_of_loop(word: str, ctx: ParserContext) -> str:
    """El texto del ``PAR013`` de un ``break``/``continue`` sin bucle; si lo corta una lambda, lo dice."""
    if ctx.lambda_hides_loop:
        return (f"'{word}' dentro de una lambda no llega al bucle de fuera: "
                "la lambda es una funcion aparte y corta el bucle ('break' y "
                "'continue' solo valen en un bucle de su propio cuerpo). Para "
                "parar desde ella, devuelve un valor y decide fuera")
    return f"'{word}' fuera de un bucle"


def parse_break_stmt(cursor: Cursor, ctx: ParserContext) -> ast.BreakStmt:
    tok = cursor.expect(TokenType.BREAK)
    if not ctx.in_loop():
        raise ParseError.InvalidStatementError(
            _jump_out_of_loop("break", ctx), line=tok.ln, column=tok.col,
        )
    if ctx.jump_leaves_finally():
        raise ParseError.ExitFromFinallyError(
            "'break' que sale de un 'finally': un 'finally' termina siempre por "
            "su final", line=tok.ln, column=tok.col,
        )
    cursor.expect(TokenType.SEMICOLON)
    return ast.BreakStmt(ln=tok.ln, col=tok.col)


def parse_continue_stmt(cursor: Cursor, ctx: ParserContext) -> ast.ContinueStmt:
    tok = cursor.expect(TokenType.CONTINUE)
    if not ctx.in_loop():
        raise ParseError.InvalidStatementError(
            _jump_out_of_loop("continue", ctx), line=tok.ln, column=tok.col,
        )
    if ctx.jump_leaves_finally():
        raise ParseError.ExitFromFinallyError(
            "'continue' que sale de un 'finally': un 'finally' termina siempre "
            "por su final", line=tok.ln, column=tok.col,
        )
    cursor.expect(TokenType.SEMICOLON)
    return ast.ContinueStmt(ln=tok.ln, col=tok.col)


__all__ = [
    "parse_if_stmt", "parse_while_stmt", "parse_match_stmt",
    "parse_return_stmt", "parse_break_stmt", "parse_continue_stmt",
]
