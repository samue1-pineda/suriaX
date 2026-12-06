"""Las sentencias de un bloque: el despacho, ``var_decl``, ``type_decl`` y ``expr_stmt``.

::
    statement = var_decl | type_decl | if_stmt | while_stmt
              | match_stmt | return_stmt | break_stmt | continue_stmt
              | move_stmt | free_stmt | expr_stmt
    var_decl  = [ qualifier ] type IDENTIFIER [ "=" expression ] ";"
    type_decl = [ qualifier ] "type" IDENTIFIER [ "=" expression ] ";"
    qualifier = "const" | "var"          -- sin qualifier = 'var' (estilo C)
    expr_stmt = expression ";"

Una sentencia que empieza con un nombre puede ser ``var_decl``,
``ImportBinding`` o ``expr_stmt``; lo decide un lookahead acotado que no
consume tokens.
"""

from __future__ import annotations

from .lookahead import _TYPE_ONLY_STARTS, _parenthesized_type_ahead, _looks_like_typed_decl, _is_name
from .container_decl import _container_after_element, _container_declaration, _instantiate, _constructor_call, _type_text
from .var_decl import parse_var_decl
from .type_decl import parse_type_decl
from .import_binding import _looks_like_import_binding, _parse_import_binding
from .misuse import _parse_mutable_misuse, _parse_visibility_misuse, _parse_specifier_misuse, _parse_ptr_prefix_misuse
from .expr_stmt import _STEP_OPS, parse_expr_stmt
from .special import _with, _fn_statement, _paren_statement
from .dispatch import parse_statement, _dispatch_statement, _STATEMENT_DISPATCH

__all__ = ["parse_statement", "parse_var_decl", "parse_type_decl", "parse_expr_stmt"]
