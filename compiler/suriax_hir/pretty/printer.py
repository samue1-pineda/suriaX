"""La vista legible: compone expresiones, sentencias y declaraciones."""

from __future__ import annotations

from typing import List, Optional, TextIO
from .types import _POS_COL, format_type
from .expressions import ExpressionsPrintMixin
from .statements import StatementsPrintMixin
from .declarations import DeclarationsPrintMixin


class _Printer(ExpressionsPrintMixin, StatementsPrintMixin, DeclarationsPrintMixin):
    """Estado de UNA impresión: stubs, pool de tipos resuelto y salida."""
    __slots__ = ("pb", "out", "types", "_kind_names", "marcas", "lineas",
                 "_citadas", "_lambdas")

    def __init__(self, module, out: TextIO, marcas: Optional[dict] = None,
                 lineas: Optional[List[str]] = None) -> None:
        from ..stubs import load_hir_pb2
        self.pb = load_hir_pb2()
        self.out = out
        # el pool se resuelve UNA vez a texto: cada nodo lo consulta por
        # índice y no vuelve a formatear el mismo tipo (es el mismo motivo
        # por el que el pool existe en el artefacto).
        self.types: List[str] = [format_type(t, self.pb) for t in module.types]
        self._kind_names = {}
        # la vista de DESUGARING: (ln, col, nodo) -> de que azucar salio, y
        # las lineas del fuente para citar lo que se escribio
        self.marcas = marcas or {}
        self.lineas = lineas or []
        self._citadas: set = set()
        # las LAMBDAS de la linea que se esta armando: una expresion es una
        # sola linea, y el cuerpo de una lambda son sentencias. Se escriben
        # justo DEBAJO de la linea que las contiene (ver 'line')
        self._lambdas: list = []

    # -- utilidades ------------------------------------------------------ #
    def type_of(self, type_id: int) -> str:
        """Índice del pool -> texto. 0 (o fuera de rango) = sin tipo."""
        if 0 < type_id < len(self.types):
            return self.types[type_id]
        return ""

    def line(self, text: str, *, ln: int = 0, col: int = 0,
             indent: int = 0) -> None:
        """Una línea, con su posición alineada a la derecha si la tiene."""
        body = "  " * indent + text
        if ln:
            pad = max(1, _POS_COL - len(body))
            body = f"{body}{' ' * pad}@{ln}:{col}"
        self.out.write(body)
        self.out.write("\n")
        if self._lambdas:
            # el cuerpo de cada lambda de esta linea, debajo y sangrado: que
            # LEE del entorno (sus capturas) y sus sentencias
            pending, self._lambdas = self._lambdas, []
            for e in pending:
                lam = e.lambda_expr
                reads = (f"  ⟨lee: {', '.join(lam.captures)}⟩"
                         if lam.captures else "")
                self.line(f"cuerpo de la lambda{reads}", ln=e.ln, col=e.col,
                          indent=indent + 1)
                self.block(lam.body, indent + 2)
