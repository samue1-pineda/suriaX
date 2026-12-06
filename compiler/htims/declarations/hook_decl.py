"""``HookDecl``: una declaración de hook leída de un ``.py``."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class HookDecl:
    """Una declaración de hook leída de un ``.py``; en el HIR viaja como
    ``HookKind.EXTENDED`` + ``hook_name``."""

    name: str                    #: '__gravity__'
    owner: str                   #: tipo nominal dueño ('Body')
    params: Tuple[str, ...]      #: firma en tipos del LENGUAJE
    returns: str                 #: tipo de retorno del LENGUAJE
    logic: str                   #: símbolo en logic_dir (C++); '' si no hay
    func: str                    #: nombre de la función Python que lo declara
    module: str                  #: nombre de la extensión (basename sin .py)
    file: str                    #: ruta absoluta del .py
    line: int
    column: int
    #: ¿su lógica vive en logic_dir (C++)? Solo si se declaró (EXT028/EXT029).
    cxx: bool = False

    @property
    def key(self) -> Tuple[str, str]:
        """Clave de despacho: ``(dueño, nombre)`` — la misma que el HIR."""
        return (self.owner, self.name)
