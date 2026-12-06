"""Traits y la conformidad que declara @impl(Contrato)."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from .. import bounds as _bounds, traits as _traits
from ..context import SemanticContext


def _record_conformance(trait_names, impl_type: str, ctx: SemanticContext) -> None:
    """Guarda en el Symbol de ``impl_type`` los traits que declara cumplir.

    Se guarda aunque ``check_impl`` haya dado ``SEM021``, para no repetir el
    error en cada instancia.
    """
    symbol = ctx.scope.resolve_type(impl_type)
    if symbol is None:
        return
    refs = list(symbol.traits)
    for name in trait_names:
        if name in ctx.table.traits:
            ref = _bounds.BoundRef(_bounds.TRAIT, ctx.qualify(name))
            if ref not in refs:
                refs.append(ref)
    symbol.traits = tuple(refs)


def _collect_trait(trait: ast.TraitDecl, ctx: SemanticContext) -> None:
    """Registra un ``@trait``: sus firmas requeridas, en ``table.traits``.

    Un método ``__x__`` lo satisface un ``dunder fn``; uno de nombre llano,
    un método de un bloque ``@impl Tipo { ... }``.
    """
    if trait.name in ctx.table.traits:
        ctx.error(SemanticError.DuplicateSymbolError(
            f"el trait '{trait.name}' ya está declarado",
            line=trait.ln, column=trait.col,
        ))
        return
    ctx.table.traits[trait.name] = _traits.build_trait_sigs(trait)
