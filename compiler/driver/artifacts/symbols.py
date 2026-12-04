"""Los ámbitos y los símbolos de la Semántica."""

from __future__ import annotations

from typing import Any, Dict, List


def _scopes(table) -> List[Dict[str, Any]]:
    """El ÁRBOL de scopes, tal como el resolver los abrió y cerró.

    Una tabla de símbolos no es una lista: es un árbol, y enseñar solo su
    nivel global sugiere que el compilador no sabe nada de las variables de
    dentro de una función. Sabe: las declara, las tipa y las destruye.
    """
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
    """Cada símbolo de cada scope, con lo que el compilador averiguó de él.

    Incluye los MIEMBROS (campos de un struct, items de un enum, exports de
    un import) como filas con su dueño: son símbolos de pleno derecho —tienen
    tipo y posición— y viven en un sub-namespace, no en la cadena de scopes.
    """
    filas: List[Dict[str, Any]] = []

    def fila(sym, namespace: str, owner: str = "") -> Dict[str, Any]:
        # ordenados por POSICIÓN, no por el orden en que el resolver visitó
        # el árbol: en 'x = x + y' la escritura se anota después de la
        # lectura, y la lista salía saltando hacia atrás.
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
            # lo que solo este lenguaje sabe de un símbolo: si su valor se
            # transfirió (y dónde), qué hook es y de quién, el rango que
            # declara un tipo de librería, y sus parámetros de tipo.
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

    # UNA fila por símbolo, no por forma de nombrarlo: los items de un enum
    # están a la vez en el namespace global (se pueden escribir pelados) y
    # como miembros de su enum ('Color.ROJO'), y son el MISMO Symbol. Dos
    # filas idénticas sugerían dos entradas en la tabla, que es justo lo que
    # esta vista tiene que dejar claro que no pasa.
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
    """El tipo en la notación DEL LENGUAJE (``Punto ptr mutable``).

    Reutiliza la del generador de UML en vez de escribir una segunda: el
    diagrama y la tabla enseñan el mismo tipo, y dos formateadores acabarían
    contestando distinto (ya pasó: uno prefijo y otro postfijo).
    """
    from compiler.syntax.symbols_uml import _postfijo
    return _postfijo(t)


def _hook_name(pb, kind: int) -> str:
    """``__print__`` a partir de su ``HookKind`` (los del vocabulario fijo)."""
    return "__" + pb.HookKind.Name(kind).lower() + "__"
