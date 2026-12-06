"""Leer '<...>' tras un nombre: argumentos de tipo o una comparación."""

from __future__ import annotations

from compiler.errors import ParseError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.t_types import TokenType
from ...context import ParserContext
from ...cursor import Cursor


def _generic_type_args(cursor: Cursor, ctx: ParserContext, permitidos):
    """``"<" type { "," type } ">"`` si y solo si le sigue uno de ``permitidos``.

    Devuelve ``(argumentos, token que sigue)``, o ``(None, X)`` con el cursor
    donde estaba (``X`` es el token tras el ``>`` si los tipos se leyeron).
    Es el único retroceso del parser: nunca cruza el ``>`` y no registra
    errores en ``ctx``.
    """
    inicio = cursor.pos
    from ...grammar.types import parse_type_args
    try:
        args = parse_type_args(cursor, ctx)
    except ParseError.ParseError:
        cursor.pos = inicio
        return None, None
    siguiente = cursor.peek().type
    if siguiente not in permitidos:
        # tras 'nombre<tipos>' un fin de valor ('maximo<int>;') es un genérico
        # sin llamar, no una comparación
        cursor.pos = inicio
        return None, siguiente
    return args, siguiente


#: lo que puede seguir a un valor completo; tras 'nombre<tipos>' ninguna
#: comparación termina así ('a < b >' no tiene operando)
_VALUE_END = (TokenType.SEMICOLON, TokenType.COMMA, TokenType.R_PAREN)


def _generic_without_call(less, name: str) -> None:
    """Rechaza ``maximo<int>`` sin llamarlo: una función genérica no es todavía un valor."""
    raise ParseError.InvalidExpressionError(
        f"'{name}<...>' sin llamar: una funcion GENERICA todavia no se "
        "puede usar como valor. Envuelvela en una funcion con los tipos "
        "escritos (fn maximo_int(int a, int b) -> int { return "
        "maximo<int>(a, b); }) y usa esa",
        line=less.ln, column=less.col,
    )


def _comparison_reading(ctx: ParserContext, name: str, type_args) -> str:
    """La explicación de ``a<b, c>(d)`` cuando también eran dos comparaciones, o ``""``.

    Solo entre argumentos de una llamada y con dos o más nombres a secas. La
    lectura genérica se mantiene; esto se pega al error que produzca.
    """
    if not ctx.in_call_args or len(type_args) < 2:
        return ""
    names = []
    for t in type_args:
        if not isinstance(t, ast.NominalTypeExpr) or t.args:
            return ""
        names.append(t.name)
    return (f"ojo: '{name}<{', '.join(names)}>(...)' se leyo como una llamada "
            f"GENERICA a '{name}' con los tipos {', '.join(names)}; entre los "
            "argumentos de una llamada, 'a < b, c > (d)' se lee asi. Si eran "
            f"comparaciones, ponlas entre parentesis: '({name} < {names[0]})'")
