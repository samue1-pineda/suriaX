"""Cómo sale un lote de diagnósticos: encabezado, consola, log y resultado."""

from __future__ import annotations

from compiler.errors.error import blocks


def phase_heading(phase: str, diagnostics) -> str:
    """Encabezado del bloque de diagnosticos de una fase.

    Llamar "errores" a una lista que solo trae avisos es mentir en la unica
    linea que el usuario lee entera.
    """
    return f"{'errores' if blocks(diagnostics) else 'avisos'} {phase}"


class DiagnosticsMixin:
    """Publica un lote por los TRES canales a la vez.

    Cada fase que produce diagnósticos los dice en el reporter, los deja en
    el log del fuente y los suma al resultado. Eran tres líneas repetidas en
    seis sitios: olvidar una en uno solo (el log, por ejemplo) era un error
    que no se veía hasta que alguien buscaba ese diagnóstico en el log.
    """

    __slots__ = ()

    def _publish(self, title: str, diagnostics) -> None:
        self.reporter.diagnostics(title, diagnostics)
        self.log.error_batch(diagnostics, source_file=self.path)
        self.result.diagnostics.extend(diagnostics)
