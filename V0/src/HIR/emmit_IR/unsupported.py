"""Lo que el emisor no sabe serializar (HIR005)."""

from __future__ import annotations

from error_handler import HIRError


class UnsupportedMixin:
    __slots__ = ()

    # ------------------------------------------------------------------ #
    # rechazo v1
    # ------------------------------------------------------------------ #
    def _error_unsupported(self, node) -> None:
        """Nodo del AST sin handler en el emisor: se RECHAZA con su posicion en
        vez de degradarse en silencio. Es el fail-fast que garantiza que todo
        lo que la Semantica acepta, o viaja al HIR, o dice por que no."""
        self.errors.append(HIRError.HIRUnsupportedInstructionError(
            f"el nodo '{node.__class__.__name__}' no tiene correspondencia en "
            "el esquema HIR: el emisor no sabe serializarlo. Es un fallo del "
            "compilador, no del programa.",
            line=node.ln, column=node.col, file=self.source_file,
        ))
