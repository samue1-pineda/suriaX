"""El 'drop' que inserta el compilador al cerrar un ámbito."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List, Optional


@dataclass(slots=True)
class Drop:
    """Una destrucción que el compilador inserta al cerrar un bloque.

    Es una anotación de la semántica, no sintaxis: no hereda de ``ASTNode`` y
    ``ast_walk`` la salta.
    """
    path: List[str] = field(default_factory=list)
    """Ruta del valor a destruir: ``["b"]`` para un local, ``["c", "b"]`` para
    el campo de un local. Se aplana AQUI —y no se resuelve en ejecucion—
    porque saber que campos poseen recursos es una pregunta sobre el TIPO, y
    esa la contesta el compilador."""
    hook: Optional[Any] = None
    """``Symbol`` del ``__free__`` que destruye lo que hay al final de ``path``."""
    by_type: bool = False
    """Destruir por el TIPO CONCRETO (``hook`` vacío): lo que hay al final de
    ``path`` no se puede aplanar aquí —un ``T``, un ``catch (e)`` sin tipo, un
    bloque de un campo— y lo decide el consumidor (ver ``Drop.by_type`` en
    ``hir.proto``)."""
