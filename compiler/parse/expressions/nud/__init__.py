"""La posición prefija de una expresión: la cadena ``unary -> postfix -> primary``, por funciones anidadas."""

from __future__ import annotations

from .unary import _UNARY_OPS, parse_unary
from .generics import _generic_type_args, _VALUE_END, _generic_without_call, _comparison_reading
from .struct_literal import _struct_literal, _struct_literals_allowed
from .calls import _parse_call_args, _parse_arg_list
from .postfix import parse_postfix
from .literals import _lit_int, _lit_float, _lit_char, _lit_true, _lit_false, _lit_null, _lit_string
from .fstrings import _parse_interp, _shift_tokens, split_format_spec, FORMAT_SPEC, formato_valido
from .keywords import _sizeof, _move, _cast
from .lambda_expr import _lambda
from .names import _receiver_member, _identifier, _grouping
from .primary import parse_primary, PRIMARY_HANDLERS

__all__ = ["parse_unary", "parse_postfix", "parse_primary", "PRIMARY_HANDLERS"]
