"""``Compilation``: el estado compartido de una compilación y el orden de sus fases (:meth:`Compilation.run`)."""

from __future__ import annotations

import os
from typing import Optional

from ..options import (EXIT_FILE_NOT_FOUND, EXIT_OK, CompileOptions,
                       CompileResult)
from ..reporting import Reporter
from .control import PhaseTracker, StopCompilation, TimingMixin
from .diagnostics import DiagnosticsMixin
from .stages import (DumpStages, FrontendStages, HirStages, SetupStages,
                     SourceStages)


class Compilation(SetupStages, SourceStages, FrontendStages, DumpStages,
                  HirStages, DiagnosticsMixin, TimingMixin):
    """El cuerpo de :func:`~compiler.driver.pipeline.compile_source`; anota en
    ``phase`` dónde va.

    No ejecuta el programa: deja ``should_run`` y el ``.phir`` listos para el
    llamador (ver :mod:`compiler.driver.execute`).
    """

    def __init__(self, path: str, options: CompileOptions, *,
                 reporter: Reporter, phase: PhaseTracker) -> None:
        self.path = path
        self.options = options
        self.reporter = reporter
        self.phase = phase
        self.result = CompileResult(path=path)
        self.times: dict[str, float] = {}

        # lo que las opciones piden, y que el plan de salidas puede ampliar
        # (ejecutar exige el .phir; la vista legible, también)
        self.wants_run = options.run   # el atributo no puede llamarse "run": taparía el método
        self.emit_hir = options.emit_hir
        self.hir_pretty = options.hir_pretty
        if options.debug and self.hir_pretty is None:
            # la vista legible; el texto del protobuf es '--hir-text'
            self.hir_pretty = ""

        # --debug retiene lo que las fases ya producen y lo serializa al final
        self.trace_events: Optional[list] = [] if options.debug else None
        self.report = None

        # lo que cada fase deja para las siguientes
        self.config: dict = {}
        self.log = None
        self.source = ""
        self.lexer = None
        self.tokens: list = []
        self.parser = None
        self.program = None
        self.table = None
        self.sem_errors = ()
        self.notes: list = []
        self.libraries: dict = {}
        self.exit_code = 0
        self.phir_path: Optional[str] = None

    def run(self) -> CompileResult:
        if not os.path.isfile(self.path):
            self.result.status = EXIT_FILE_NOT_FOUND
            return self.result
        try:
            self._prepare()
            self._read_source()
            self._lex()
            self._dump_tokens()
            executed = self._run_test_directive()
            self._report_lexer_errors()
            self._open_debug_report()
            if not executed:
                self._compile_program()
        except StopCompilation as stop:
            if stop.flush_log:
                self.result.log_file = self.log.flush()
            self.result.status = stop.status
            return self.result
        return self._finish()

    def _compile_program(self) -> None:
        """El pipeline completo: AST -> AST-tipado -> Semántica -> HIR."""
        self._run_frontend()
        self._record_metrics()
        self._report_notes()
        self._report_frontend_diagnostics()
        self._fill_debug_report()
        self._dump_frontend()
        self._emit_hir()

    def _finish(self) -> CompileResult:
        # un solo flush de logs por compilacion (cero I/O por evento)
        self.phase.current = "log"
        result = self.result
        result.log_file = self.log.flush()

        ok = self.exit_code == EXIT_OK
        result.status = self.exit_code
        result.phir_path = self.phir_path if ok else None
        result.should_run = bool(self.wants_run) and ok and self.phir_path is not None
        result.times = self.times
        result.trace_events = self.trace_events
        # el reporte de --debug se cierra tras ejecutar (necesita la traza)
        result.debug_report = self.report
        result.lexer_errors = self.lexer.errors
        return result
