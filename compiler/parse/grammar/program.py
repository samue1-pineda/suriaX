"""Punto de entrada gramatical, ``program = { top_level } EOF``: el bucle raíz y la recuperación de errores."""

from __future__ import annotations

from typing import List

try:
    from compiler.syntax import ast_nodes as ast
    from compiler.syntax.t_types import TokenType
    from compiler.errors import ParseError
except ImportError:  # pragma: no cover - ejecucion directa
    from compiler.syntax import ast_nodes as ast  # type: ignore
    from t_types import TokenType  # type: ignore
    import ParseError  # type: ignore

try:
    from compiler.syntax.ast_walk import child_fields, deeper_than
except ImportError:  # pragma: no cover - ejecucion directa
    from ast_walk import child_fields, deeper_than  # type: ignore

from ..context import ParserContext
from ..cursor import Cursor
from ..recovery import synchronize
from .modifiers import parse_top_level_item


#: Niveles de nodos que puede anidar una declaración (ella es el nivel 1): un
#: límite del lenguaje, del que dependen las pasadas recursivas y los
#: lectores del HIR. Los paréntesis no cuentan: no dejan nodo.
MAX_NESTING = 500


def parse_program(cursor: Cursor, ctx: ParserContext) -> ast.Program:
    """Analiza el flujo completo sin lanzar: los errores quedan en ``ctx.errors``.

    Un ``RecursionError`` (anidamiento extremo) se convierte en
    ``ExpressionTooDeepError`` en el mismo punto de recuperación; para
    entonces la pila ya se desenrolló.
    """
    tok = cursor.peek()
    items: List[ast.ASTNode] = []

    while not cursor.at_end():
        start_pos = cursor.pos
        try:
            item = parse_top_level_item(cursor, ctx)
            hondo = deeper_than(item, MAX_NESTING)
            if hondo is not None:
                # la declaración entera se descarta: las pasadas siguientes no
                # podrían recorrerla
                ctx.errors.append(ParseError.ExpressionTooDeepError(
                    f"la construccion anida mas de {MAX_NESTING} niveles; "
                    + _nesting_advice(item, hondo),
                    line=hondo.ln, column=hondo.col,
                ))
                continue
            # '@impl Tipo { ... }' se aplana en sus métodos: las fases
            # siguientes solo ven FunctionDecl
            if isinstance(item, ast.ImplDecl):
                items.extend(item.methods)
            else:
                items.append(item)
        except ParseError.ParseError as exc:
            # un token ERROR es un error léxico ya informado: no se repite,
            # pero el item se descarta igual
            if not _on_lexical_error(cursor, exc):
                ctx.errors.append(exc)
            synchronize(cursor, start_pos)
        except RecursionError:
            err_tok = cursor.peek()
            ctx.errors.append(ParseError.ExpressionTooDeepError(
                "construccion anidada excede la profundidad soportada por el parser",
                line=err_tok.ln, column=err_tok.col,
            ))
            synchronize(cursor, start_pos)

    return ast.Program(ln=tok.ln, col=tok.col, items=items)


def _on_lexical_error(cursor: Cursor, exc) -> bool:
    """¿El error de sintaxis es el tropiezo con un token ``ERROR`` (el cursor está en él y el error lo señala)?"""
    tok = cursor.peek()
    return (tok.type is TokenType.ERROR
            and (exc.line, exc.column) == (tok.ln, tok.col))


def _path_to(root: ast.ASTNode, target: ast.ASTNode) -> List[ast.ASTNode]:
    """Los nodos de ``root`` a ``target``, ambos incluidos; iterativo, porque el árbol no cabe en una recursiva."""
    parent = {id(root): None}
    stack = [root]
    while stack:
        node = stack.pop()
        if node is target:
            break
        for name in child_fields(type(node)):
            child = getattr(node, name)
            for c in (child if child.__class__ is list else (child,)):
                if isinstance(c, ast.ASTNode) and id(c) not in parent:
                    parent[id(c)] = node
                    stack.append(c)
    path, node = [], target
    while node is not None:
        path.append(node)
        node = parent.get(id(node))
    return path[::-1]


def _nesting_advice(item: ast.ASTNode, deep: ast.ASTNode) -> str:
    """Qué anida tanto (operadores o bloques) en el camino hasta el nodo que se pasó, y qué hacer."""
    path = _path_to(item, deep)
    blocks = sum(1 for n in path if isinstance(n, ast.Block))
    operators = sum(1 for n in path if isinstance(n, ast.BinaryOp))
    if blocks * 2 >= len(path) // 2 and blocks >= operators:
        # cada bloque cuenta dos niveles: la sentencia y su bloque
        return (f"son {blocks} bloques anidados (un 'if', 'while', 'match' "
                "o 'try' dentro de otro): saca los bloques interiores a "
                "funciones")
    if operators >= len(path) // 2:
        return ("una cadena de operadores ('a + b + c + ...') anida uno "
                "por operador: repartela en variables intermedias")
    return ("son expresiones anidadas (llamadas, indices o accesos dentro de "
            "otros): guarda los resultados intermedios en variables")


__all__ = ["parse_program"]
