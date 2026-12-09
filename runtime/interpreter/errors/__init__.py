"""Errores de ejecución del intérprete, con código estable y posición.

``EXCxxx`` (:class:`ExcepcionDelPrograma`) los atrapa un ``try`` del
programa; ``RTxxx`` no se atrapan y terminan el programa.
"""

from __future__ import annotations

from .base import SuriaXRuntimeError, ExcepcionDelPrograma
from .memory import UseAfterMoveError, DoubleMoveError, UseAfterFreeError, NullDereferenceError, InvalidFreeError, CorruptMemoryHandleError
from .lookup import UndefinedNameError, NotCallableError, MissingIntrinsicError, MissingEntryError, UnsupportedNodeError, NotIndexableError, MissingReturnError, ExternBoundaryError
from .limits import StepLimitError, MemoryLimitError, StackOverflowError
from .operations import InvalidCastRuntimeError, IndexOutOfRangeError, FileAccessError, ConversionError, ShiftOutOfRangeError, DivisionByZeroError, MatchFailureError
from .unwinding import UncaughtThrowError, DestructorThrewError, FinallyThrewError

__all__ = ["SuriaXRuntimeError", "ExcepcionDelPrograma", "UseAfterMoveError", "DoubleMoveError", "UseAfterFreeError", "NullDereferenceError", "InvalidFreeError", "UndefinedNameError", "NotCallableError", "MissingIntrinsicError", "MissingEntryError", "StepLimitError", "UnsupportedNodeError", "InvalidCastRuntimeError", "IndexOutOfRangeError", "NotIndexableError", "FileAccessError", "CorruptMemoryHandleError", "DivisionByZeroError", "ShiftOutOfRangeError", "MatchFailureError", "MissingReturnError", "ExternBoundaryError", "StackOverflowError", "UncaughtThrowError", "DestructorThrewError", "FinallyThrewError"]
