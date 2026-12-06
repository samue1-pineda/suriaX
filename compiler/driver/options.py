"""El contrato del driver: ``CompileOptions`` (qué se pide), ``CompileResult`` (qué salió) y los códigos de salida.

El código de salida se deriva del resultado (:meth:`CompileResult.exit_code`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

#: códigos de salida del compilador (ver docs/source/flags.md secc. 6).
EXIT_OK = 0
EXIT_COMPILE_ERROR = 1
EXIT_FILE_NOT_FOUND = 2
EXIT_MISSING_DEPENDENCY = 3
EXIT_EXTENSION_ERROR = 4
EXIT_CONFIG_ERROR = 5
#: el compilador falló (ICE000), distinto de 1 ("el programa tiene errores")
EXIT_INTERNAL_ERROR = 6


@dataclass
class CompileOptions:
    """Qué se le pide a una compilación.

    Los volcados ``Optional[str]`` distinguen tres estados: ``None`` = no se
    pidió, ``""`` = a la ruta por defecto, una cadena = esa ruta.
    """
    emit_ast_json: Optional[str] = None
    emit_tokens: Optional[str] = None
    emit_hir: Optional[str] = None
    hir_pretty: Optional[str] = None
    dump_symbols: Optional[str] = None
    hir_text: bool = False
    #: esquema del '.phir' ('--hir-schema'): 2 (pool de tipos) o 1 (inline)
    hir_schema: int = 2
    #: ejecutar: None = no (salvo que el target lo pida), "" = en el motor del
    #: yaml, "compiler" / "interpreter" = ese. 'True' vale como "".
    run: Optional[object] = None
    debug: bool = False
    collect_times: bool = False
    trace_exec: bool = False
    trace_memory: bool = False


@dataclass
class CompileResult:
    """Qué salió de una compilación.

    ``status`` es el motivo por el que se paró (o ``EXIT_OK``); ``phir_path``
    solo está si el HIR se emitió limpio. ``should_run`` dice si el target
    pide ejecutar, pero ejecutar lo decide el llamador.
    """
    path: str
    status: int = EXIT_OK
    config: Dict[str, Any] = field(default_factory=dict)
    phir_path: Optional[str] = None
    should_run: bool = False
    #: motor de ejecución: "compiler" (la VM) o "interpreter"
    motor: str = "interpreter"
    times: Dict[str, float] = field(default_factory=dict)
    metrics: Dict[str, int] = field(default_factory=dict)
    artifacts: Dict[str, str] = field(default_factory=dict)
    diagnostics: List = field(default_factory=list)
    notes: List = field(default_factory=list)
    log_file: Optional[str] = None
    report_file: Optional[str] = None
    trace_events: Optional[List] = None
    #: reporte de --debug a medio construir (le falta la traza de ejecución);
    #: lo cierra 'driver.execute.finish_report'.
    debug_report: Any = None
    #: los léxicos aparte: el reporte de --debug agrupa por fase
    lexer_errors: List = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.status == EXIT_OK

    def exit_code(self) -> int:
        """El código con el que terminaría un proceso que hiciera esto."""
        return self.status


__all__ = [
    "CompileOptions", "CompileResult",
    "EXIT_OK", "EXIT_COMPILE_ERROR", "EXIT_FILE_NOT_FOUND",
    "EXIT_MISSING_DEPENDENCY", "EXIT_EXTENSION_ERROR", "EXIT_CONFIG_ERROR",
    "EXIT_INTERNAL_ERROR",
]
