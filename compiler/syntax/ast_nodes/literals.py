"""Literales y f-strings."""

from __future__ import annotations

from dataclasses import dataclass, field
from compiler.syntax.types_ast import Type
from typing import Any, List, Optional, Union
from .base import Expression


@dataclass(slots=True)
class Literal(Expression):
    value: Any
    literal_kind: str  # 'int' | 'float' | 'str' | 'char' | 'bool' | 'null'
    restype: Optional[Type] = None


@dataclass(slots=True)
class InterpolatedString(Expression):
    """``f"texto{expr}texto"`` con al menos una interpolación; sin ninguna es un ``Literal`` plano.

    ``parts`` alterna texto (``str``) y cada ``{expr}`` ya analizado.
    """
    parts: List[Union[str, Expression]] = field(default_factory=list)
    restype: Optional[Type] = None


@dataclass(slots=True)
class FormattedValue(Expression):
    """``{valor!r:08b}``: una interpolación con formato (como el nodo de Python).

    Solo dentro de ``InterpolatedString.parts`` y solo si hay ``!r`` o ``:``.
    ``conversion`` ``"r"`` pide la representación; ``format_spec`` es
    ``[0][ancho][.precision][tipo]`` con ``tipo`` en ``d x X b o f``.
    """
    value: Expression
    conversion: str = ""
    format_spec: str = ""
    restype: Optional[Type] = None
