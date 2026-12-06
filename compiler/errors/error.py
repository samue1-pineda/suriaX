"""Base de los diagnósticos: ``CompilerError``, ``SourceLocation``, la escala ``Severity`` y ``blocks``."""

from __future__ import annotations
from typing import Optional, Any


class Severity:
    """Severidad de un diagnóstico, compartida por compilación y runtime.

      NOTE     informativo (p. ej. NOTE001).
      WARNING  la compilación continúa.
      CRITICAL detiene la compilación (la mayoría de LEX/PAR/AST/SEM/HIR).
      PANIC    como CRITICAL, para violaciones de memoria y fallos internos.
    """
    NOTE = "note"
    WARNING = "warning"
    CRITICAL = "critical"
    PANIC = "panic"

    #: orden para comparar/ordenar por gravedad.
    ORDER = {"note": 0, "warning": 1, "critical": 2, "panic": 3}

    #: a partir de aquí un diagnóstico detiene la compilación.
    BLOCKING = ORDER["critical"]


def blocks(diagnostics) -> bool:
    """¿Alguno de estos diagnósticos detiene la compilación? (severidad
    ``CRITICAL`` o mayor; sin severidad cuenta como ``CRITICAL``). Es el único
    sitio que lo decide."""
    return any(
        Severity.ORDER.get(getattr(d, "severity", Severity.CRITICAL),
                           Severity.BLOCKING) >= Severity.BLOCKING
        for d in diagnostics
    )


class SourceLocation:
    """Archivo, línea y columna de un diagnóstico."""

    def __init__(self, line: int = 1, column: int = 1, file: Optional[str] = None):
        self.line = line
        self.column = column
        self.file = file

    def strformat(self) -> str:
        """Devuelve una cadena legible para mostrar la ubicación."""
        if self.file:
            return f"{self.file}:{self.line}:{self.column}"
        return f"line {self.line}, column {self.column}"

    def __str__(self) -> str:
        return self.strformat()


class SuriWarning(Warning):
    """Advertencia del compilador (``warnings.Warning``); no detiene la compilación."""

    def __init__(self, msg: Any, loc: Any = None, highlightig: bool = True):
        self.msg = str(msg) if msg is not None else ""
        self.loc = self._coerce_location(loc)
        self.highlightig = highlightig
        super().__init__(self._build_message(self.msg, self.loc))

    @staticmethod
    def _coerce_location(loc: Any) -> Optional[SourceLocation]:
        """Convierte distintas formas de ubicación a un SourceLocation."""
        if loc is None:
            return None
        if isinstance(loc, SourceLocation):
            return loc
        if isinstance(loc, (list, tuple)) and len(loc) == 2:
            line, column = loc
            return SourceLocation(line=line, column=column)
        if hasattr(loc, "strformat"):
            return loc
        return SourceLocation(line=1, column=1, file=str(loc))

    @staticmethod
    def _build_message(msg: str, loc: Optional[SourceLocation]) -> str:
        """Compone el mensaje final mostrando el texto y la ubicación."""
        if loc is None:
            return msg
        return f"{msg}\n{loc}"

    def __str__(self) -> str:
        return self.args[0] if self.args else self.msg


class CompilerError(Exception):
    """Error base del compilador: código estable, mensaje, ubicación, fase y
    severidad; ``to_dict()`` da la forma que usan el log y el canal de
    diagnósticos."""

    #: las subclases de memoria la suben a ``PANIC``
    severity: str = Severity.CRITICAL

    def __init__(
        self,
        message: Any,
        code: str = "ERR000",
        line: Optional[int] = None,
        column: Optional[int] = None,
        file: Optional[str] = None,
        phase: Optional[str] = None,
        loc: Any = None,
    ):
        self.code = code
        self.message = str(message) if message is not None else ""
        self.line = line
        self.column = column
        self.file = file
        self.phase = phase

        self.loc = self._coerce_location(loc, line=line, column=column, file=file)

        super().__init__(self._build_message(self.message, self.loc))

    @staticmethod
    def _coerce_location(
        loc: Any,
        line: Optional[int],
        column: Optional[int],
        file: Optional[str],
    ) -> Optional[SourceLocation]:
        """Convierte distintos tipos de ubicación a SourceLocation."""
        if loc is None:
            if line is None and column is None and file is None:
                return None
            return SourceLocation(line=line or 1, column=column or 1, file=file)
        if isinstance(loc, SourceLocation):
            return loc
        if isinstance(loc, (list, tuple)) and len(loc) == 2:
            line, column = loc
            return SourceLocation(line=line, column=column, file=file)
        if hasattr(loc, "strformat"):
            return loc
        return SourceLocation(line=line or 1, column=column or 1, file=file)

    @staticmethod
    def _build_message(msg: str, loc: Optional[SourceLocation]) -> str:
        """Genera el texto final del error con o sin ubicación."""
        if loc is None:
            return msg
        return f"{msg}\n{loc}"

    def to_dict(self) -> dict[str, Any]:
        """Devuelve una forma serializable del error para logs, JSON o tests."""
        return {
            "code": self.code,
            "message": self.message,
            "line": self.line,
            "column": self.column,
            "file": self.file,
            "phase": self.phase,
            "severity": self.severity,
            "location": self.loc.strformat() if self.loc else None,
        }

    def __str__(self) -> str:
        return self.args[0] if self.args else self.message

