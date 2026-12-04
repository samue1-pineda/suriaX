"""Traits y la conformidad que declara @impl(Contrato)."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from .. import bounds as _bounds, traits as _traits
from ..context import SemanticContext


def _record_conformance(trait_names, impl_type: str, ctx: SemanticContext) -> None:
    """``@impl(Contrato) struct ... T;``: el Symbol de ``T`` guarda los traits
    que DECLARA cumplir. Es lo que mira una cota de trait (la conformidad de
    un trait del usuario es explicita). Se guarda aunque ``check_impl`` haya
    dado ``SEM021``: ese error ya se dijo, y no guardarlo sumaria un segundo
    error, en cada instancia, por la misma causa."""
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
    """``@trait`` -> registra el contrato (conjunto de firmas). Un método con
    nombre dunder (``__x__``) se satisface con un ``dunder fn`` homónimo, y
    uno con nombre LLANO (``area``) con un método de un bloque ``@impl Tipo
    { fn area(...) }``: los dos se registran por ``(tipo, nombre)``, y la
    forma del nombre ya dice cuál es cuál (un ``dunder fn`` no puede tener
    nombre llano ni un método de ``@impl`` nombre dunder).

    Antes un método de trait solo podía ser un dunder: un contrato no podía
    pedir los métodos de nombre llano, que son los que un tipo publica."""
    if trait.name in ctx.table.traits:
        ctx.error(SemanticError.DuplicateSymbolError(
            f"el trait '{trait.name}' ya está declarado",
            line=trait.ln, column=trait.col,
        ))
        return
    ctx.table.traits[trait.name] = _traits.build_trait_sigs(trait)
