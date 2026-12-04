"""``statement`` dispatch + ``var_decl`` + ``type_decl`` + ``expr_stmt``
(EBNF).

::
    statement = var_decl | type_decl | region_stmt | if_stmt | while_stmt
              | match_stmt | return_stmt | break_stmt | continue_stmt
              | move_stmt | free_stmt | expr_stmt
    var_decl  = [ qualifier ] type IDENTIFIER [ "=" expression ] ";"
    type_decl = [ qualifier ] "type" IDENTIFIER [ "=" expression ] ";"
    qualifier = "const" | "var"          -- sin qualifier = 'var' (estilo C)
    expr_stmt = expression ";"

``var_decl`` y ``type_decl`` comparten prefijo (``[qualifier]``) y se
distinguen con UN token: ``type`` tras el qualifier arranca un ``type_decl``
(``const type int8;`` declara el tipo ``int8``, no una variable llamada
``int8``). Ver ``ast_nodes.TypeDecl``.

``mutable`` YA NO es un qualifier de variable (decisión de diseño): quedó
reservado para los tipos puntero (``ptr mutable T``, ver ``types.py``). Un
``mutable int x`` produce un ParseError con la sugerencia de usar ``var``.

Despacho O(1) por diccionario ``TokenType -> handler`` (mismo patron que
``include.t_types.KEYWORDS``), salvo un caso: un ``statement`` que empieza
con ``IDENTIFIER`` es ambiguo entre TRES formas -- ``var_decl`` de tipo
nominal (``Punto p = ...;``), ``ImportBinding`` sin qualifier
(``IO = #import IO;``, ver ``ast_nodes.ImportBinding``) y ``expr_stmt``
(``foo();``, ``i = i + 1;``). Se resuelve con lookahead acotado -- sin
backtracking, ver ARQUITECTURA.md secc. 1 -- que NO consume tokens.
"""

# Este paquete reemplaza al modulo statements.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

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
