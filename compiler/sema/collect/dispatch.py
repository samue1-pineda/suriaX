"""La tabla de la pasada 1 y su entrada."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from typing import Callable, Dict
from .. import traits as _traits
from ..context import SemanticContext
from .functions import _collect_function, _collect_global_var
from .hooks import _value_hooks_on_simple_enums
from .imports import _collect_from_dir, _collect_import_binding, _collect_import_dir
from .registry import _resolve_bounds
from .traits import _collect_trait, _record_conformance
from .types import _collect_enum, _collect_struct, _collect_type_decl


def run(program: ast.Program, ctx: SemanticContext) -> None:
    """Ejecuta la pasada sobre ``program`` acumulando errores en ``ctx``."""
    # '@impl(trait)' se verifica DESPUES de registrar todo (dunders y traits
    # pueden declararse en cualquier orden respecto al @impl).
    pending_impls = []
    for item in program.items:
        if isinstance(item, ast.TraitDecl):
            _collect_trait(item, ctx)
            continue
        deco = None
        if isinstance(item, ast.DecoratorDecl):
            # '@decorador decl' recolecta la declaracion decorada tal cual; el
            # decorador solo se interpreta si es '@impl' (conformidad de trait).
            deco = item
            item = item.target
        handler = _COLLECT_DISPATCH.get(item.__class__)
        if handler is not None:
            handler(item, ctx)
        if deco is not None and deco.name == "impl" and isinstance(item, ast.StructDecl):
            pending_impls.append((deco.args, item.name, deco.ln, deco.col))
        # ExternBlock / ExportDirective / statements sueltos: sin simbolo
        # de nivel superior que registrar (los statements los visita la
        # pasada 3 contra el scope global).

    for trait_names, impl_type, ln, col in pending_impls:
        _traits.check_impl(trait_names, impl_type, ctx, ln, col)
        _record_conformance(trait_names, impl_type, ctx)

    # las COTAS se resuelven al final: nombran traits, y un trait puede
    # declararse despues del generico que lo pide
    _resolve_bounds(program, ctx)
    _value_hooks_on_simple_enums(program, ctx)


# despacho O(1) por clase de nodo (mismo patron que _STATEMENT_DISPATCH).
_COLLECT_DISPATCH: Dict[type, Callable] = {
    ast.FunctionDecl: _collect_function,
    ast.StructDecl: _collect_struct,
    ast.EnumDecl: _collect_enum,
    ast.TypeDecl: _collect_type_decl,
    ast.ImportBinding: _collect_import_binding,
    ast.ImportDirective: _collect_import_dir,
    ast.FromDirective: _collect_from_dir,
    ast.VarDecl: _collect_global_var,
}
