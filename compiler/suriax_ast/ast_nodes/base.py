"""Las clases raíz del AST y los marcadores de posición gramatical."""

from __future__ import annotations

from dataclasses import dataclass


# ============================================================================
# raiz y marcadores
# ============================================================================

@dataclass(slots=True)
class ASTNode:
    ln: int
    col: int


class Expression(ASTNode):
    """Nodo que produce un valor."""
    __slots__ = ()


class Statement(ASTNode):
    """Nodo que aparece dentro de un :class:`Block`."""
    __slots__ = ()


class Declaration(ASTNode):
    """Nodo de nivel superior (``top_level``): no aparece dentro de un bloque."""
    __slots__ = ()


class TypeExpr(ASTNode):
    """Anotacion de tipo tal como se escribio en el fuente (sin resolver).

    ``grammar/types/`` construye estos nodos; ``parser/typed_ast.py`` los
    resuelve a un :class:`include.types_ast.Type` estructurado.
    """
    __slots__ = ()
