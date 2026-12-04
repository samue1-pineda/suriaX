"""Registrar un tipo y sus parámetros en el ámbito global; resolver cotas."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import nominal
from .. import bounds as _bounds
from ..context import SemanticContext
from ..symbol_table import Symbol, SymbolKind


def _resolve_bounds(program: ast.Program, ctx: SemanticContext) -> None:
    """Resuelve las cotas escritas de cada declaracion generica y las guarda
    en su Symbol (``Symbol.type_bounds``)."""
    reported: set = set()
    for item in program.items:
        decl = ast.undecorated(item)
        if isinstance(decl, ast.FunctionDecl):
            if not decl.type_bounds and not decl.impl_type_bounds:
                continue
            symbol = ctx.fn_symbols.get(id(decl))
            resolved = _bounds.resolve(decl.impl_type_bounds,
                                       list(decl.impl_type_params), ctx,
                                       decl.name, reported)
            resolved.update(_bounds.resolve(decl.type_bounds,
                                            list(decl.type_params), ctx,
                                            decl.name, reported))
            if symbol is not None:
                symbol.type_bounds = tuple(resolved.items())
        elif isinstance(decl, (ast.StructDecl, ast.EnumDecl, ast.TypeDecl)):
            if not decl.type_bounds:
                continue
            resolved = _bounds.resolve(decl.type_bounds, list(decl.type_params),
                                       ctx, decl.name, reported)
            symbol = ctx.scope.resolve_type(decl.name)
            if symbol is not None and symbol.type_params:
                symbol.type_bounds = tuple(resolved.items())


def _canonical(t, ctx: SemanticContext):
    """El tipo con su nucleo nominal en nombre canonico ('a.Node').

    Las anotaciones se resuelven en el parser, que no conoce el scope; esto
    las pasa por la identidad real antes de usarlas como CLAVE de un indice.
    """
    from .. import type_service
    return type_service.canonical(t, ctx.scope)


def _register_type(symbol, ctx: SemanticContext) -> bool:
    """Registra un tipo bajo el nombre escrito Y bajo el canonico.

    Dentro de su propia libreria el tipo se sigue escribiendo ``Vector``,
    pero su identidad ya es ``vector.Vector`` — y esa identidad viaja en los
    tipos resueltos, asi que cualquier consulta posterior (el campo de un
    ``self.datos``, un literal, un hook) la busca por el nombre canonico. Si
    solo estuviera el escrito, esas consultas no encontrarian nada DENTRO de
    la libreria que lo declara, que es justo donde mas se usa.

    Es el MISMO Symbol bajo dos claves, no una copia: anotarlo por una via y
    leerlo por la otra tiene que dar lo mismo.
    """
    if not ctx.scope.define_type(symbol):
        return False
    canonico = symbol.type_name
    if canonico and canonico != symbol.name:
        ctx.scope.define_type(symbol, alias=canonico)
    return True


def _declare_type_params(node, ctx: SemanticContext) -> None:
    """Registra los parametros de un generico como tipos OPACOS del scope.

    ``struct { T ptr datos; } Vector<T>;`` necesita que ``T`` sea un nombre de
    tipo valido para que sus campos, sus metodos y sus hooks
    (``fn __index__(Vector<T> ptr self, int i) -> T``) resuelvan. Un parametro
    es exactamente eso: un tipo del que no se sabe nada mas que su nombre —
    justo lo que ya significa un ``const type`` opaco, asi que no hace falta
    una clase de simbolo nueva.

    Se declara en el scope de la DECLARACION (el archivo de la libreria): el
    consumidor nunca ve ``T``, ve ``Vector<int>``.
    """
    vistos = set()
    for nombre in getattr(node, "type_params", ()):
        if nombre in vistos:
            # 'Par<T, T>': el segundo tapaba al primero en silencio y
            # 'Par<int, str>' ligaba 'T' a 'str' (el ultimo argumento)
            ctx.error(SemanticError.DuplicateSymbolError(
                f"el parametro de tipo '{nombre}' aparece dos veces en "
                f"'{node.name}<{', '.join(node.type_params)}>': cada parametro "
                "nombra un argumento distinto. Usa otro nombre",
                line=node.ln, column=node.col,
            ))
            continue
        vistos.add(nombre)
        param = Symbol(name=nombre, kind=SymbolKind.TYPE, ln=node.ln,
                       col=node.col, type=nominal(nombre), visibility="internal")
        if not ctx.scope.define_type(param):
            # ya existe: o es el parametro de otro generico del mismo archivo
            # (compartirlo es correcto: mismo nombre, mismo papel) o choca con
            # un tipo real, y eso si es un error del autor de la libreria.
            existente = ctx.scope.resolve_type(nombre)
            if existente is not None and existente.kind is not SymbolKind.TYPE:
                ctx.error(SemanticError.DuplicateSymbolError(
                    f"el parametro de tipo '{nombre}' choca con un tipo ya "
                    f"declarado en este archivo",
                    line=node.ln, column=node.col,
                ))


def _declare_type(symbol: Symbol, node, ctx: SemanticContext) -> bool:
    """Registra el tipo que declara ``node``; si el nombre ya era de otro
    tipo, lo reporta (``SEM002``) y devuelve ``False``. Es el cierre comun de
    un ``struct``, un ``enum`` y un ``const type``."""
    if _register_type(symbol, ctx):
        return True
    ctx.error(SemanticError.DuplicateSymbolError(
        f"el tipo '{node.name}' ya está declarado",
        line=node.ln, column=node.col,
    ))
    return False
