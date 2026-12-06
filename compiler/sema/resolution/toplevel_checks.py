"""Comprobaciones de nivel superior que corren antes de los cuerpos."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.ast_walk import walk as _walk
from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional
from ..context import SemanticContext
from ..symbol_table import SymbolKind
from .constants import _VISIBILITY_RANK, _VISIBILITY_TEXT
from .type_utils import _core


def _no_narrower_type_in_signature(fn: ast.FunctionDecl,
                                   ctx: SemanticContext) -> None:
    """Aviso SEM049: una función de librería más visible que un tipo de su
    firma (``fn f() -> P`` con ``private struct P``)."""
    if not (ctx.unit or (ctx.source_path or "").endswith(".libsrx")):
        return
    if fn.specifier in ("hook", "dunder") or fn.name.startswith("__"):
        return      # un hook no se llama por nombre
    rank = _VISIBILITY_RANK.get(fn.visibility, 2)
    if rank == 0:
        return
    firma = [(f"el parametro '{p.name}'", p.restype) for p in fn.params]
    firma.append(("el retorno", fn.return_restype))
    # los parámetros de tipo son 'internal' pero el consumidor pone el suyo
    own_params = set(fn.type_params or ()) | set(
        getattr(fn, "impl_type_params", None) or ())
    for where, typ in firma:
        for name in _nominal_names(typ):
            if name in own_params:
                continue
            symbol = ctx.table.global_scope.types.get(name.rsplit(".", 1)[-1]) \
                if "." not in name or name.startswith(f"{ctx.unit}.") else None
            if symbol is None or symbol.kind not in (
                    SymbolKind.STRUCT, SymbolKind.ENUM, SymbolKind.TYPE):
                continue
            if _VISIBILITY_RANK.get(symbol.visibility, 2) >= rank:
                continue
            ctx.error(SemanticError.NarrowerTypeInSignatureWarning(
                f"'{fn.name}' se ve fuera de "
                f"{'su paquete' if rank == 2 else 'su archivo'}, pero {where} "
                f"es de tipo '{symbol.name}', que es "
                f"{_VISIBILITY_TEXT[symbol.visibility]}: quien llama a "
                f"'{fn.name}' no puede nombrar ese tipo (ni guardar el valor "
                f"en una variable). Haz '{symbol.name}' tan visible como "
                f"'{fn.name}', o restringe '{fn.name}'",
                line=fn.ln, column=fn.col,
            ))
            return


def _nominal_names(t: Optional[Type]):
    """Los nombres nominales que aparecen en ``t``, a cualquier profundidad."""
    pending = [t]
    while pending:
        t = pending.pop()
        if t is None:
            continue
        if t.kind is TypeKind.NOMINAL and t.name:
            yield t.name
        pending.extend(t.args)
        pending.append(t.inner)


def _no_global_before_declaration(stmt: ast.Statement, pending: dict,
                                  ctx: SemanticContext) -> None:
    """SEM045: una sentencia de nivel superior nombra una global declarada después.

    Solo el uso directo; a través de una función llamada sigue siendo ``RT006``.
    """
    global_values = ctx.table.global_scope.values
    for node in _walk(stmt):
        if node.__class__ is not ast.Identifier:
            continue
        later = pending.get(node.name)
        if later is None:
            continue
        symbol = global_values.get(node.name)
        if symbol is None or symbol.kind is not SymbolKind.VAR \
                or (symbol.ln, symbol.col) != (later.ln, later.col):
            continue
        if later is stmt:
            why = (f"'{node.name}' se usa en su propio valor inicial: cuando se "
                   "evalua, todavia no tiene valor")
        else:
            user = (f"el valor inicial de '{stmt.name}'"
                    if isinstance(stmt, ast.VarDecl) else "esta sentencia")
            why = (f"'{node.name}' se usa en {user} pero se declara despues "
                   f"(linea {later.ln}): las globales se inician en el orden en "
                   f"que se escriben, y aqui '{node.name}' todavia no existe. "
                   f"Declara '{node.name}' antes")
        ctx.error(SemanticError.GlobalUsedTooEarlyError(
            why, line=node.ln, column=node.col))


def _is_generic(fn: ast.FunctionDecl) -> bool:
    """¿El cuerpo de ``fn`` habla de un parámetro de tipo (suyo, de su
    ``@impl`` o de un receptor genérico)?"""
    if fn.type_params or getattr(fn, "impl_type_params", None):
        return True
    receptor = _core(fn.params[0].restype) if fn.params else None
    return receptor is not None and receptor.kind is TypeKind.NOMINAL \
        and bool(receptor.args)
