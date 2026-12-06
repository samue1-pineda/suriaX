"""Serializador JSON genérico de árboles de dataclasses (AST y AST-tipado), por reflexión."""

from __future__ import annotations

import json
from dataclasses import fields, is_dataclass
from enum import Enum
from typing import Any, Dict, Tuple

# clase -> nombres de campos, resueltos una vez: dataclasses.fields()
# reconstruye la tupla en cada llamada y en un árbol grande domina el costo
_FIELDS_BY_CLASS: Dict[type, Tuple[str, ...]] = {}


def _class_fields(cls: type) -> Tuple[str, ...]:
    cached = _FIELDS_BY_CLASS.get(cls)
    if cached is None:
        cached = tuple(f.name for f in fields(cls))
        _FIELDS_BY_CLASS[cls] = cached
    return cached


def _encode(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Enum):
        return value.name
    if is_dataclass(value):
        node = {"__node__": type(value).__name__}
        for name in _class_fields(type(value)):
            node[name] = _encode(getattr(value, name))
        return node
    if isinstance(value, (list, tuple)):
        return [_encode(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _encode(v) for k, v in value.items()}
    return repr(value)


def to_dict(node: Any) -> Any:
    """Convierte un nodo (o arbol) de dataclasses a estructuras JSON-nativas."""
    return _encode(node)


def to_json(node: Any, *, indent: int = 2) -> str:
    """Vuelca un nodo (o arbol completo) a texto JSON."""
    return json.dumps(to_dict(node), indent=indent, ensure_ascii=False)


__all__ = ["to_dict", "to_json"]
