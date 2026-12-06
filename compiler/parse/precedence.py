"""Precedencia y asociatividad de los operadores infijos, de menor a mayor.

    asignación < ?? < or < and < igualdad < comparación < | < ^ < &
        < desplazamiento < term (+ -) < factor (* / %)

Los unarios y los sufijos no están aquí: ligan más fuerte que cualquier
binario y los resuelve ``expressions/nud/``.
"""

from __future__ import annotations

from enum import Enum, auto
from typing import Dict, Tuple

try:
    from compiler.syntax.t_types import TokenType
except ImportError:  # pragma: no cover - ejecucion directa
    from t_types import TokenType  # type: ignore


class Assoc(Enum):
    LEFT = auto()
    RIGHT = auto()


# TokenType -> (binding_power, asociatividad); escala con huecos para insertar
# niveles sin renumerar
BINDING_POWER: Dict[TokenType, Tuple[int, Assoc]] = {
    TokenType.ASSIGN: (10, Assoc.RIGHT),
    # asignación compuesta: mismo nivel que '='; 'build_led' la desazucara
    TokenType.PLUS_ASSIGN: (10, Assoc.RIGHT),
    TokenType.MINUS_ASSIGN: (10, Assoc.RIGHT),
    TokenType.STAR_ASSIGN: (10, Assoc.RIGHT),
    TokenType.SLASH_ASSIGN: (10, Assoc.RIGHT),
    TokenType.PERCENT_ASSIGN: (10, Assoc.RIGHT),
    TokenType.AMP_ASSIGN: (10, Assoc.RIGHT),
    TokenType.PIPE_ASSIGN: (10, Assoc.RIGHT),
    TokenType.CARET_ASSIGN: (10, Assoc.RIGHT),
    TokenType.SHIFT_LEFT_ASSIGN: (10, Assoc.RIGHT),
    TokenType.SHIFT_RIGHT_ASSIGN: (10, Assoc.RIGHT),

    # '??' bajo 'or' y asociativo a la derecha, como en C# y Swift:
    # 'a ?? b ?? c' es 'a ?? (b ?? c)'
    TokenType.NULL_COALESCE: (15, Assoc.RIGHT),

    TokenType.OR: (20, Assoc.LEFT),

    TokenType.AND: (30, Assoc.LEFT),

    TokenType.EQUAL: (40, Assoc.LEFT),
    TokenType.NOT_EQUAL: (40, Assoc.LEFT),

    TokenType.LESS: (50, Assoc.LEFT),
    TokenType.LESS_EQUAL: (50, Assoc.LEFT),
    TokenType.GREATER: (50, Assoc.LEFT),
    TokenType.GREATER_EQUAL: (50, Assoc.LEFT),

    # bits entre las comparaciones y la suma, como en Python y Rust (en C
    # 'a & b == c' es 'a & (b == c)')
    TokenType.PIPE: (52, Assoc.LEFT),
    TokenType.CARET: (54, Assoc.LEFT),
    TokenType.ADDRESS: (56, Assoc.LEFT),     # '&' infijo
    TokenType.SHIFT_LEFT: (58, Assoc.LEFT),
    TokenType.SHIFT_RIGHT: (58, Assoc.LEFT),

    TokenType.PLUS: (60, Assoc.LEFT),
    TokenType.MINUS: (60, Assoc.LEFT),

    TokenType.MULTIPLY: (70, Assoc.LEFT),
    TokenType.DIVIDE: (70, Assoc.LEFT),
    TokenType.MODULO: (70, Assoc.LEFT),
}


def next_min_bp(bp: int, assoc: Assoc) -> int:
    """Binding power mínimo del operando derecho: ``bp + 1`` si asocia a la izquierda, ``bp`` si a la derecha."""
    return bp + 1 if assoc is Assoc.LEFT else bp


__all__ = ["Assoc", "BINDING_POWER", "next_min_bp"]
