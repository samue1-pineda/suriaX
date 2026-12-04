"""Environment de ejecución: una cadena de frames ``nombre -> Cell``, uno por scope léxico."""

from __future__ import annotations

from typing import Optional

from ..errors import UndefinedNameError
from ..memory.pointer import Cell


class Frame:
    """Un scope en ejecución; el raíz de una llamada cuelga de los globales de su unidad."""

    __slots__ = ("cells", "parent", "lanzados")

    def __init__(self, parent: Optional["Frame"] = None) -> None:
        self.cells: dict[str, Cell] = {}
        self.parent = parent
        #: solo en el marco de un 'catch': binding -> la clave del tipo con el
        #: que llegó el valor, para que 'throw e;' la recupere. None en otro marco.
        self.lanzados: Optional[dict] = None

    def lanzado(self, name: str):
        """La clave de tipo con la que llegó el binding ``name`` de un
        ``catch``, o None si ``name`` no es un binding de ``catch``."""
        frame: Optional[Frame] = self
        while frame is not None:
            if name in frame.cells:
                return frame.lanzados.get(name) if frame.lanzados else None
            frame = frame.parent
        return None

    def define(self, name: str, cell: Cell) -> None:
        """Liga ``name`` en este frame; el último ``define`` gana."""
        self.cells[name] = cell

    def lookup(self, name: str, *, ln: int = 0, col: int = 0) -> Cell:
        """La celda de ``name`` subiendo por la cadena; ``UndefinedNameError`` (RT006) si no está."""
        frame: Optional[Frame] = self
        while frame is not None:
            cell = frame.cells.get(name)
            if cell is not None:
                return cell
            frame = frame.parent
        raise UndefinedNameError(
            f"'{name}' no está ligado en runtime (brecha del análisis estático)",
            ln=ln, col=col,
        )

    def try_lookup(self, name: str) -> Optional[Cell]:
        """Como :meth:`lookup`, pero ``None`` si no está."""
        frame: Optional[Frame] = self
        while frame is not None:
            cell = frame.cells.get(name)
            if cell is not None:
                return cell
            frame = frame.parent
        return None


__all__ = ["Frame"]
