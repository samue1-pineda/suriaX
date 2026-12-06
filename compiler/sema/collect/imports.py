"""Imports: ligar un módulo, sus miembros visibles y la regla de paquete."""

from __future__ import annotations

import os
from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import nominal
from typing import Dict, Optional
import compiler.linker as linker_p
from ..context import SemanticContext
from ..symbol_table import Symbol, SymbolKind
from .registry import _register_type


def _collect_import_binding(node: ast.ImportBinding, ctx: SemanticContext) -> None:
    define_import(node.name, node.source, ctx, mutable=(node.qualifier != "const"),
                  visibility=node.visibility)


def _collect_import_dir(node: ast.ImportDirective, ctx: SemanticContext) -> None:
    # sin alias liga el último componente: 'io.string' no es un nombre válido
    default_name = node.lib.rsplit(".", 1)[-1]
    define_import(node.alias or default_name, node, ctx, mutable=False)


def _collect_from_dir(node: ast.FromDirective, ctx: SemanticContext) -> None:
    define_import(node.alias or node.name, node, ctx, mutable=False)


def _same_package(consumer_path: Optional[str], lib_path: Optional[str]) -> bool:
    """¿Consumidor y librería están en el mismo paquete (misma carpeta, o
    el consumidor dentro de la del paquete)? Decide la visibilidad de ``private``."""
    if not consumer_path or not lib_path:
        return False
    lib_dir = lib_path if os.path.isdir(lib_path) else os.path.dirname(lib_path)
    lib_dir = os.path.abspath(lib_dir)
    cons_dir = os.path.dirname(os.path.abspath(consumer_path))
    return cons_dir == lib_dir or cons_dir.startswith(lib_dir + os.sep)


def _visible_members(members: Dict[str, Symbol], same_pkg: bool) -> Dict[str, Symbol]:
    """Miembros visibles para el consumidor: oculta ``private`` a otro
    paquete (``internal`` ya lo filtró el linker)."""
    if same_pkg:
        return members
    return {n: s for n, s in members.items() if s.visibility != "private"}


def define_import(name: str, source, ctx: SemanticContext, *, mutable: bool,
                  visibility: Optional[str] = None) -> None:
    """Registra ``name`` en el scope actual como símbolo IMPORT de su ``.libsrx``.

    Fusiona los hooks, dunders y conversiones visibles de la librería y
    anota la unidad en ``source``. Si la librería no carga, el símbolo queda
    opaco (``members=None``) para no encadenar ``UndefinedSymbolError``.
    """
    library = linker_p.load_library(
        source.lib,
        source_path=ctx.source_path, config=ctx.config,
        errors=ctx.errors, notes=ctx.notes, ln=source.ln, col=source.col,
    )

    members: Optional[Dict[str, Symbol]] = None
    sym_type = nominal(source.lib)
    if library is not None:
        same_pkg = _same_package(ctx.source_path, library.path)
        # clave 'unit' ('IO.stdp'), no el alias: dos paquetes pueden tener
        # submódulos homónimos
        ctx.loaded_libraries.setdefault(library.unit, library.path)
        # un paquete carga todos sus submódulos, y cada uno necesita su .phir
        for sub in library.subs.values():
            ctx.loaded_libraries.setdefault(sub.unit, sub.path)
        source.unit = library.unit
        if not isinstance(source, ast.FromDirective):
            source.binding = name
        # un 'private' se fusiona solo dentro del mismo paquete (igual en
        # hooks, dunders y conversiones)
        for (owner, kind, hname), hook_sym in library.hooks.items():
            if hook_sym.visibility == "private" and not same_pkg:
                continue
            ctx.table.register_hook(owner, kind, hook_sym, name=hname)
        for (owner, dname), dunder_sym in library.dunders.items():
            if dunder_sym.visibility == "private" and not same_pkg:
                continue
            ctx.table.register_dunder(owner, dname, dunder_sym)
        # un par repetido entre librerías se queda con el primero importado
        for (src_t, dst_t), cast_sym in library.casts.items():
            if cast_sym.visibility == "private" and not same_pkg:
                continue
            ctx.table.register_cast(src_t, dst_t, cast_sym)
        if isinstance(source, ast.FromDirective):
            member = library.member(source.name)
            if member is not None and member.visibility == "private" and not same_pkg:
                ctx.error(SemanticError.VisibilityViolationError(
                    f"'{source.name}' es 'private' de '{source.lib}': solo es "
                    "visible dentro de su mismo paquete",
                    line=source.ln, column=source.col,
                ))
                return
            if member is None and source.name in library.internos:
                ctx.error(SemanticError.UnknownLibraryMemberError(
                    f"'{source.lib}' no exporta '{source.name}': existe, pero es "
                    "'internal' (exclusivo de su archivo)",
                    line=source.ln, column=source.col,
                ))
                return
            if member is None:
                ctx.error(SemanticError.UnknownLibraryMemberError(
                    f"'{source.lib}' no exporta '{source.name}'",
                    line=source.ln, column=source.col,
                ))
            else:
                # el símbolo importado es el export bajo el nombre local,
                # parámetros de tipo incluidos
                sub_miembros, sub_ocultos = member.members, None
                if member.kind is SymbolKind.IMPORT and member.members is not None:
                    # un submódulo llega con todos sus miembros: filtrar 'private'
                    sub_miembros = _visible_members(member.members, same_pkg)
                    sub_ocultos = {n: "private" for n in member.members
                                   if n not in sub_miembros}
                imported = Symbol(
                    name=name, kind=member.kind, ln=source.ln, col=source.col,
                    type=member.type, param_types=member.param_types,
                    members=sub_miembros, mutable=mutable, visibility=visibility,
                    type_name=member.type_name, type_params=member.type_params,
                    ocultos=sub_ocultos or member.ocultos,
                    prototype=member.prototype,
                    type_bounds=member.type_bounds, traits=member.traits,
                )
                if member.kind in (SymbolKind.STRUCT, SymbolKind.ENUM):
                    # un tipo va al namespace de tipos, con nombre local y canónico
                    if not _register_type(imported, ctx):
                        ctx.error(SemanticError.DuplicateSymbolError(
                            f"'{name}' ya está declarado en este scope",
                            line=source.ln, column=source.col,
                        ))
                    return
                if not ctx.scope.define_value(imported):
                    ctx.error(SemanticError.DuplicateSymbolError(
                        f"'{name}' ya está declarado en este scope",
                        line=source.ln, column=source.col,
                    ))
                return
        else:
            members = _visible_members(library.all_members(), same_pkg)

    ocultos: Optional[Dict[str, str]] = None
    if library is not None and members is not None:
        ocultos = dict(library.internos)
        ocultos.update({n: "private" for n, s in library.all_members().items()
                        if n not in members and s.visibility == "private"})
    symbol = Symbol(
        name=name, kind=SymbolKind.IMPORT, ln=source.ln, col=source.col,
        type=sym_type, mutable=mutable, members=members, visibility=visibility,
        ocultos=ocultos,
    )
    if not ctx.scope.define_value(symbol):
        # reimportar la misma librería bajo el mismo nombre es idempotente
        existing = ctx.scope.values.get(name)
        if existing is not None and existing.kind is SymbolKind.IMPORT \
                and existing.type == sym_type:
            return
        ctx.error(SemanticError.DuplicateSymbolError(
            f"'{name}' ya está declarado en este scope",
            line=source.ln, column=source.col,
        ))
