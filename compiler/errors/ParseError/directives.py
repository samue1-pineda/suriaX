"""Directivas: desconocidas, #extern, nombre de librería."""

from __future__ import annotations

from typing import Any
from .base import ParseError


class UnknownDirectiveError(ParseError):
    """La directiva (``#``) no es reconocida por el parser o está mal usada.

    Cubre el token ``DIRECTIVE``: el lexer valida que el nombre exista, pero el
    parser valida su uso (p. ej. ``#test`` con un objetivo desconocido o una
    directiva en una posición no permitida).
    """

    def __init__(self, message: Any = "directiva desconocida o mal ubicada", **kwargs: Any):
        super().__init__(message, code="PAR020", **kwargs)


class InvalidExternBlockError(ParseError):
    """El bloque de interoperabilidad ``#extern cpp{ ... }`` es inválido.

    Cubre el token ``RAW_BLOCK`` y su contexto: objetivo del ``#extern`` no
    soportado (sólo ``cpp``), falta del cuerpo crudo, o uso del bloque en una
    posición no permitida. El contenido C++ en sí se valida en el backend C++,
    no aquí.
    """

    def __init__(self, message: Any = "bloque '#extern' inválido", **kwargs: Any):
        super().__init__(message, code="PAR024", **kwargs)


class InvalidLibraryNameError(ParseError):
    """Un componente de ``lib_name`` (``#import a.b``) no puede nombrar un módulo.

    Caso típico: el alias de un ``#export`` coincide con una palabra
    reservada (``#import io.str``). El ``expect(IDENTIFIER)`` genérico
    reportaría el TOKEN encontrado (``STR``), que no dice nada al usuario;
    esto nombra la causa y la salida.
    """

    def __init__(self, message: Any = "nombre de módulo inválido", **kwargs: Any):
        super().__init__(message, code="PAR026", **kwargs)
