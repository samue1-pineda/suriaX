"""Los ámbitos y los símbolos de la Semántica."""

from __future__ import annotations

from typing import Any, Dict, List


def _scopes(table) -> List[Dict[str, Any]]:
    """El árbol de scopes, tal como el resolver los abrió y cerró."""
    return [
        {
            "id": scope.sid,
            "parent": None if scope.parent is None else scope.parent.sid,
            "kind": scope.kind.name.lower(),
            "label": scope.label or "global",
        }
        for scope in table.scopes
    ]


def _symbols(table) -> List[Dict[str, Any]]:
    """Cada símbolo de cada scope con lo que el compilador sabe de él; los
    miembros (campos, items, exports) van como filas con su dueño."""
    filas: List[Dict[str, Any]] = []

    def fila(sym, namespace: str, owner: str = "") -> Dict[str, Any]:
        # por posición, no por orden de visita del resolver
        usos = sorted(table.uses.get(id(sym), []))
        return {
            "name": sym.name,
            "owner": owner,
            "kind": sym.kind.name.lower(),
            "namespace": namespace,
            "type": None if sym.type is None else _postfix_of(sym.type),
            "ln": sym.ln,
            "col": sym.col,
            "scope": sym.scope_id,
            "mutable": bool(sym.mutable),
            "uses": [{"ln": ln, "col": col} for ln, col in usos],
            # movido (y dónde), hook y dueño, rango declarado, parámetros de tipo
            "moved_at": sym.moved_at,
            "visibility": sym.visibility,
            "hook": sym.hook_name or (
                sym.hook_kind.name.lower() if sym.hook_kind else None),
            "hook_owner": sym.hook_owner,
            "const_value": sym.const_value,
            "type_params": list(sym.type_params),
            "params": None if sym.param_types is None else
                      [_postfix_of(t) for t in sym.param_types],
        }

    # una fila por Symbol: un item de enum está en el scope global y como
    # miembro de su enum, y es el mismo símbolo
    vistos = set()
    for scope in table.scopes:
        for namespace, tabla in (("valor", scope.values), ("tipo", scope.types)):
            for nombre in sorted(tabla):
                sym = tabla[nombre]
                if id(sym) not in vistos:
                    vistos.add(id(sym))
                    filas.append(fila(sym, namespace))
                for miembro in sorted(sym.members or {}):
                    hijo = sym.members[miembro]
                    if id(hijo) in vistos:
                        continue
                    vistos.add(id(hijo))
                    filas.append(fila(hijo, namespace, owner=nombre))
    return filas


def _postfix_of(t) -> str:
    """El tipo en la notación del lenguaje (``Punto ptr mutable``), con el
    mismo formateador que el generador de UML."""
    from compiler.syntax.symbols_uml import _postfijo
    return _postfijo(t)


def _hook_name(pb, kind: int) -> str:
    """``__print__`` a partir de su ``HookKind`` (los del vocabulario fijo)."""
    return "__" + pb.HookKind.Name(kind).lower() + "__"
