"""Las clases raíz del AST y los marcadores de posición gramatical."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class ASTNode:
    """Raíz de todos los nodos: ``ln``/``col`` del primer token de la construcción."""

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
    """Anotación de tipo tal como se escribió; ``typed_ast`` la resuelve a un ``types_ast.Type``."""
    __slots__ = ()
