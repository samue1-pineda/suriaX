"""Operaciones sin resultado posible (EXCxxx): cast, índice, archivo, conversión, desplazamiento, división."""

from __future__ import annotations

from .base import ExcepcionDelPrograma, SuriaXRuntimeError


class InvalidCastRuntimeError(SuriaXRuntimeError):
    """``cast`` sin conversión registrada: un HIR inconsistente (la Semántica ya lo rechaza, SEM016)."""
    code = "RT012"


class IndexOutOfRangeError(ExcepcionDelPrograma):
    """``buf[i]`` con ``i`` fuera de ``[0, tamaño)`` o no entero; se comprueba antes del acceso."""
    code = "EXC002"
    tipo_excepcion = "IndiceFueraDeRango"


class FileAccessError(ExcepcionDelPrograma):
    """Una operación de archivo de ``stdlib/sistema`` que no se pudo hacer.

    El mensaje es canónico, el mismo en la VM y en cualquier plataforma, no el ``strerror``.
    """
    code = "EXC003"
    tipo_excepcion = "ErrorDeArchivo"


class ConversionError(ExcepcionDelPrograma):
    """Un texto que no se puede convertir (``text.parse_int("12a")``, bytes que no son UTF-8)."""
    code = "EXC004"
    tipo_excepcion = "ConversionInvalida"


class ShiftOutOfRangeError(ExcepcionDelPrograma):
    """``x << n`` o ``x >> n`` con ``n`` fuera de ``[0, 64)``."""
    code = "EXC005"
    tipo_excepcion = "DesplazamientoInvalido"


class MatchFailureError(ExcepcionDelPrograma):
    """Un ``match`` sobre un enum o un ``T?`` en el que ninguna rama encaja
    con el valor (F10a: como ``Match_failure`` de OCaml; ``SEM030`` lo avisa
    al compilar)."""
    code = "EXC006"
    tipo_excepcion = "MatchFailure"


class DivisionByZeroError(ExcepcionDelPrograma):
    """``a / 0`` o ``a % 0`` (por un cero literal ni compila: SEM035)."""
    code = "EXC001"
    tipo_excepcion = "DivisionPorCero"
