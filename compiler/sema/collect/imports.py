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


# ------------------------------------------------------------------ #
# imports (resolucion real contra .libsrx)
# ------------------------------------------------------------------ #

def _collect_import_binding(node: ast.ImportBinding, ctx: SemanticContext) -> None:
    define_import(node.name, node.source, ctx, mutable=(node.qualifier != "const"),
                  visibility=node.visibility)


def _collect_import_dir(node: ast.ImportDirective, ctx: SemanticContext) -> None:
    # '#import io.string;' sin alias liga el ULTIMO componente ('string');
    # un nombre punteado no es un identificador valido como simbolo.
    default_name = node.lib.rsplit(".", 1)[-1]
    define_import(node.alias or default_name, node, ctx, mutable=False)


def _collect_from_dir(node: ast.FromDirective, ctx: SemanticContext) -> None:
    define_import(node.alias or node.name, node, ctx, mutable=False)


def _same_package(consumer_path: Optional[str], lib_path: Optional[str]) -> bool:
    """¿El archivo consumidor y la librería viven en el MISMO paquete?

    Modelo simple y coherente con ``linker_p/packages.py`` (un paquete es una
    carpeta): mismo directorio, o el consumidor está DENTRO de la carpeta del
    paquete. Basta para la regla de ``private`` (visible entre archivos del
    mismo paquete): los hermanos de una carpeta-paquete se ven; una app que
    importa un paquete externo (otra carpeta) no ve sus ``private``.
    """
    if not consumer_path or not lib_path:
        return False
    lib_dir = lib_path if os.path.isdir(lib_path) else os.path.dirname(lib_path)
    lib_dir = os.path.abspath(lib_dir)
    cons_dir = os.path.dirname(os.path.abspath(consumer_path))
    return cons_dir == lib_dir or cons_dir.startswith(lib_dir + os.sep)


def _visible_members(members: Dict[str, Symbol], same_pkg: bool) -> Dict[str, Symbol]:
    """Miembros de una librería visibles para el consumidor. ``internal`` ya
    se filtró en el linker (``loader``); aquí solo se oculta ``private`` a un
    consumidor de OTRO paquete."""
    if same_pkg:
        return members
    return {n: s for n, s in members.items() if s.visibility != "private"}


def define_import(name: str, source, ctx: SemanticContext, *, mutable: bool,
                  visibility: Optional[str] = None) -> None:
    """Registra ``name`` como símbolo IMPORT resolviendo su ``.libsrx``.

    Pública: ``scope_resolver`` la reutiliza para un ``ImportBinding``
    declarado dentro de un cuerpo de función (mismo comportamiento, scope
    actual en vez de global).

    Si la librería no se puede cargar, el símbolo se registra igualmente
    como *opaco* (``members=None``): así el resto del análisis no produce
    una cascada de ``UndefinedSymbolError`` sobre cada uso de ``IO`` — el
    error real (librería no encontrada/ inválida) ya fue reportado una vez.
    """
    library = linker_p.load_library(
        source.lib,
        source_path=ctx.source_path, config=ctx.config,
        errors=ctx.errors, notes=ctx.notes, ln=source.ln, col=source.col,
    )

    members: Optional[Dict[str, Symbol]] = None
    sym_type = nominal(source.lib)
    if library is not None:
        # ¿el consumidor está en el mismo paquete que la librería? decide si
        # ve los símbolos 'private' (los 'internal' ya no llegan hasta aquí).
        same_pkg = _same_package(ctx.source_path, library.path)
        # registrar la unidad cargada (nombre CALIFICADO -> ruta): la fase HIR
        # emite un .phir POR unidad y el módulo principal solo las referencia.
        # La clave es 'unit' ('IO.stdp'), no 'alias' ('stdp'): dos paquetes
        # con un submódulo homónimo son dos unidades distintas.
        ctx.loaded_libraries.setdefault(library.unit, library.path)
        # importar un PAQUETE carga todos sus submódulos ('IO.stdp.print' es
        # alcanzable desde '#import IO'), así que cada uno es también una
        # unidad del programa y necesita su propio .phir. El padre no los
        # importa: la carpeta los descubre sola (ver linker_p/packages.py).
        for sub in library.subs.values():
            ctx.loaded_libraries.setdefault(sub.unit, sub.path)
        # ...y ANOTAR la resolución en el nodo, para que viaje al HIR y
        # ningún consumidor (intérprete, backend) tenga que repetirla.
        source.unit = library.unit
        if not isinstance(source, ast.FromDirective):
            source.binding = name
        # fusionar los hooks de la libreria en la tabla del consumidor:
        # 'print(x)' sobre un tipo de la libreria despacha a su '__print__'.
        # VISIBILIDAD: un 'private hook' despacha DENTRO de la libreria (donde
        # se compilo) pero NO se fusiona en un consumidor de OTRO paquete —
        # el que usa la libreria no conoce el hook, aunque las funciones que lo
        # usan sigan funcionando. 'internal' ya se filtro en el loader.
        for (owner, kind, hname), hook_sym in library.hooks.items():
            if hook_sym.visibility == "private" and not same_pkg:
                continue
            # la clave viaja ENTERA: un hook declarado por el proyecto
            # (EXTENDED) se distingue por su nombre, no por su kind.
            ctx.table.register_hook(owner, kind, hook_sym, name=hname)
        # ...y sus dunders (métodos de usuario): 'x.__m__()' sobre un tipo de la
        # librería despacha a su cuerpo. Misma regla de visibilidad que hooks:
        # un 'private' solo se fusiona dentro del mismo paquete.
        for (owner, dname), dunder_sym in library.dunders.items():
            if dunder_sym.visibility == "private" and not same_pkg:
                continue
            ctx.table.register_dunder(owner, dname, dunder_sym)
        # ...y su tabla de conversiones (mismo mecanismo). Un par repetido
        # entre librerías se queda con el PRIMERO (determinista por orden de
        # import); no es error del consumidor.
        for (src_t, dst_t), cast_sym in library.casts.items():
            if cast_sym.visibility == "private" and not same_pkg:
                continue
            ctx.table.register_cast(src_t, dst_t, cast_sym)
        if isinstance(source, ast.FromDirective):
            member = library.member(source.name)
            if member is not None and member.visibility == "private" and not same_pkg:
                # existe pero es 'private' y el consumidor es de otro paquete:
                # diagnostico especifico (no el generico 'no exporta').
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
                # '#from lib #import x [as y]': el simbolo importado ES el
                # export (misma firma), expuesto bajo el nombre local. Lleva
                # sus PARAMETROS DE TIPO: sin ellos 'reserve<int>(3)' no
                # sustituia nada y devolvia un 'T ptr mutable'.
                sub_miembros, sub_ocultos = member.members, None
                if member.kind is SymbolKind.IMPORT and member.members is not None:
                    # '#from paquete #import submodulo': el submodulo llega
                    # con TODOS sus miembros, y sus 'private' quedaban a la
                    # vista de un consumidor de otro paquete. Se filtran
                    # igual que en '#import paquete.submodulo'.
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
                    # un TIPO entra al namespace de TIPOS, como uno propio:
                    # bajo el nombre local y bajo el canonico ('cosa.Plano'),
                    # que es el que llevan los tipos ya resueltos. En el de
                    # valores no se podia escribir 'Plano p' ni 'Plano{...}'.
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
        # reimportar la MISMA libreria bajo el mismo nombre es idempotente
        # (harmless, y los ejemplos de la documentacion muestran las formas
        # 'const IO = #import IO;' y '#import IO;' juntas); solo es colision
        # si el nombre ya lo ocupa otra cosa.
        existing = ctx.scope.values.get(name)
        if existing is not None and existing.kind is SymbolKind.IMPORT \
                and existing.type == sym_type:
            return
        ctx.error(SemanticError.DuplicateSymbolError(
            f"'{name}' ya está declarado en este scope",
            line=source.ln, column=source.col,
        ))
