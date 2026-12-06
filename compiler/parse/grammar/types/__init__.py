"""``type = base_type { type_suffix }``: las anotaciones de tipo.

::

    base_type   = "int" | "float" | "bool" | "char" | "str" | "void"
                | "type"
                | "fn" "(" [ type { "," type } ] ")" [ "->" type ]
                | "(" type ")"
                | qualified_name
    qualified_name = NAME { "." NAME }        (* NAME = IDENTIFIER | DUNDER *)
    type_suffix = "?" | "ptr" [ "mutable" ]

Los sufijos son postfijos y se aplican de izquierda a derecha: ``char? ptr``
es un puntero a ``char?`` y ``char ptr?`` un puntero que puede faltar.
"""

from __future__ import annotations

from .names import _qualified_name
from .type_params import parse_type_params, _bound, _type_param, parse_type_args
from .function_type import _parse_function_type, _param_type
from .base_type import _PRIMITIVE_TOKENS, parse_type, _parse_base_type, _TYPE_STARTERS, _parse_error_inner

__all__ = ["parse_type", "parse_type_args"]
