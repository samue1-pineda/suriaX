"""``with``: un recurso, un guardián o un receptor con ámbito, desazucarado a un ``Block``.

    with_stmt = "with" "(" with_item { "," with_item } ")" block
              | "with" name { "." name } "(" ("var" | "const") type NAME
                    { "," expression } ")" block
    with_item = ("var" | "const") type NAME "=" expression
              | expression

``.campo`` exige un ``with`` de un solo valor alrededor (``PAR028``).
"""

from __future__ import annotations

from typing import List, Optional, Tuple

try:
    from compiler.syntax import ast_nodes as ast
    from compiler.syntax.t_types import TokenType
    from compiler.errors import ParseError
except ImportError:  # pragma: no cover - ejecucion directa
    from compiler.syntax import ast_nodes as ast  # type: ignore
    from t_types import TokenType  # type: ignore
    import ParseError  # type: ignore

from ..context import ParserContext
from ..cursor import Cursor
from .. import pratt
from ..expressions.led import _copiar, _repetible
from .block import parse_block
from .types import parse_type

# (la declaracion que el 'with' agrega, o None; el receptor de '.campo')
_Item = Tuple[Optional[ast.VarDecl], ast.Expression]


def parse_with_stmt(cursor: Cursor, ctx: ParserContext) -> ast.Block:
    tok = cursor.expect(TokenType.WITH)
    items: List[_Item] = []
    if cursor.check(TokenType.L_PAREN):
        cursor.advance()
        items.append(_item(cursor, ctx))
        while cursor.match(TokenType.COMMA):
            items.append(_item(cursor, ctx))
        cursor.expect(TokenType.R_PAREN)
    else:
        items.append(_forma_de_llamada(cursor, ctx))
    ctx.with_receivers.append(items[0][1] if len(items) == 1 else None)
    try:
        body = parse_block(cursor, ctx)
    finally:
        ctx.with_receivers.pop()
    decls = [decl for decl, _ in items if decl is not None]
    return ast.Block(ln=tok.ln, col=tok.col, statements=[*decls, body],
                     azucar="with: un bloque con sus declaraciones; lo que "
                            "declara muere al cerrarlo")


def _item(cursor: Cursor, ctx: ParserContext) -> _Item:
    start = cursor.peek()
    if cursor.check(TokenType.VAR) or cursor.check(TokenType.CONST):
        qualifier = cursor.advance().lexeme
        type_expr = parse_type(cursor, ctx)
        name = cursor.expect_name()
        cursor.expect(TokenType.ASSIGN)
        value = pratt.parse_expression(cursor, ctx)
        decl = ast.VarDecl(ln=start.ln, col=start.col, qualifier=qualifier,
                           type=type_expr, name=name.lexeme, value=value)
        return decl, ast.Identifier(ln=name.ln, col=name.col, name=name.lexeme)
    value = pratt.parse_expression(cursor, ctx)
    if _repetible(value):
        # un lugar: el receptor es el lugar mismo, sin copia ni dueño nuevo
        return None, value
    # un temporal (guardián): vive hasta el final del bloque con un nombre que
    # nadie puede escribir ('#' no forma parte de un nombre)
    ctx.with_count += 1
    nombre = f"with#{ctx.with_count}"
    decl = ast.VarDecl(ln=start.ln, col=start.col, qualifier="var", type=None,
                       name=nombre, value=value, inferido=True)
    return decl, ast.Identifier(ln=start.ln, col=start.col, name=nombre)


def _forma_de_llamada(cursor: Cursor, ctx: ParserContext) -> _Item:
    """``open(var File f, "x.txt", "w")`` -> ``var File f = open("x.txt", "w")``."""
    start = cursor.peek()
    first = cursor.expect_name()
    callee: ast.Expression = ast.Identifier(ln=first.ln, col=first.col, name=first.lexeme)
    while cursor.match(TokenType.DOT):
        part = cursor.expect_name()
        callee = ast.MemberAccess(ln=first.ln, col=first.col, obj=callee,
                                  member=part.lexeme)
    cursor.expect(TokenType.L_PAREN)
    if not (cursor.check(TokenType.VAR) or cursor.check(TokenType.CONST)):
        raise ParseError.ExpectedTokenError(
            "'with nombre(...)' declara su resultado en el primer argumento "
            "('with open(var File f, \"x.txt\", \"r\") { }'); sin declaracion, "
            "escribe 'with (expresion) { }'",
            line=cursor.peek().ln, column=cursor.peek().col,
        )
    qualifier = cursor.advance().lexeme
    type_expr = parse_type(cursor, ctx)
    name = cursor.expect_name()
    args: List[ast.Expression] = []
    while cursor.match(TokenType.COMMA):
        args.append(pratt.parse_expression(cursor, ctx))
    cursor.expect(TokenType.R_PAREN)
    call = ast.Call(ln=first.ln, col=first.col, callee=callee, args=args)
    decl = ast.VarDecl(ln=start.ln, col=start.col, qualifier=qualifier,
                       type=type_expr, name=name.lexeme, value=call)
    return decl, ast.Identifier(ln=name.ln, col=name.col, name=name.lexeme)


def parse_receiver_member(cursor: Cursor, ctx: ParserContext) -> ast.Expression:
    """``.campo`` dentro de un ``with``: el campo del receptor."""
    dot = cursor.expect(TokenType.DOT)
    name = cursor.expect_name()
    receptor = ctx.with_receivers[-1] if ctx.with_receivers else None
    if receptor is None:
        raise ParseError.WithReceiverError(
            f"'.{name.lexeme}' necesita un 'with' de UN valor alrededor: "
            + ("este 'with' tiene varios y no dice de cual es"
               if ctx.with_receivers else "aqui no hay ninguno"),
            line=dot.ln, column=dot.col,
        )
    return ast.MemberAccess(ln=dot.ln, col=dot.col, obj=_copiar(receptor),
                            member=name.lexeme,
                            azucar=f"'.{name.lexeme}': el campo del receptor del with")


__all__ = ["parse_with_stmt", "parse_receiver_member"]
