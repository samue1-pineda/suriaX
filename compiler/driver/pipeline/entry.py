"""La entrada pública: compilar un fuente y convertir lo inesperado en ICE."""

from __future__ import annotations

from typing import Optional

from compiler.errors.InternalCompilerError import InternalCompilerError

from ..options import CompileOptions, CompileResult
from ..reporting import Reporter, SilentReporter
from .compilation import Compilation
from .control import PhaseTracker


def compile_source(path: str, options: Optional[CompileOptions] = None, *,
                   reporter: Optional[Reporter] = None) -> CompileResult:
    """Compila ``path`` y devuelve lo que salió, sin imprimir nada por su cuenta.

    Un error del programa viaja en ``CompileResult.diagnostics``. Un error del
    compilador se lanza como :class:`InternalCompilerError` (ICE000), con la
    fase y la excepción original encadenada, para que nadie lo confunda con
    "el programa tiene errores".
    """
    from compiler.linker import nueva_compilacion
    nueva_compilacion()     # la caché del linker es de ESTA compilación
    phase = PhaseTracker()
    try:
        compilation = Compilation(path, options or CompileOptions(),
                                  reporter=reporter or SilentReporter(),
                                  phase=phase)
        return compilation.run()
    except InternalCompilerError:
        raise
    except Exception as exc:  # noqa: BLE001 - se reporta como ICE, nunca se traga
        raise InternalCompilerError.desde(exc, phase=phase.current, file=path) from exc
