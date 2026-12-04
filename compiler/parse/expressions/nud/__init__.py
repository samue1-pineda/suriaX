"""Handlers de la posicion PREFIJO de una expresion.

Implementa la cadena estructural completa
``unary -> postfix -> primary`` de ``docs/source/reference/grammar.ebnf``. Estos niveles NO se resuelven por binding power (a diferencia de
los operadores binarios de ``precedence.py``): el EBNF los define como
niveles fijos anidados a la derecha, asi que se implementan como funciones
que se llaman entre si.

``PRIMARY_HANDLERS`` es la tabla de despacho ``TokenType -> constructor``
para la regla ``primary``: agregar una forma primaria nueva es agregar una
entrada aqui, sin tocar ``parse_unary``/``parse_postfix``.
"""

# Este paquete reemplaza al modulo nud.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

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
