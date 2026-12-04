"""Los sufijos: '.campo', '(args)', '[i]'."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from compiler.syntax.t_types import TokenType
from ...context import ParserContext
from ...cursor import Cursor
from .calls import _parse_call_args
from .generics import _VALUE_END, _comparison_reading, _generic_type_args, _generic_without_call
from .struct_literal import _struct_literal, _struct_literals_allowed


def parse_postfix(cursor: Cursor, ctx: ParserContext) -> ast.Expression:
    """``postfix = ( primary | struct_literal ) { "." IDENTIFIER | "(" [arg_list] ")" | "[" expression "]" }``."""
    expr = parse_primary(cursor, ctx)
    if expr.__class__ is ast.Lambda:
        # una lambda no lleva sufijos: 'lambda (...) -> int { ... }(3)' no es
        # una llamada a la lambda (solo vale como argumento), y en la forma
        # corta el sufijo ya lo consumio su cuerpo ('x.campo' es de 'x')
        return expr
    # 'dotted' acumula el nombre mientras la expresion siga siendo un NOMBRE
    # puro ('Nodo', 'point.Point'); pasa a None en cuanto aparece una llamada
    # o una indexacion, porque entonces ya no nombra un tipo.
    dotted = expr.name if expr.__class__ is ast.Identifier else None
    while True:
        tok = cursor.peek()
        # struct_literal = IDENTIFIER { "." IDENTIFIER } "{" [ field_init... ] "}"
        # solo tras un nombre NOMINAL, desnudo ('Nodo{ v: 1 }') o cualificado
        # por su modulo ('point.Point{ x: 1 }' — un struct publicado por una
        # libreria se nombra igual en una anotacion que en un literal). No hay
        # ambiguedad con bloques (las condiciones van entre parentesis, un
        # bloque es statement, nunca sigue a un nombre en posicion de expresion).
        if tok.type is TokenType.L_BRACE and dotted is not None \
                and not ctx.no_struct_literal:
            expr = _struct_literal(cursor, ctx, expr, dotted)
            dotted = None
        elif tok.type is TokenType.LESS and dotted is not None:
            # posible GENERICO: un literal ('Caja<int>{ v: 1 }'), una llamada
            # ('make<int>(4)') o la variante de un enum generico
            # ('Res<int, str>.Ok(5)'). Es la unica posicion del lenguaje donde
            # '<' es ambiguo (comparacion vs argumentos de tipo), y se
            # resuelve MIRANDO que hay tras el '>': una llave abre un literal,
            # un parentesis una llamada y un punto la variante. Cualquier otra
            # cosa y se retrocede: el '<' vuelve a ser el operador que siempre
            # fue. (Tras 'a < b >' un '.' solo podria empezar un '.campo' de
            # 'with', y comparar un 'bool' con '>' ya es un error de tipos.)
            permitidos = (TokenType.L_PAREN, TokenType.DOT) \
                if ctx.no_struct_literal \
                else (TokenType.L_BRACE, TokenType.L_PAREN, TokenType.DOT)
            type_args, seguido_de = _generic_type_args(cursor, ctx,
                                                           permitidos)
            if type_args is None:
                if seguido_de in _VALUE_END:
                    _generic_without_call(tok, dotted)
                return expr
            if seguido_de is TokenType.L_BRACE:
                expr = _struct_literal(cursor, ctx, expr, dotted, type_args)
            elif seguido_de is TokenType.DOT:
                # 'Res<int, str>.Ok': los argumentos son del ENUM que nombra
                # 'expr'; el '.' lo consume la vuelta siguiente
                expr.type_args = type_args
            else:
                cursor.advance()          # el '('
                args, inner_hint = _parse_call_args(cursor, ctx)
                cursor.expect(TokenType.R_PAREN)
                expr = ast.Call(ln=expr.ln, col=expr.col, callee=expr,
                                args=args, type_args=type_args)
                hint = _comparison_reading(ctx, dotted, type_args)
                if hint:
                    ctx.args_hint = hint      # tambien para la llamada de fuera
                expr.ambiguity_hint = hint or inner_hint
            dotted = None
        elif tok.type is TokenType.DOT:
            cursor.advance()
            member_tok = cursor.expect_name()
            expr = ast.MemberAccess(ln=expr.ln, col=expr.col, obj=expr, member=member_tok.lexeme)
            if dotted is not None:
                dotted = f"{dotted}.{member_tok.lexeme}"
        elif tok.type is TokenType.L_PAREN:
            cursor.advance()
            args, inner_hint = _parse_call_args(cursor, ctx)
            cursor.expect(TokenType.R_PAREN)
            expr = ast.Call(ln=expr.ln, col=expr.col, callee=expr, args=args,
                            ambiguity_hint=inner_hint)
            dotted = None
        elif tok.type is TokenType.L_BRACKET:
            cursor.advance()
            from ... import pratt  # import diferido: 'pratt' importa este modulo
            with _struct_literals_allowed(ctx):
                index_expr = pratt.parse_expression(cursor, ctx)
            cursor.expect(TokenType.R_BRACKET)
            expr = ast.Index(ln=expr.ln, col=expr.col, obj=expr, index=index_expr)
            dotted = None
        else:
            return expr


# Nombres que archivos anteriores de este paquete usan al ejecutar y que
# no podían importar al cargar sin formar un ciclo: se los da este archivo.
from . import unary as _unary_module  # noqa: E402
_unary_module.parse_postfix = parse_postfix
