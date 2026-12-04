"""La lambda: firma, forma corta y forma de bloque."""

from __future__ import annotations

from compiler.errors import ParseError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.t_types import TokenType
from ...context import ParserContext
from ...cursor import Cursor
from .struct_literal import _struct_literals_allowed


def _lambda(cursor: Cursor, ctx: ParserContext) -> ast.Expression:
    """``"lambda" "(" [ param_list ] ")" "->" type ( ":" expression | block )``.

    Los tipos se escriben SIEMPRE, el de retorno incluido (``-> void`` si no
    devuelve nada): no hay inferencia, y una lambda no tiene una declaracion
    aparte donde leerlos.

    Que solo valga como ARGUMENTO de una llamada lo decide la Semantica (y
    lo explica): aqui se lee en cualquier posicion de expresion, para que el
    error diga por que no vale ahi y no "token inesperado".

    El cuerpo es una funcion: sus ``break``/``continue`` no salen a un bucle
    de fuera (no lo hay dentro de la lambda), un ``return`` devuelve de la
    lambda (tambien dentro de un ``finally`` de fuera) y ``expect`` no vale
    (es de un ``test``, no de una funcion). Por eso se lee con el contexto de
    bucles, ``finally`` y pruebas a cero, como el de una ``fn``.

    La forma CORTA es azucar: ``: e`` es ``{ return e; }`` (o ``{ e; }`` con
    retorno ``void``). Se marca en ``Lambda.short``."""
    tok = cursor.expect(TokenType.LAMBDA)
    from ...grammar.functions import parse_lambda_signature
    params, return_type = parse_lambda_signature(cursor, ctx, tok)
    saved = (ctx.loop_depth, ctx.finally_loops, ctx.in_test, ctx.expects,
             ctx.lambda_hides_loop, ctx.lambda_hides_test)
    ctx.lambda_hides_loop = ctx.lambda_hides_loop or ctx.loop_depth > 0
    ctx.lambda_hides_test = ctx.lambda_hides_test or ctx.in_test
    ctx.loop_depth, ctx.finally_loops, ctx.in_test = 0, [], False
    try:
        if cursor.match(TokenType.COLON):
            from ... import pratt
            with _struct_literals_allowed(ctx):
                value = pratt.parse_expression(cursor, ctx)
            if isinstance(return_type, ast.PrimitiveTypeExpr) \
                    and return_type.name == "void":
                only: ast.Statement = ast.ExprStmt(ln=value.ln, col=value.col,
                                                   expr=value)
            else:
                only = ast.ReturnStmt(ln=value.ln, col=value.col, value=value)
            body = ast.Block(ln=value.ln, col=value.col, statements=[only],
                             azucar="lambda corta: ': e' es '{ return e; }'")
            short = True
        elif cursor.check(TokenType.L_BRACE):
            from ...grammar.block import parse_block
            # sin el ';' opcional tras la '}': una lambda es una EXPRESION, y
            # el ';' que siga es de la sentencia que la contiene
            body = parse_block(cursor, ctx, trailing_semicolon=False)
            short = False
        else:
            got = cursor.peek()
            raise ParseError.ExpectedTokenError(
                "tras la firma de una lambda va su cuerpo: ': expresion' (la "
                "forma corta) o un bloque '{ ...; return ...; }'; se encontro "
                f"{got.type.name}",
                line=got.ln, column=got.col,
            )
    finally:
        (ctx.loop_depth, ctx.finally_loops, ctx.in_test, ctx.expects,
         ctx.lambda_hides_loop, ctx.lambda_hides_test) = saved
    return ast.Lambda(ln=tok.ln, col=tok.col, params=params,
                      return_type=return_type, body=body, short=short)
