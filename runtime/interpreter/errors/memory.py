"""Memoria y propiedad: usar tras move, doble move, usar tras free, null, free inválido, handle corrupto."""

from __future__ import annotations

from .base import SuriaXRuntimeError


class UseAfterMoveError(SuriaXRuntimeError):
    """Lectura de una celda cuyo valor fue transferido con ``move``."""
    code = "RT001"
    severity = "panic"


class DoubleMoveError(SuriaXRuntimeError):
    """``move`` sobre una celda ya movida."""
    code = "RT002"
    severity = "panic"


class UseAfterFreeError(SuriaXRuntimeError):
    """Acceso a una celda liberada con ``free`` (o a través de un puntero
    colgante hacia ella)."""
    code = "RT003"
    severity = "panic"


class NullDereferenceError(SuriaXRuntimeError):
    """Desreferencia (acceso a miembro/índice) de un valor ``null``."""
    code = "RT004"
    severity = "panic"


class InvalidFreeError(SuriaXRuntimeError):
    """``free`` sobre un valor que no es un puntero vivo."""
    code = "RT005"
    severity = "panic"


class CorruptMemoryHandleError(SuriaXRuntimeError):
    """El backend de memoria recibió un handle INVÁLIDO (``BAD_HANDLE``): una
    celda que no existe. No debería ocurrir con un HIR válido — indica una
    brecha del intérprete o del backend, no un error del programa usuario. Es
    ``panic`` por ser un fallo de integridad de memoria."""
    code = "RT015"
    severity = "panic"
