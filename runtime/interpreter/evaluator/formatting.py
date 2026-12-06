"""El texto de un valor: representación de cadenas y el formato de una f-string."""

from __future__ import annotations

import math
import re
from typing import Any
from .kinds import _TK_BYTE, _TK_FLOAT, _TK_INT


#: escapes de la representación de una cadena o un char: los que acepta el lexer
_ESCAPES = {"\\": "\\\\", "\n": "\\n", "\t": "\\t", "\r": "\\r", "\0": "\\0"}


def _string_repr(s: str, comilla: str) -> str:
    """``"hola\\n"`` / ``'a'``: el texto como se escribiría en el fuente."""
    cuerpo = "".join(_ESCAPES.get(c, "\\" + c if c == comilla else c) for c in s)
    return comilla + cuerpo + comilla


_FORMAT_SPEC = re.compile(r"(0?)([1-9][0-9]*)?(?:\.([0-9]+))?([dxXbof]?)")


def _formatted(valor: Any, tipo, texto: str, spec: str) -> str:
    """El ``texto`` de ``valor`` con el formato ``[0][ancho][.precision][tipo]``.

    Algoritmo propio, el mismo de la VM, y no el ``format`` de Python: ``d x X
    b o`` escriben el valor absoluto en esa base con el signo delante
    (``-ff``); ``f``, con la precisión pedida (6 si no); el ancho rellena a la
    izquierda un número (con ``0`` tras el signo si se pidió) y a la derecha
    todo lo demás.
    """
    m = _FORMAT_SPEC.fullmatch(spec)
    if m is None:
        return texto
    cero, ancho, precision, clase = m.groups()
    if valor is not None and clase:
        if clase == "d":
            texto = str(valor)
        elif clase in "xXbo":
            base = {"x": "x", "X": "X", "b": "b", "o": "o"}[clase]
            texto = ("-" if valor < 0 else "") + format(abs(valor), base)
        elif clase == "f":
            texto = _fixed(float(valor), int(precision) if precision else 6)
    if not ancho or len(texto) >= int(ancho):
        return texto
    ancho = int(ancho)
    numero = tipo is not None and tipo.kind in (_TK_INT, _TK_FLOAT, _TK_BYTE) \
        and valor is not None
    if numero and cero:
        signo = "-" if texto.startswith("-") else ""
        return signo + texto[len(signo):].rjust(ancho - len(signo), "0")
    return texto.rjust(ancho) if numero else texto.ljust(ancho)


def _fixed(x: float, precision: int) -> str:
    """``{x:.2f}``: redondeo correcto, 'inf', '-inf' y 'nan' como Python."""
    if math.isnan(x):
        return "nan"
    if math.isinf(x):
        return "inf" if x > 0 else "-inf"
    return f"{x:.{precision}f}"


def _signed(x: int) -> int:
    x &= _hashing._M64
    return x - (1 << 64) if x >> 63 else x


from . import hashing as _hashing  # noqa: E402  (al final: el ciclo se cierra con el módulo ya completo)
