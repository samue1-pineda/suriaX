"""El token y los valores que lleva (cadenas, con o sin interpolación)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from .token_type import TokenType


@dataclass(slots=True, frozen=True)
class Interp:
    """Interpolación de una f-string: el ``a`` de ``f"hola{a}"``, como texto crudo.

    El parser la analiza; el lexer solo la delimita. ``col``/``ln`` son donde
    empieza la expresión en el fuente: la línea es la de esta interpolación,
    no la del token, porque dos literales adyacentes en líneas distintas se
    funden en un solo token.
    """

    expr: str
    col: int
    ln: int = 0

    def __repr__(self) -> str:
        return f"Interp({self.expr!r})"


@dataclass(slots=True, frozen=True)
class StringValue:
    """Valor de un literal de cadena: ``parts`` en orden, cada uno ``str`` (escapes ya resueltos) o ``Interp``.

    Una cadena sin interpolación tiene un solo segmento ``str`` (o ninguno si
    está vacía).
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
    """Un token: tipo, lexema escrito, valor ya convertido y posición (línea, columna 1-based)."""

    type: TokenType
    lexeme: str
    value: Any
    ln: int
    col: int

    def __repr__(self) -> str:
        # una línea por token: es el formato de '#test lexer'
        return (
            f"Token({self.type.name}, {self.lexeme!r}, "
            f"{self.value!r}, {self.ln}:{self.col})"
        )
