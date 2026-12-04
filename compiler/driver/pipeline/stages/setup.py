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
        # el descubrimiento de extensiones cae dentro de este tramo pero se
        # cronometra aparte: sumarlo dos veces inflaria el TOTAL.
        self.times["config+deps"] = (time.perf_counter() - start
                                     - self.times["htims"])

    def _load_configuration(self) -> None:
        # Una configuracion mal escrita se descartaba en SILENCIO y el sintoma
        # aparecia lejos ("no se encontro la libreria X"). Ahora corta aqui: el
        # resto del pipeline resuelve rutas contra ella, asi que seguir seria
        # compilar contra unos ajustes que el usuario no escribio.
        self.phase.current = "configuracion"
        self.config = load_config(self.path)
        self.result.config = self.config
        config_errors = compilerconfig.errors_of(self.config)
        if config_errors:
            self.reporter.diagnostics("diagnosticos de configuracion", config_errors)
            self.result.diagnostics.extend(config_errors)
        # solo lo CRITICO corta: el resto del pipeline resuelve rutas contra la
        # configuracion, asi que seguir con unos ajustes ya rechazados seria
        # compilar contra algo que el usuario no escribio. Una advertencia (falta
        # 'pyyaml') si deja seguir: el frontend corre con la libreria estandar.
        if any(getattr(e, "severity", "critical") == "critical"
               for e in config_errors):
            raise StopCompilation(EXIT_CONFIG_ERROR)

    def _discover_extensions(self) -> list:
        # capa HTIMS: ANTES del lexico. Descubre y valida las extensiones del
        # proyecto ('extends.srcx' + la lista 'extensions:' del yaml) y deja el
        # resultado en la config. Sin extensiones cuesta un stat y no dice nada;
        # con un manifiesto roto se aborta aqui, antes de tokenizar una linea:
        # el vocabulario del lenguaje depende de esto, asi que compilar contra un
        # conjunto de extensiones a medias reportaria errores en el .srcx que en
        # realidad son del manifiesto.
        self.phase.current = "htims"
        with self._timed("htims"):
            _extensions, errors = htims.discover(self.config)
        return errors

    def _plan_outputs(self) -> None:
        # ¿se ejecuta, y en que motor? '--run' lo pide (con un motor o sin el);
        # sin '--run', solo el target 'interp' ejecuta. El motor por defecto sale
        # del target: 'native' es la VM (compilado) y 'interp' el interprete; el
        # web no corre aqui, y se interpreta.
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
        # el log se abre a nombre de este mismo, todo lo que produzca su
        # compilacion -- incluidos los errores de las .libsrx que importe -- va a
        # 'log/<fuente>.log' y solo ahi
        self.log = compilerconfig.CompilerLog(self.config, source_path=self.path)

    def _reject_broken_extensions(self, errors: list) -> None:
        if errors:
            self._publish("errores de extensiones", errors)
            raise StopCompilation(EXIT_EXTENSION_ERROR, flush_log=True)

    def _check_dependencies(self) -> None:
        # NINGUNA fase exige ya protobuf: el HIR se serializa a mano contra el
        # propio 'hir.proto' (ver 'src/HIR/stubs.py'). Antes esto anadia
        # 'protobuf' al emitir el HIR, y como emitirlo es parte de compilar, la
        # dependencia era de hecho obligatoria para todo.
        try:
            compilerconfig.ensure_dependencies(required=PHASE_DEPS)
        except compilerconfig.DependencyError as exc:
            self.reporter.warn(str(exc))
            raise StopCompilation(EXIT_MISSING_DEPENDENCY) from None
