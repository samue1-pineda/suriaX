"""Etapas del frontend: AST -> AST-tipado -> Semántica, y lo que se cuenta
de ellas (métricas, notas, diagnósticos, reporte de ``--debug``)."""

from __future__ import annotations

from error_handler.error import blocks

from ...options import EXIT_COMPILE_ERROR
from ..diagnostics import phase_heading


class FrontendStages:
    """El pipeline completo hasta la tabla de símbolos."""

    __slots__ = ()

    def _run_frontend(self) -> None:
        from src.frontend.parser.typed_ast import resolve_types
        from src.frontend.semantic import analyze

        self.phase.current = "parser"
        with self._timed("parser"):
            self.program = self.parser.parse()

        self.phase.current = "ast-tipado"
        with self._timed("ast-tipado"):
            resolve_types(self.program)

        self.phase.current = "semantica"
        with self._timed("semantica"):
            self.notes = []
            self.libraries = {}
            self.table, self.sem_errors = analyze(
                self.program, source_path=self.path, config=self.config,
                notes=self.notes, libraries=self.libraries,
            )
        # Tras un error lexico o de sintaxis el AST es el "mejor esfuerzo" de
        # la recuperacion: lo que se trago no esta en la tabla, y cada uso de
        # ello salia como un SEM001 FALSO ('suma' no esta declarado sobre una
        # funcion que si lo esta). Sus diagnosticos y notas se descartan, la
        # misma regla que el canal del editor (inspect.emit_diagnostics): los
        # dos dan la misma lista. La tabla se conserva para los volcados.
        if self.lexer.errors or self.parser.ctx.errors:
            self.sem_errors = ()
            self.notes = []

    def _global_symbol_count(self) -> int:
        scope = self.table.global_scope
        return len(scope.values) + len(scope.types)

    def _record_metrics(self) -> None:
        table = self.table
        n_syms = self._global_symbol_count()
        self.result.metrics = {
            "tokens": len(self.tokens), "items": len(self.program.items),
            "simbolos_globales": n_syms, "hooks": len(table.hooks),
            "casts": len(table.casts), "librerias": len(self.libraries),
        }
        # 'frontend OK' solo si de verdad lo esta: antes salia tambien con
        # errores, justo encima de ellos, y se leia como que habia pasado.
        # Un aviso (diagnostico que no bloquea) no lo impide. Las metricas
        # siguen en 'result.metrics' y en el reporte de '--debug'.
        if not (self.lexer.errors or blocks(self.parser.ctx.errors)
                or blocks(self.sem_errors)):
            self.reporter.info(
                f"frontend OK: {len(self.tokens)} tokens, "
                f"{len(self.program.items)} items, "
                f"{n_syms} simbolos globales, {len(table.hooks)} hooks, "
                f"{len(table.casts)} casts"
            )

    def _report_notes(self) -> None:
        # NOTAS: consola (breve) + log estructurado
        # las notas no detienen compilacion, mas sin embargo tampoco deben ser ignoradas
        self.result.notes.extend(self.notes)
        for note in self.notes:
            self.reporter.warn(f"  NOTA {note['code']}: {note['message']}")
            self.log.note(note["code"], note["message"], file=note.get("file"),
                          line=note.get("line"), column=note.get("column"))

    def _report_frontend_diagnostics(self) -> None:
        # Lo que DETIENE la compilacion es la severidad, no el hecho de haber
        # diagnosticos: un aviso se reporta y la compilacion continua, que es
        # lo que la escala de 'Severity' prometia desde el principio.
        for phase, diagnostics in (("sintaxis", self.parser.ctx.errors),
                                   ("semanticos", self.sem_errors)):
            if not diagnostics:
                continue
            self._publish(phase_heading(phase, diagnostics), diagnostics)
            if blocks(diagnostics):
                self.exit_code = EXIT_COMPILE_ERROR

    def _fill_debug_report(self) -> None:
        report = self.report
        if report is None:
            return
        table = self.table
        report.metrics(
            tokens=len(self.tokens), items=len(self.program.items),
            simbolos_globales=self._global_symbol_count(),
            hooks=len(table.hooks), casts=len(table.casts),
            librerias=len(self.libraries),
            errores_sintaxis=len(self.parser.ctx.errors),
            errores_semanticos=len(self.sem_errors),
        )
        report.ast(self.program).symbols(table)
        report.diagnostics("ERRORES DE SINTAXIS", self.parser.ctx.errors)
        report.diagnostics("ERRORES SEMANTICOS", self.sem_errors)
