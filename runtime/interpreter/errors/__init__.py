"""Errores de RUNTIME del intérprete (``ARQUITECTURA.md`` — módulo ``errors.py``).

Jerarquía propia, separada de ``compiler/suriax_errors`` (esos son errores de
COMPILACIÓN): aquí el programa ya validó estáticamente y falla EJECUTANDO —
la red de la que caen los casos que el análisis conservador no ve
(use-after-move a través de ramas, use-after-free, null deref...).

Cada error lleva código estable y la posición (``ln``/``col``) del nodo HIR
que lo disparó, para el reporte educativo. Hay DOS familias:

- ``EXCxxx`` (:class:`ExcepcionDelPrograma`): una operación sin resultado
  posible —dividir entre cero, un índice fuera de rango, un ``cast`` que no
  convierte—. Es una EXCEPCIÓN del programa, como en Python: el ``try`` más
  cercano la atrapa (``catch (excepciones.DivisionPorCero e)`` o
  ``catch (e)``); solo si nadie la atrapa termina el programa.
- ``RTxxx``: el programa está ROTO o la máquina no puede seguir (usar algo
  después de ``move``, agotar la pila, un destructor que lanza). No se
  atrapan: siempre terminan el programa.
"""

# Este paquete reemplaza al modulo errors.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .base import SuriaXRuntimeError, ExcepcionDelPrograma
from .memory import UseAfterMoveError, DoubleMoveError, UseAfterFreeError, NullDereferenceError, InvalidFreeError, CorruptMemoryHandleError
from .lookup import UndefinedNameError, NotCallableError, MissingIntrinsicError, MissingEntryError, UnsupportedNodeError, NotIndexableError, MissingReturnError, ExternBoundaryError
from .limits import StepLimitError, MemoryLimitError, StackOverflowError
from .operations import InvalidCastRuntimeError, IndexOutOfRangeError, FileAccessError, ConversionError, ShiftOutOfRangeError, DivisionByZeroError
from .unwinding import UncaughtThrowError, DestructorThrewError, FinallyThrewError

__all__ = ["SuriaXRuntimeError", "ExcepcionDelPrograma", "UseAfterMoveError", "DoubleMoveError", "UseAfterFreeError", "NullDereferenceError", "InvalidFreeError", "UndefinedNameError", "NotCallableError", "MissingIntrinsicError", "MissingEntryError", "StepLimitError", "UnsupportedNodeError", "InvalidCastRuntimeError", "IndexOutOfRangeError", "NotIndexableError", "FileAccessError", "CorruptMemoryHandleError", "DivisionByZeroError", "ShiftOutOfRangeError", "MissingReturnError", "ExternBoundaryError", "StackOverflowError", "UncaughtThrowError", "DestructorThrewError", "FinallyThrewError"]
