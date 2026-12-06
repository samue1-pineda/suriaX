"""Fase AST-tipado: resuelve en sitio los tipos escritos (``TypeExpr``) a ``Type`` y el tipo de cada literal.

No resuelve símbolos: un nominal queda en su nombre.
"""

from __future__ import annotations

try:
    from compiler.syntax import ast_nodes as ast
    from compiler.syntax.ast_walk import walk
    from compiler.syntax.types_ast import (
        LITERAL_TYPES, META_TYPE, PRIMITIVE_TYPES, SELF_TYPE, Type, error_of,
        function_of, nominal, nullable_of, pointer_of,
    )
except ImportError:  # pragma: no cover - ejecucion directa
    from compiler.syntax import ast_nodes as ast  # type: ignore
    from compiler.syntax.ast_walk import walk  # type: ignore
    from types_ast import (  # type: ignore
        LITERAL_TYPES, META_TYPE, PRIMITIVE_TYPES, SELF_TYPE, Type, error_of,
        function_of, nominal, nullable_of, pointer_of,
    )


def resolve_type_expr(type_expr: ast.TypeExpr) -> Type:
    """``TypeExpr`` escrito -> ``Type`` resuelto, de forma puramente estructural."""
    if isinstance(type_expr, ast.PrimitiveTypeExpr):
        return PRIMITIVE_TYPES[type_expr.name]
    if isinstance(type_expr, ast.PointerTypeExpr):
        return pointer_of(resolve_type_expr(type_expr.inner), mut=type_expr.mutable)
    if isinstance(type_expr, ast.NullableTypeExpr):
        return nullable_of(resolve_type_expr(type_expr.inner))
    if isinstance(type_expr, ast.ErrorTypeExpr):
        inner = resolve_type_expr(type_expr.inner) if type_expr.inner is not None else None
        return error_of(inner)
    if isinstance(type_expr, ast.NominalTypeExpr):
        # el nombre va entero aunque esté cualificado ('dt.int8'); los
        # argumentos de un genérico sí se resuelven: son parte de la identidad
        return nominal(type_expr.name,
                       tuple(resolve_type_expr(a) for a in type_expr.args))
    if isinstance(type_expr, ast.MetaTypeExpr):
        return META_TYPE
    if isinstance(type_expr, ast.SelfTypeExpr):
        return SELF_TYPE
    if isinstance(type_expr, ast.FunctionTypeExpr):
        # parámetros en 'args', retorno en 'inner'
        return function_of(tuple(resolve_type_expr(p) for p in type_expr.params),
                           resolve_type_expr(type_expr.ret))
    raise TypeError(f"TypeExpr desconocido: {type(type_expr).__name__}")  # inalcanzable


def resolve_types(program: ast.Program) -> ast.Program:
    """Anota ``restype``/``return_restype`` en todo el árbol y devuelve el mismo ``program``, mutado."""
    for node in walk(program):
        handler = _RESOLVERS.get(node.__class__)
        if handler is not None:
            handler(node)
    return program


def _resolve_var_like(node) -> None:  # Parameter | VarDecl | Field
    # el guardian sin nombre de un 'with' no tiene tipo escrito: se lo da la
    # Semantica a partir de su valor
    if getattr(node, "inferido", False):
        return
    node.restype = resolve_type_expr(node.type)


def _resolve_type_decl(node: ast.TypeDecl) -> None:
    # el tipo del binding de 'const type int8;' es el metatipo; el nominal
    # que declara lo construye la semántica
    node.restype = META_TYPE


def _resolve_function(node: ast.FunctionDecl) -> None:
    node.return_restype = resolve_type_expr(node.return_type)


def _resolve_lambda(node: ast.Lambda) -> None:
    # sus parámetros son 'Parameter' y tienen su propio handler
    node.return_restype = resolve_type_expr(node.return_type)


def _resolve_trait_method(node: ast.TraitMethod) -> None:
    """Resuelve los parámetros y el retorno (``void`` si se omitió) de un prototipo de trait."""
    node.param_restypes = [resolve_type_expr(t) for t in node.params]
    node.return_restype = (resolve_type_expr(node.return_type)
                           if node.return_type is not None
                           else PRIMITIVE_TYPES["void"])


def _resolve_literal(node: ast.Literal) -> None:
    if node.literal_kind != "null":  # 'null' se unifica en Semantica
        node.restype = LITERAL_TYPES[node.literal_kind]


def _resolve_interp(node: ast.InterpolatedString) -> None:
    node.restype = PRIMITIVE_TYPES["str"]


def _resolve_sizeof(node: ast.SizeofExpr) -> None:
    node.restype = PRIMITIVE_TYPES["int"]


def _resolve_cast(node: ast.CastExpr) -> None:
    # el tipo de 'cast<T>(x)' es T; si la conversión vale lo dice la semántica
    node.restype = resolve_type_expr(node.type)


def _resolve_catch(node: ast.CatchClause) -> None:
    if node.type is not None:
        node.restype = resolve_type_expr(node.type)


def _resolve_enum_item(node: ast.EnumItem) -> None:
    node.payload_restypes = [resolve_type_expr(t) for t in node.payload]


def _resolve_struct_literal(node: ast.StructLiteral) -> None:
    # 'Caja<int>{...}' es el nominal con sus argumentos, como la anotación
    # que lo recibe
    node.restype = nominal(node.type_name,
                           tuple(resolve_type_expr(a) for a in node.type_args))


_RESOLVERS = {
    ast.Parameter: _resolve_var_like,
    ast.VarDecl: _resolve_var_like,
    ast.Field: _resolve_var_like,
    ast.TypeDecl: _resolve_type_decl,
    ast.FunctionDecl: _resolve_function,
    ast.Lambda: _resolve_lambda,
    ast.TraitMethod: _resolve_trait_method,
    ast.Literal: _resolve_literal,
    ast.InterpolatedString: _resolve_interp,
    ast.SizeofExpr: _resolve_sizeof,
    ast.CastExpr: _resolve_cast,
    ast.StructLiteral: _resolve_struct_literal,
    ast.EnumItem: _resolve_enum_item,
    ast.CatchClause: _resolve_catch,
}


__all__ = ["resolve_types", "resolve_type_expr"]
