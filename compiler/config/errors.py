"""Diagnósticos del formato de compilación (familia ``CFG0xx``).

:class:`ConfigError` no hereda de ``compiler.errors`` pero reproduce su
contrato. Toda la familia es crítica salvo ``CFG007`` (falta ``pyyaml``),
que es una advertencia. Ver ``docs/source/internals/driver.md``.
"""

from __future__ import annotations

from typing import Any, Optional

#: fase que se reporta en los diagnósticos (el canal del LSP agrupa por ella).
PHASE = "config"

# --------------------------------------------------------------------------- #
# catálogo de códigos (un código = una causa)
# --------------------------------------------------------------------------- #
CFG001 = "CFG001"  # el archivo existe pero no se pudo leer (I/O, no UTF-8)
CFG002 = "CFG002"  # YAML malformado (error de sintaxis del parser)
CFG003 = "CFG003"  # la raíz del documento no es un mapa clave/valor
CFG004 = "CFG004"  # clave desconocida (típicamente un typo)
CFG005 = "CFG005"  # el valor no es del tipo que la clave espera
CFG006 = "CFG006"  # el valor no está entre los admitidos por esa clave
CFG007 = "CFG007"  # hay un yaml en disco pero falta pyyaml para leerlo


class Location:
    """Ubicación de un diagnóstico; espejo de ``compiler.errors.error.SourceLocation``
    (mismo ``strformat``)."""

    __slots__ = ("line", "column", "file")

    def __init__(self, line: int = 1, column: int = 1, file: Optional[str] = None):
        self.line = line
        self.column = column
        self.file = file

    def strformat(self) -> str:
        if self.file:
            return f"{self.file}:{self.line}:{self.column}"
        return f"line {self.line}, column {self.column}"

    def __str__(self) -> str:
        return self.strformat()


class ConfigError(Exception):
    """Diagnóstico del formato de compilación. Es una excepción, pero el flujo
    normal la acumula y reporta todas."""

    #: severidad por defecto; una instancia puede bajarla (CFG007)
    DEFAULT_SEVERITY = "critical"
    phase: str = PHASE

    __slots__ = ("code", "message", "line", "column", "file", "loc",
                 "severity")

    def __init__(self, code: str, message: str, *, file: Optional[str] = None,
                 line: int = 1, column: int = 1,
                 severity: Optional[str] = None):
        self.severity = severity or self.DEFAULT_SEVERITY
        self.code = code
        self.message = message
        self.line = line
        self.column = column
        self.file = file
        self.loc = Location(line=line, column=column, file=file)
        super().__init__(f"{message}\n{self.loc}")

    def to_dict(self) -> dict[str, Any]:
        """Forma serializable — MISMAS claves que ``CompilerError.to_dict()``."""
        return {
            "code": self.code,
            "message": self.message,
            "line": self.line,
            "column": self.column,
            "file": self.file,
            "phase": self.phase,
            "severity": self.severity,
            "location": self.loc.strformat(),
        }

    def __str__(self) -> str:
        return self.args[0] if self.args else self.message

    def __repr__(self) -> str:  # pragma: no cover - ayuda al depurar tests
        return f"<ConfigError {self.code} {self.loc.strformat()}>"


__all__ = ["PHASE", "Location", "ConfigError",
           "CFG001", "CFG002", "CFG003", "CFG004", "CFG005", "CFG006", "CFG007"]
