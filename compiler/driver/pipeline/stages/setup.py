"""Etapas previas al fuente: configuración, extensiones (HTIMS), plan de
salidas, log y dependencias."""

from __future__ import annotations

import time

import compiler.htims as htims

from ...options import (EXIT_CONFIG_ERROR, EXIT_EXTENSION_ERROR,
                        EXIT_MISSING_DEPENDENCY)
from ..control import StopCompilation
from ..tooling_bridge import PHASE_DEPS, compilerconfig, load_config


class SetupStages:
    """Todo lo que se decide ANTES de leer una línea del fuente."""

    __slots__ = ()

    def _prepare(self) -> None:
        start = time.perf_counter()
        self._load_configuration()
        extension_errors = self._discover_extensions()
        self._plan_outputs()
        self._open_log()
        self._reject_broken_extensions(extension_errors)
        self._check_dependencies()
        # las extensiones se cronometran aparte (no se suman dos veces)
        self.times["config+deps"] = (time.perf_counter() - start
                                     - self.times["htims"])

    def _load_configuration(self) -> None:
        self.phase.current = "configuracion"
        self.config = load_config(self.path)
        self.result.config = self.config
        config_errors = compilerconfig.errors_of(self.config)
        if config_errors:
            self.reporter.diagnostics("diagnosticos de configuracion", config_errors)
            self.result.diagnostics.extend(config_errors)
        # solo lo crítico corta (el resto del pipeline resuelve rutas contra
        # la configuración); una advertencia, como que falte 'pyyaml', no
        if any(getattr(e, "severity", "critical") == "critical"
               for e in config_errors):
            raise StopCompilation(EXIT_CONFIG_ERROR)

    def _discover_extensions(self) -> list:
        # HTIMS, antes del léxico: un manifiesto roto aborta aquí (el
        # vocabulario del lenguaje depende de él)
        self.phase.current = "htims"
        with self._timed("htims"):
            _extensions, errors = htims.discover(self.config)
        return errors

    def _plan_outputs(self) -> None:
        # ¿se ejecuta, y en qué motor? '--run' lo pide; sin él solo el target
        # 'interp'. Por defecto: 'native' -> VM, 'interp' y 'web' -> intérprete
        config = self.config
        target = ((config.get("compilation") or {}).get("target")
                  or config.get("target") or "")
        run = self.wants_run
        requested = "" if run is True else (None if run is False else run)
        self.wants_run = requested is not None or target in ("interp", "interpreter")
        if self.wants_run:
            self.result.motor = requested or (
                "compiler" if target == "native" else "interpreter")
        # ejecutar exige el .phir: se emite a ./dumps
        if self.wants_run and self.emit_hir is None:
            self.emit_hir = ""
        # la vista legible se construye desde el MISMO Module que el .phir
        if self.hir_pretty is not None and self.emit_hir is None:
            self.emit_hir = ""

    def _open_log(self) -> None:
        # todo lo de esta compilación (también los errores de sus .libsrx)
        # va a 'log/<fuente>.log'
        self.log = compilerconfig.CompilerLog(self.config, source_path=self.path)

    def _reject_broken_extensions(self, errors: list) -> None:
        if errors:
            self._publish("errores de extensiones", errors)
            raise StopCompilation(EXIT_EXTENSION_ERROR, flush_log=True)

    def _check_dependencies(self) -> None:
        try:
            compilerconfig.ensure_dependencies(required=PHASE_DEPS)
        except compilerconfig.DependencyError as exc:
            self.reporter.warn(str(exc))
            raise StopCompilation(EXIT_MISSING_DEPENDENCY) from None
