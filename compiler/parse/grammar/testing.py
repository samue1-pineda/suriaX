"""Las pruebas: ``test`` y ``expect``.

::
    test_decl   = "test" STRING_LIT block
                  [ "errfinally" block ] [ "finally" block ] [ ";" ]
    expect_stmt = "expect" "(" expression ")" ( block | ";" )

Errores: un ``test`` sin ``expect`` es ``PAR029``; un ``expect`` fuera del
cuerpo de un ``test`` (también en sus cláusulas) ``PAR005``; salir de una
cláusula con un salto ``PAR027``.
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


def parse_test_decl(cursor: Cursor, ctx: ParserContext) -> ast.TestDecl:
    tok = cursor.expect(TokenType.TEST)
    name_tok = cursor.expect(TokenType.STRING_LIT)
    name = name_tok.value.flat() if hasattr(name_tok.value, "flat") else str(name_tok.value)

    antes = (ctx.in_test, ctx.expects)
    ctx.in_test, ctx.expects = True, 0
    try:
        body = parse_block(cursor, ctx)
        expects = ctx.expects
    finally:
        ctx.in_test, ctx.expects = antes

    errfinally = _clausula(cursor, ctx, TokenType.ERRFINALLY)
    finally_block = _clausula(cursor, ctx, TokenType.FINALLY)
    if cursor.check(TokenType.ERRFINALLY):
        otra = cursor.peek()
        raise ParseError.InvalidStatementError(
            "'errfinally' va ANTES de 'finally' (y una sola vez): primero lo que "
            "corre solo si la prueba fallo, despues lo que corre siempre",
            line=otra.ln, column=otra.col,
        )
    cursor.match(TokenType.SEMICOLON)  # ';' opcional tras la prueba completa

    if expects == 0:
        # se anota, no se lanza: la prueba está bien formada y se queda en el
        # árbol (descartarla dejaría su ';' suelto)
        ctx.errors.append(ParseError.TestWithoutExpectError(
            f"la prueba \"{name}\" no tiene ningun 'expect': no comprueba nada y "
            "pasaria siempre. Escribe al menos un 'expect (condicion);'",
            line=tok.ln, column=tok.col,
        ))
    return ast.TestDecl(ln=tok.ln, col=tok.col, name=name, body=body,
                        errfinally=errfinally, finally_block=finally_block)


def _clausula(cursor: Cursor, ctx: ParserContext, clase: TokenType):
    """El bloque de ``errfinally``/``finally`` si está, o ``None``; de él no se sale con un salto."""
    if not cursor.match(clase):
        return None
    ctx.finally_loops.append(ctx.loop_depth)
    try:
        return parse_block(cursor, ctx)
    finally:
        ctx.finally_loops.pop()


def parse_expect_stmt(cursor: Cursor, ctx: ParserContext) -> ast.ExpectStmt:
    tok = cursor.expect(TokenType.EXPECT)
    if not ctx.in_test and ctx.lambda_hides_test:
        # el 'expect' está en una lambda, que corta el 'test' de fuera
        raise ParseError.InvalidStatementError(
            "'expect' dentro de una lambda no llega al 'test' de fuera: la "
            "lambda es una funcion aparte y corta el 'test'. Calcula el "
            "resultado con ella y comprueba fuera ('expect (...)' en el cuerpo "
            "del 'test')",
            line=tok.ln, column=tok.col,
        )
    if not ctx.in_test:
        raise ParseError.InvalidStatementError(
            "'expect' fuera de un 'test': es la comprobacion de una prueba y solo "
            "vale dentro de su cuerpo ('test \"nombre\" { expect (condicion); }')",
            line=tok.ln, column=tok.col,
        )
    cursor.expect(TokenType.L_PAREN)
    desde = cursor.pos
    condition = pratt.parse_expression(cursor, ctx)
    text = _texto(cursor.tokens[desde:cursor.pos])
    cursor.expect(TokenType.R_PAREN)
    ctx.expects += 1
    body = None
    if cursor.check(TokenType.L_BRACE):
        body = parse_block(cursor, ctx)
        cursor.match(TokenType.SEMICOLON)  # ';' opcional tras el bloque
    else:
        cursor.expect(TokenType.SEMICOLON)
    return ast.ExpectStmt(ln=tok.ln, col=tok.col, condition=condition,
                          body=body, text=text)


def _texto(tokens) -> str:
    """La condición como se escribió, a partir de sus tokens (los separados quedan con un espacio)."""
    partes = []
    anterior = None
    for t in tokens:
        if anterior is not None and (
                t.ln != anterior.ln or t.col > anterior.col + len(anterior.lexeme)):
            partes.append(" ")
        partes.append(t.lexeme)
        anterior = t
    return "".join(partes)


__all__ = ["parse_test_decl", "parse_expect_stmt"]
