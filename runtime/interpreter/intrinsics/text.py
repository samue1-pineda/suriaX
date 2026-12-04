"""Las primitivas de text: trozos, búsqueda, unión, conversión, UTF-8, partes y líneas."""

from __future__ import annotations

import math
import re
from typing import Any, Callable, Dict, List
from ..errors import ConversionError, IndexOutOfRangeError
from ..memory.block import Block


# --------------------------------------------------------------------------- #
# stdlib/text: cadenas (los indices cuentan CODE POINTS, como 's[i]')
# --------------------------------------------------------------------------- #

def _slice(s: str, desde: int, hasta: int) -> str:
    if not (0 <= desde <= hasta <= len(s)):
        raise IndexOutOfRangeError(
            f"el trozo [{desde}, {hasta}) no cabe en una cadena de {len(s)} "
            "caracteres")
    return s[desde:hasta]


def _find(s: str, parte: str, desde: int) -> int:
    if not (0 <= desde <= len(s)):
        raise IndexOutOfRangeError(
            f"buscar desde {desde} en una cadena de {len(s)} caracteres")
    return s.find(parte, desde)


def _join(partes: Any, n: int, separador: str) -> str:
    if not isinstance(partes, Block) or not (0 <= n <= len(partes)):
        raise IndexOutOfRangeError(f"unir {n} partes de un bloque que no las tiene")
    return separador.join(str(c.value) for c in partes.cells[:n])


def _parse_int_text(s: str) -> int:
    cuerpo = s[1:] if s[:1] in ("+", "-") else s
    if not cuerpo or not all("0" <= c <= "9" for c in cuerpo):
        raise ConversionError(f"'{s}' no es un entero")
    valor = int(s)
    if not (-(1 << 63) <= valor < (1 << 63)):
        raise ConversionError(f"'{s}' no cabe en un int")
    return valor


#: '[+-]digitos[.digitos][e[+-]digitos]': la gramatica de 'text.parse_float'
#: (la misma que comprueba la VM, antes de convertir)
_FLOAT_PATTERN = re.compile(r"[+-]?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")


def _parse_float_text(s: str) -> float:
    """Redondeo CORRECTO: ``float()`` de Python da el ``double`` mas cercano
    al decimal escrito, igual que ``strtod`` en la VM."""
    if _FLOAT_PATTERN.fullmatch(s) is None:
        raise ConversionError(f"'{s}' no es un float")
    valor = float(s)
    if math.isinf(valor):
        raise ConversionError(f"'{s}' no cabe en un float")
    return valor


def _utf8_length(s: str) -> int:
    return len(s.encode("utf-8"))


def _utf8_to_bytes(s: str, destino: Any, n: int) -> None:
    datos = s.encode("utf-8")
    if not isinstance(destino, Block) or len(datos) != n or n > len(destino):
        raise IndexOutOfRangeError(f"{n} bytes no caben en el bloque")
    for i, octeto in enumerate(datos):
        destino.cells[i].write(octeto)


def _utf8_from_bytes(datos: Any, n: int) -> str:
    if not isinstance(datos, Block) or not (0 <= n <= len(datos)):
        raise IndexOutOfRangeError(f"{n} bytes de un bloque que no los tiene")
    crudo = bytes((c.value or 0) & 0xFF for c in datos.cells[:n])
    try:
        return crudo.decode("utf-8")
    except UnicodeDecodeError:
        raise ConversionError("los bytes no son UTF-8 valido") from None


# --- stdlib/text: mayúsculas y clases de caracteres (Unicode) ------------------ #
# Los métodos de 'str' de Python, que siguen la base de datos de Unicode SIN
# idioma (nada de configuración regional: el mismo resultado en cualquier
# máquina). Las clases reciben un 'char', que aquí es un 'str' de largo 1.
#
# 'is_digit' es 'isdecimal' (categoría Nd) y no 'isdigit': este último
# acepta '²' o '①', que no forman un número en base diez. 'is_alnum' es
# 'is_alpha or is_digit' con ESAS definiciones, y no 'isalnum', que además
# acepta '½' o '²' (isnumeric): así las tres clases cuadran entre sí.

def _is_alnum(c: str) -> bool:
    return c.isalpha() or c.isdecimal()


# --- stdlib/text: partir, recortar, contar ------------------------------------- #
# Lo que escrito en suriaX daría una vuelta del intérprete por carácter o por
# parte (ver la cabecera de stdlib/text/main.libsrx). Lo que devuelve VARIAS
# partes se pide en dos tiempos, como 'to_bytes': '__cuenta_*__' dice
# cuántas son y la otra las escribe en un bloque de ese tamaño, que la
# librería entrega como 'Vector' (el host no fabrica structs de la
# librería). Las dos calculan lo mismo, así que siempre coinciden.
#
# El separador vacío lo rechaza la librería ('ValorInvalido') antes de
# llegar aquí; si llegara, se responde sin cortar en vez de dejar escapar el
# 'ValueError' de Python, que sería un fallo del intérprete.

def _split_parts(s: str, separador: str) -> List[str]:
    return s.split(separador) if separador else [s]


def _words_of(s: str) -> List[str]:
    """``str.split()`` sin argumentos: los trozos entre espacios en blanco
    (``str.isspace``, el mismo criterio que ``is_space`` y ``trim``)."""
    return s.split()


def _lines_of(s: str) -> List[str]:
    """Corta en ``"\\n"`` y quita UN ``"\\r"`` de delante (``"\\r\\n"``),
    como ``_read_line``. Un ``"\\r"`` suelto no corta, y lo que sigue al
    último ``"\\n"`` es una línea solo si no está vacío.

    No es ``str.splitlines``: ese también corta en ``\\f``, ``\\v``,
    ``\\x1c``-``\\x1e``, ``\\x85``, U+2028 y U+2029, que un editor no cuenta
    como otra línea, y el número de línea saldría distinto del que ve el
    usuario."""
    partes = s.split("\n")
    ultima = partes.pop()
    lineas = [p[:-1] if p.endswith("\r") else p for p in partes]
    if ultima:
        lineas.append(ultima)
    return lineas


def _write_parts(partes: List[str], destino: Any, n: Any) -> None:
    if not isinstance(destino, Block) or len(partes) != n or n > len(destino):
        raise IndexOutOfRangeError(f"{n} partes no caben en el bloque")
    for i, parte in enumerate(partes):
        destino.cells[i].write(parte)


def _count_occurrences(s: str, parte: str) -> int:
    # 'str.count' cuenta sin solaparse, de izquierda a derecha; con una parte
    # vacía respondería len(s) + 1 (la librería no la deja llegar).
    return s.count(parte) if parte else 0


TEXTO: Dict[str, Callable[..., Any]] = {
    "__cuenta_partes__": lambda s, sep: len(_split_parts(s, sep)),
    "__partir__": lambda s, sep, destino, n: _write_parts(_split_parts(s, sep), destino, n),
    "__cuenta_palabras__": lambda s: len(_words_of(s)),
    "__palabras__": lambda s, destino, n: _write_parts(_words_of(s), destino, n),
    "__cuenta_lineas__": lambda s: len(_lines_of(s)),
    "__lineas__": lambda s, destino, n: _write_parts(_lines_of(s), destino, n),
    # 'strip' sin argumentos quita lo que 'isspace' da por espacio
    "__recorta__": lambda s: s.strip(),
    "__recorta_inicio__": lambda s: s.lstrip(),
    "__recorta_final__": lambda s: s.rstrip(),
    "__apariciones__": _count_occurrences,
    "__buscar_ultimo__": lambda s, parte: s.rfind(parte),
    "__minusculas__": lambda s: s.lower(),
    "__mayusculas__": lambda s: s.upper(),
    "__es_digito__": lambda c: c.isdecimal(),
    "__es_letra__": lambda c: c.isalpha(),
    "__es_alfanumerico__": _is_alnum,
    # el mismo criterio que 'str.strip()' y 'str.split()' sin argumentos
    "__es_espacio__": lambda c: c.isspace(),
    "__es_mayuscula__": lambda c: c.isupper(),
    "__es_minuscula__": lambda c: c.islower(),
}
