"""Leer '<...>' tras un nombre: argumentos de tipo o una comparación."""

from __future__ import annotations

from compiler.errors import ParseError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.t_types import TokenType
from ...context import ParserContext
from ...cursor import Cursor


def _generic_type_args(cursor: Cursor, ctx: ParserContext, permitidos):
    """``"<" type { "," type } ">"`` SI y solo si le sigue uno de ``permitidos``.

    Devuelve ``(argumentos, token que sigue)``, o ``(None, X)`` si lo que
    hay no es esa forma (``X`` es el token tras el ``>`` si los tipos se
    leyeron, ``None`` si ni eso) — en cuyo caso el cursor queda EXACTAMENTE donde
    estaba y el ``<`` lo recoge el motor Pratt como comparacion. Es el unico
    retroceso del parser, y esta acotado: nunca cruza el ``>``, y ningun
    error llega a ``ctx`` porque ``parse_type_args`` senala lanzando, no
    registrando.

    ``permitidos`` es lo que separa ``Caja<int>{...}`` (literal) de
    ``make<int>(...)`` (llamada). Dentro de la condicion de un ``if`` no se
    admite el literal (``ctx.no_struct_literal``), pero la LLAMADA si: no
    puede confundirse con el cuerpo del ``if`` porque termina en ``)``.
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
        # se devuelve QUE seguia: tras 'nombre<tipos>' un fin de valor
        # ('maximo<int>;') es un generico sin llamar, no una comparacion
        cursor.pos = inicio
        return None, siguiente
    return args, siguiente


#: lo que puede seguir a un VALOR completo (fin de sentencia, de argumento o
#: de agrupacion). Tras 'nombre<tipos>' ninguna comparacion termina asi —a
#: 'a < b >' le falta un operando—, asi que ahi solo cabe un generico.
_VALUE_END = (TokenType.SEMICOLON, TokenType.COMMA, TokenType.R_PAREN)


def _generic_without_call(less, name: str) -> None:
    """``maximo<int>`` sin llamarlo: una funcion GENERICA usada como valor.

    Las funciones son valores, pero una generica todavia no: haria falta que
    el HIR lleve la instancia (con que tipos se usa) para que un backend que
    monomorfiza sepa que copia bajar, y eso no se decidio. Se rechaza aqui,
    donde se ve la forma, con lo que hay que escribir; sin esto el error
    salia sobre el '>' hablando de una comparacion que nadie escribio."""
    raise ParseError.InvalidExpressionError(
        f"'{name}<...>' sin llamar: una funcion GENERICA todavia no se "
        "puede usar como valor. Envuelvela en una funcion con los tipos "
        "escritos (fn maximo_int(int a, int b) -> int { return "
        "maximo<int>(a, b); }) y usa esa",
        line=less.ln, column=less.col,
    )


def _comparison_reading(ctx: ParserContext, name: str, type_args) -> str:
    """La explicacion de ``a<b, c>(d)`` cuando tambien eran dos comparaciones.

    Solo entre los argumentos de una llamada (``dos(a < b, c > (d))``), con
    dos o mas argumentos de tipo y todos nombres a secas: es la unica forma
    en que la coma puede separar dos comparaciones. La lectura GENERICA se
    mantiene (decision del mantenedor); esto solo se pega al error que
    produzca, para que diga por que se leyo asi y como escribir la otra."""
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
