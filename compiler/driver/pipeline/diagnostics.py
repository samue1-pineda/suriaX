"""Cómo sale un lote de diagnósticos: encabezado, consola, log y resultado."""

from __future__ import annotations

from compiler.errors.error import blocks


def phase_heading(phase: str, diagnostics) -> str:
    """Encabezado del bloque de diagnósticos de una fase ("errores" solo si
    hay alguno que bloquea)."""
    return f"{'errores' if blocks(diagnostics) else 'avisos'} {phase}"


class DiagnosticsMixin:
    """Publica un lote por los tres canales a la vez: el reporter, el log del
    fuente y el resultado."""

    __slots__ = ()

    def _publish(self, title: str, diagnostics) -> None:
        self.reporter.diagnostics(title, diagnostics)
        self.log.error_batch(diagnostics, source_file=self.path)
        self.result.diagnostics.extend(diagnostics)
