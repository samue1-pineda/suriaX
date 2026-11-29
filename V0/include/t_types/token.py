"""El token y los valores que lleva (cadenas, con o sin interpolación)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from .token_type import TokenType


@dataclass(slots=True, frozen=True)
class Interp:
    """Referencia interpolada dentro de una f-string: el ``a`` de ``f"hola{a}"``.

    Solo una f-string (prefijo ``f``) produce segmentos ``Interp``; una
    cadena plana ``"..."`` nunca interpola (``{``/``}`` son literales).

    Por ahora solo guarda el texto crudo de la expresion (``expr``). El parser
    es quien la analizara como una expresion real; el lexer solo la delimita.
    ``col`` y ``ln`` son la columna (1-based) y la linea donde empieza la
    expresion en el fuente: el parser ubica cada nodo de la interpolacion a
    partir de ahi. La linea es la de ESTA interpolacion, no la del token: dos
    literales adyacentes en lineas distintas se funden en un solo token, que
    conserva la posicion del primero.
    """

    expr: str
    col: int
    ln: int = 0

    def __repr__(self) -> str:
        return f"Interp({self.expr!r})"


@dataclass(slots=True, frozen=True)
class StringValue:
    """Valor de un literal de cadena, posiblemente interpolado.

    ``parts`` es una lista de segmentos en orden: cada elemento es ``str``
    (texto literal ya con escapes resueltos) o :class:`Interp` (una
    interpolacion ``{expr}``). Un string sin interpolacion tiene un unico
    segmento ``str`` (o ninguno si esta vacio).

    Se construye en una sola pasada por el scanner. ``is_interpolated``
    permite a fases posteriores tomar el camino rapido cuando no hay ``{}``.
    """

    parts: tuple

    @property
    def is_interpolated(self) -> bool:
        return any(isinstance(p, Interp) for p in self.parts)

    def flat(self) -> str:
        """Texto plano uniendo solo los segmentos literales (sin resolver {})."""
        return "".join(p for p in self.parts if isinstance(p, str))

    def __repr__(self) -> str:
        return f"Str({list(self.parts)!r})"


@dataclass(slots=True)
class Token:
    type: TokenType
    lexeme: str
    value: Any
    ln: int
    col: int

    def __repr__(self) -> str:
        # repr compacto en una sola linea para volcar listas de tokens
        # sin ruido visual (usado por la directiva '#test lexer').
        return (
            f"Token({self.type.name}, {self.lexeme!r}, "
            f"{self.value!r}, {self.ln}:{self.col})"
        )
