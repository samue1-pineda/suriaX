"""Operaciones sin resultado posible (EXCxxx): cast, índice, archivo, conversión, desplazamiento, división."""

from __future__ import annotations

from .base import ExcepcionDelPrograma, SuriaXRuntimeError


class InvalidCastRuntimeError(SuriaXRuntimeError):
    """``cast`` sin conversión resoluble en runtime (par no registrado).

    NO es atrapable: la Semántica ya rechaza toda conversión sin resultado
    (SEM016), así que llegar aquí indica un HIR inconsistente, no un
    programa que pueda recuperarse. Cuando exista una conversión que pueda
    fallar con un programa válido (``str`` -> ``int``), su fallo será una
    excepción del programa (``EXC004``)."""
    code = "RT012"


class IndexOutOfRangeError(ExcepcionDelPrograma):
    """``buf[i]`` con ``i`` fuera de ``[0, tamaño)`` (o no entero) sobre un
    bloque reservado con ``__reserve__``. Se atrapa como
    ``excepciones.IndiceFueraDeRango``: el acceso se COMPRUEBA antes de
    hacerse, así que la memoria sigue intacta y el programa puede seguir."""
    code = "EXC002"
    tipo_excepcion = "IndiceFueraDeRango"


class FileAccessError(ExcepcionDelPrograma):
    """Una operación de archivo de ``stdlib/sistema`` que no se pudo hacer: no
    existe, es una carpeta, no es UTF-8, falta permiso. Se atrapa como
    ``excepciones.ErrorDeArchivo``.

    El mensaje es CANÓNICO (no el ``strerror`` del sistema): el mismo texto
    en el intérprete y en la VM, en Windows y en Linux. El del sistema cambia
    con el idioma y la plataforma, y un programa que lo imprime daría otra
    salida en cada máquina."""
    code = "EXC003"
    tipo_excepcion = "ErrorDeArchivo"


class ConversionError(ExcepcionDelPrograma):
    """Un texto que no se puede convertir: ``text.parse_int("12a")``, unos
    bytes que no son UTF-8. Se atrapa como ``excepciones.ConversionInvalida``.
    El mensaje es canonico, el mismo en la VM."""
    code = "EXC004"
    tipo_excepcion = "ConversionInvalida"


class ShiftOutOfRangeError(ExcepcionDelPrograma):
    """``x << n`` o ``x >> n`` con ``n`` fuera de ``[0, 64)``.

    En C es comportamiento indefinido y en Python da un entero de otro
    tamaño; aqui no hay respuesta que dar con 64 bits, y el programa puede
    atraparlo (``excepciones.DesplazamientoInvalido``).
    """
    code = "EXC005"
    tipo_excepcion = "DesplazamientoInvalido"


class DivisionByZeroError(ExcepcionDelPrograma):
    """``a / 0`` o ``a % 0``.

    Existe porque el fallo salia como un ``ZeroDivisionError`` de Python: un
    traceback del intérprete en vez de un diagnóstico del lenguaje, sin
    posición y sin decirle al usuario que su programa dividió por cero. Un
    error del programa se reporta como tal; un traceback es un fallo del
    compilador, y confundirlos hace imposible saber cuál de los dos pasó.

    Se atrapa como ``excepciones.DivisionPorCero``. Una división por un cero
    LITERAL (``x / 0``) ni siquiera compila: SEM035.
    """
    code = "EXC001"
    tipo_excepcion = "DivisionPorCero"
