"""Lo que el emisor no sabe serializar (HIR005)."""

from __future__ import annotations

from compiler.errors import HIRError


class UnsupportedMixin:
    __slots__ = ()

    def _error_unsupported(self, node) -> None:
        """Rechaza con ``HIR005`` un nodo sin handler, en vez de omitirlo."""
        self.errors.append(HIRError.HIRUnsupportedInstructionError(
            f"el nodo '{node.__class__.__name__}' no tiene correspondencia en "
            "el esquema HIR: el emisor no sabe serializarlo. Es un fallo del "
            "compilador, no del programa.",
            line=node.ln, column=node.col, file=self.source_file,
        ))
