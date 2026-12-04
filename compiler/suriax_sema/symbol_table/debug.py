"""El volcado de la tabla para depurar (--dump-symbols-table)."""

from __future__ import annotations

from .table import SymbolTable


def to_debug_dict(table: SymbolTable) -> dict:
    """Vista serializable de una ``SymbolTable`` (para ``#test sem``).

    ``table.hooks`` usa tuplas como clave (``(owner_type, HookKind)``), no
    válidas como clave JSON directa; se proyecta a una lista de objetos
    planos antes de pasar por el serializador genérico
    (``include/ast_json.py``), que sí sabe reflejar ``Symbol`` (dataclass) y
    diccionarios anidados con claves ``str``. El scope global se vuelca
    completo (namespaces ``types`` y ``values``); los scopes de bloque no
    sobreviven a la fase (se descartan al cerrarse) y por eso no aparecen.
    """
    return {
        "global": {
            "types": table.global_scope.types,
            "values": table.global_scope.values,
        },
        "hooks": [
            {"owner_type": owner, "hook": kind.name, "symbol": symbol}
            for (owner, kind, _name), symbol in table.hooks.items()
        ],
        "casts": [
            {"from": repr(source), "to": repr(target), "symbol": symbol}
            for (source, target), symbol in table.casts.items()
        ],
        "dunders": [
            {"owner_type": owner, "name": name, "symbol": symbol}
            for (owner, name), symbol in table.dunders.items()
        ],
        "traits": [
            {"name": name, "methods": [
                {"name": s.name, "params": [repr(p) for p in s.params],
                 "ret": repr(s.ret) if s.ret is not None else None}
                for s in sigs]}
            for name, sigs in table.traits.items()
        ],
    }
