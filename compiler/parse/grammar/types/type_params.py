"""Parámetros de tipo con cotas (<T: Ord>) y argumentos de tipo (<int>)."""

from __future__ import annotations

from compiler.errors import ParseError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.t_types import TokenType
from ...context import ParserContext
from ...cursor import Cursor
from .names import _qualified_name


def parse_type_params(cursor: Cursor, ctx: ParserContext):
    """``type_params = [ "<" type_param { "," type_param } ">" ]`` -- los
    PARAMETROS de un tipo generico, pegados a su nombre
    (``struct { ... } Vector<T>;``), cada uno con sus COTAS opcionales::

        type_param = IDENTIFIER [ ":" bound { "+" bound } ]
        bound      = NAME { "." NAME }

    Devuelve ``(nombres, cotas)``: la lista de nombres de siempre (lo que
    viaja al HIR) y ``{nombre: [TypeBound, ...]}`` solo con los que llevan
    alguna. Las cotas no cambian ningun nombre: ``<T: Ord>`` declara el mismo
    ``T`` que ``<T>``, y lo que añade lo comprueba la Semantica.

    Espeja a :func:`parse_type_args` pero admite solo NOMBRES: un parametro
    es un nombre que se va a ligar, no un tipo ya escrito. Escribir
    ``Vector<int>`` en una DECLARACION seria declarar un parametro llamado
    'int', que no significa nada; se rechaza con un mensaje que lo dice.
    """
    if not cursor.check(TokenType.LESS):
        return [], {}
    cursor.advance()
    params: list[str] = []
    bounds: dict = {}
    while True:
        name = _type_param(cursor)
        params.append(name)
        if cursor.match(TokenType.COLON):
            written = [_bound(cursor)]
            while cursor.match(TokenType.PLUS):
                written.append(_bound(cursor))
            # 'T: Ord + Ord' no es un error de sintaxis; lo dice la Semantica
            bounds[name] = written
        if not cursor.match(TokenType.COMMA):
            break
    cursor.expect(TokenType.GREATER)
    return params, bounds


def _bound(cursor: Cursor) -> ast.TypeBound:
    """``NAME { "." NAME }`` -- una cota: un trait o un concepto nativo.

    Solo un nombre: una cota no es un tipo (``T: int`` no promete nada que se
    pueda comprobar), y ``T: Caja<int>`` no es una forma del lenguaje."""
    tok = cursor.peek()
    if tok.type is not TokenType.IDENTIFIER:
        raise ParseError.MissingTypeAnnotationError(
            f"una cota es el NOMBRE de un trait o de un concepto ('Eq', 'Ord', "
            f"'Hash', 'Print'), como en '<T: Ord + Hash>'; se encontro "
            f"'{tok.lexeme or tok.type.name}'",
            line=tok.ln, column=tok.col,
        )
    cursor.advance()
    return ast.TypeBound(ln=tok.ln, col=tok.col,
                         name=_qualified_name(cursor, tok.lexeme))


def _type_param(cursor: Cursor) -> str:
    tok = cursor.peek()
    if tok.type is not TokenType.IDENTIFIER:
        raise ParseError.MissingTypeAnnotationError(
            f"un parametro de tipo es un NOMBRE por ligar, no un tipo ya "
            f"escrito: '{tok.lexeme}' no sirve. Escribe 'Vector<T>' para "
            f"declarar el generico y 'Vector<int>' para usarlo",
            line=tok.ln, column=tok.col,
        )
    cursor.advance()
    return tok.lexeme


def parse_type_args(cursor: Cursor, ctx: ParserContext) -> list[ast.TypeExpr]:
    """``type_args = "<" type { "," type } ">"`` -- posicion de ARGUMENTOS DE
    TIPO (EBNF).

    Regla COMPARTIDA por toda construccion que parametrice con tipos: hoy la
    usa ``cast<T>(expr)`` (unica forma nativa); las librerias la reutilizaran
    para genericos (``vec<int>``) sin redefinir la sintaxis de los angulos.

    Aqui ``<``/``>`` no son comparaciones: el llamador YA decidio que esta en
    posicion de argumentos de tipo (p. ej. tras la keyword ``cast``), asi que
    no hay ambiguedad estilo C++ que resolver en este nivel.
    """
    cursor.expect(TokenType.LESS)
    args = [parse_type(cursor, ctx)]
    while cursor.match(TokenType.COMMA):
        args.append(parse_type(cursor, ctx))
    cursor.expect(TokenType.GREATER)
    return args
