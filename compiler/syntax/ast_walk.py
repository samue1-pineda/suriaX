"""Recorrido iterativo del AST (pila explícita, campos hijos cacheados por clase)."""

from __future__ import annotations

from dataclasses import fields
from typing import Any, Callable, Dict, Iterator, Tuple

try:
    from compiler.syntax.ast_nodes import ASTNode
except ImportError:  # pragma: no cover - ejecucion directa
    from ast_nodes import ASTNode  # type: ignore

# clase -> nombres de campos que pueden contener nodos hijos (str, no Field).
_CHILD_FIELDS: Dict[type, Tuple[str, ...]] = {}

# campos que NUNCA contienen nodos AST: posiciones, tipos resueltos
# (``Type`` es un dataclass frozen SIN hijos AST) y strings estructurales.
_LEAF_FIELDS = frozenset({"ln", "col", "restype", "return_restype", "hook",
                          "param_restypes",
                          # 'drops' son anotaciones (ast.Drop), no hijos
                          "drops", "temp_drop", "transfers"})


def child_fields(cls: type) -> Tuple[str, ...]:
    """Campos de ``cls`` que pueden contener hijos, resueltos una sola vez."""
    cached = _CHILD_FIELDS.get(cls)
    if cached is None:
        cached = tuple(
            f.name for f in fields(cls) if f.name not in _LEAF_FIELDS
        )
        _CHILD_FIELDS[cls] = cached
    return cached


def walk(root: Any) -> Iterator[ASTNode]:
    """Itera TODOS los nodos ``ASTNode`` del arbol (preorden, iterativo).

    Los valores hoja (str/int/None/Type) se filtran sin visitarse; las
    listas se aplanan. ``root`` mismo se produce primero si es un nodo.
    """
    stack = [root]
    pop = stack.pop
    push = stack.append
    while stack:
        node = pop()
        if isinstance(node, ASTNode):
            yield node
            for name in child_fields(type(node)):
                child = getattr(node, name)
                if child.__class__ is list:
                    # reversed() preserva el orden de preorden con una pila
                    stack.extend(reversed(child))
                elif isinstance(child, ASTNode):
                    push(child)
        elif node.__class__ is list:
            stack.extend(reversed(node))
        # cualquier otro valor (str, int, Interp, Type, None) es hoja: se ignora


def dispatch_walk(root: Any, handlers: Dict[type, Callable[[Any], None]]) -> None:
    """Recorre el árbol invocando ``handlers[type(nodo)]`` si existe; los demás solo aportan hijos."""
    get = handlers.get
    for node in walk(root):
        handler = get(node.__class__)
        if handler is not None:
            handler(node)


def deeper_than(root: Any, limit: int) -> Any:
    """El primer nodo a más de ``limit`` niveles bajo ``root``, o ``None`` si el árbol cabe.

    ``root`` está en el nivel 1; las listas no cuentan como nivel. Es
    iterativa porque decide si el árbol cabe en las pasadas recursivas, y
    corta en el primer nodo que se pasa.
    """
    nodes = [root]
    depths = [1]
    while nodes:
        node = nodes.pop()
        depth = depths.pop()
        if node.__class__ is list:
            for child in node:
                if isinstance(child, ASTNode):
                    nodes.append(child)
                    depths.append(depth)
            continue
        if depth > limit:
            return node
        below = depth + 1
        for name in child_fields(type(node)):
            child = getattr(node, name)
            if child.__class__ is list:
                nodes.append(child)
                depths.append(below)
            elif isinstance(child, ASTNode):
                nodes.append(child)
                depths.append(below)
    return None


__all__ = ["walk", "dispatch_walk", "child_fields", "deeper_than"]
