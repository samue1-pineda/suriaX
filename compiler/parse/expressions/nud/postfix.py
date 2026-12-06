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
        # una lambda no lleva sufijos: solo vale como argumento, y en la forma
        # corta el sufijo ya lo consumió su cuerpo
        return expr
    # 'dotted' acumula el nombre mientras la expresión sea un nombre puro
    # ('Nodo', 'point.Point'); pasa a None tras una llamada o un índice
    dotted = expr.name if expr.__class__ is ast.Identifier else None
    while True:
        tok = cursor.peek()
        # struct_literal: solo tras un nombre, desnudo ('Nodo{ v: 1 }') o
        # cualificado ('point.Point{ x: 1 }'); las condiciones van entre
        # paréntesis, así que un bloque nunca sigue a un nombre aquí
        if tok.type is TokenType.L_BRACE and dotted is not None \
                and not ctx.no_struct_literal:
            expr = _struct_literal(cursor, ctx, expr, dotted)
            dotted = None
        elif tok.type is TokenType.LESS and dotted is not None:
            # posible genérico: el único '<' ambiguo del lenguaje. Lo decide lo
            # que sigue al '>': '{' literal, '(' llamada, '.' variante de enum;
            # si no, se retrocede y '<' es una comparación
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


# nombres que otros archivos del paquete usan al ejecutar y no pueden importar
# al cargar sin formar un ciclo
from . import unary as _unary_module  # noqa: E402
_unary_module.parse_postfix = parse_postfix
