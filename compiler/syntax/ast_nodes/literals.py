"""Literales y f-strings."""

from __future__ import annotations

from dataclasses import dataclass, field
from compiler.syntax.types_ast import Type
from typing import Any, List, Optional, Union
from .base import Expression


# ============================================================================
# expresiones
# ============================================================================

@dataclass(slots=True)
class Literal(Expression):
    value: Any
    literal_kind: str  # 'int' | 'float' | 'str' | 'char' | 'bool' | 'null'
    restype: Optional[Type] = None


@dataclass(slots=True)
class InterpolatedString(Expression):
    """``f"texto{expr}texto"`` con al menos una interpolacion.

    Solo una f-string (prefijo explicito ``f``) puede producir este nodo:
    las cadenas planas ``"..."`` no interpolan (``{``/``}`` literales).
    ``parts`` alterna segmentos ``str`` (texto literal) y :class:`Expression`
    (cada ``{expr}`` ya analizado por el parser -- el lexer solo delimitaba
    el texto crudo, ver ``Interp`` en ``include/t_types/``). Una f-string
    SIN interpolaciones toma el camino rapido y se representa como un
    :class:`Literal` plano (``literal_kind='str'``), evitando este nodo.
    """
    parts: List[Union[str, Expression]] = field(default_factory=list)
    restype: Optional[Type] = None


@dataclass(slots=True)
class FormattedValue(Expression):
    """``{valor!r:08b}``: una interpolacion con su FORMATO (el nombre es el
    del AST de Python, que tiene el mismo nodo para lo mismo).

    Solo aparece dentro de ``InterpolatedString.parts``, y solo si hay algo
    que formatear: un ``{x}`` sin ``!r`` ni ``:`` sigue siendo la expresion
    sola.

    - ``conversion``: ``"r"`` pide la REPRESENTACION (``"hola"`` con sus
      comillas, ``Color.Verde``, ``Punto{x: 1}``); ``""`` el texto de siempre.
    - ``format_spec``: ``[0][ancho][.precision][tipo]``, con ``tipo`` uno de
      ``d x X b o`` (enteros) o ``f`` (flotantes). ``""`` = sin formato.
    """
    value: Expression
    conversion: str = ""
    format_spec: str = ""
    restype: Optional[Type] = None
