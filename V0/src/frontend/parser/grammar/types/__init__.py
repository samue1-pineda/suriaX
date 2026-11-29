"""``type = base_type { type_suffix }`` (EBNF).

::

    base_type   = "int" | "float" | "bool" | "char" | "str" | "void"
                | "type"
                | "fn" "(" [ type { "," type } ] ")" [ "->" type ]
                | "(" type ")"
                | qualified_name
    qualified_name = NAME { "." NAME }        (* NAME = IDENTIFIER | DUNDER *)
    type_suffix = "?" | "ptr" [ "mutable" ]

``ptr`` es un sufijo POSTFIJO (decision de usuario): ``char ptr`` es "puntero
a char" (``char *text`` en C), no ``ptr char``. La forma prefija ya no se
acepta -- ``_parse_base_type`` la reporta con una migracion dirigida.

Los sufijos se aplican de IZQUIERDA A DERECHA, asi que el orden desambigua
lo que en prefijo no se podia escribir:

    char ptr        ->  puntero a char
    char ptr mutable->  puntero a char, escribible a traves de el
    char ptr?       ->  puntero NULLABLE a char        (ptr, luego ?)
    char? ptr       ->  puntero a (char nullable)      (?, luego ptr)
    char ptr ptr    ->  puntero a puntero a char

``ptr T`` es de solo lectura A TRAVES del puntero; ``ptr mutable`` permite
escribir a traves de el (const-correctness estilo C). La mutabilidad del
BINDING es aparte (``var``/``const``, ver statements.py).

``type`` como base_type es el METATIPO (el tipo de un tipo): habilita
``fn _block_def(int len) -> type``. La DECLARACION de un tipo opaco
(``const type int8;``) la parsea ``statements.parse_type_decl``.

``qualified_name`` con puntos (``dt.int8``) referencia un tipo publicado por
una libreria importada: las librerias declaran tipos no nativos
(``int8``/``float16``...) y el consumidor los usa como cualquier otro tipo.
Aqui solo se transporta el nombre completo; recorrer los miembros hasta el
simbolo es de la Semantica (``semantic/type_service.lookup_type_path``).
"""

# Este paquete reemplaza al modulo types.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .names import _qualified_name
from .type_params import parse_type_params, _bound, _type_param, parse_type_args
from .function_type import _parse_function_type, _param_type
from .base_type import _PRIMITIVE_TOKENS, parse_type, _parse_base_type, _TYPE_STARTERS, _parse_error_inner

__all__ = ["parse_type", "parse_type_args"]
