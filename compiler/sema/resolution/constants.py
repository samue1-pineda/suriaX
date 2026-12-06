"""Constantes compartidas por la resolución."""

from __future__ import annotations

from compiler.syntax.types_ast import PRIMITIVE_TYPES, Type, TypeKind
from .. import bounds as _bounds
from ..bounds import BoundRef
from ..hooks import HookKind
from ..symbol_table import Symbol, SymbolKind


_BOOL = PRIMITIVE_TYPES["bool"]


_STR = PRIMITIVE_TYPES["str"]


_VOID = PRIMITIVE_TYPES["void"]


_INT = PRIMITIVE_TYPES["int"]


_CHAR = PRIMITIVE_TYPES["char"]


_ERROR = Type(TypeKind.ERROR)  # tipo del binding de un 'catch (e)'


#: Tipos que NUNCA pueden indexarse: no tienen dónde declarar '__index__'.
_NO_INDEXABLES = frozenset({
    TypeKind.VOID, TypeKind.BOOL, TypeKind.INT, TypeKind.FLOAT,
    TypeKind.CHAR, TypeKind.STR, TypeKind.META, TypeKind.BYTE,
    TypeKind.FUNCTION,
})


#: lo que no se puede NEGAR con '-' (un 'byte' tiene su propio mensaje)
_NOT_NEGATABLE = frozenset({
    TypeKind.FUNCTION, TypeKind.STR, TypeKind.CHAR, TypeKind.BOOL,
    TypeKind.POINTER,
})


#: operadores que producen bool sin importar los operandos
_BOOL_OPS = frozenset({"==", "!=", "<", "<=", ">", ">=", "and", "or"})


#: operadores de bits entre 'int' (y, los tres que no desbordan, entre 'byte')
_BITS = frozenset({"&", "|", "^", "<<", ">>"})


_BYTE_BITS = frozenset({"&", "|", "^"})


#: pares (origen, destino) de 'cast<T>(x)' nativos entre primitivos; la
#: identidad se acepta antes de consultar la tabla
_NATIVE_CASTS = frozenset({
    (TypeKind.INT, TypeKind.FLOAT), (TypeKind.FLOAT, TypeKind.INT),
    (TypeKind.INT, TypeKind.CHAR), (TypeKind.CHAR, TypeKind.INT),
    (TypeKind.BOOL, TypeKind.INT),
    # 'int' -> 'byte' trunca (módulo 256)
    (TypeKind.INT, TypeKind.BYTE), (TypeKind.BYTE, TypeKind.INT),
    (TypeKind.BYTE, TypeKind.STR),
    # primitivo -> 'str' es total y sin pérdida; la vuelta puede fallar y no es nativa
    (TypeKind.INT, TypeKind.STR), (TypeKind.FLOAT, TypeKind.STR),
    (TypeKind.BOOL, TypeKind.STR), (TypeKind.CHAR, TypeKind.STR),
})


#: cuánto se ve cada reserva de visibilidad (sin token = público)
_VISIBILITY_RANK = {"internal": 0, "private": 1, "public": 2, None: 2}


_VISIBILITY_TEXT = {"internal": "'internal' (solo su archivo)",
                    "private": "'private' (solo su paquete)"}


#: primitivas genéricas sin cuerpo que copian su ``T`` celda a celda
_COPYING_PRIMITIVES = {
    "__copy__": "'__copy__' copia celda a celda (para mover, 'mem.move')",
}


#: hook sintético del 'len' de 'str': viaja al HIR como cualquier '__len__'
_STR_LEN = Symbol(name="__len__", kind=SymbolKind.HOOK, ln=0, col=0,
                     type=_INT, hook_kind=HookKind.LEN, hook_owner="str")


#: los conceptos nativos como cota resuelta
_EQ = BoundRef(_bounds.CONCEPT, "Eq")


_ORD = BoundRef(_bounds.CONCEPT, "Ord")


_HASH = BoundRef(_bounds.CONCEPT, "Hash")


_PRINT = BoundRef(_bounds.CONCEPT, "Print")


#: cómo piden la longitud otros lenguajes; la pista es 'len(s)'
_LENGTH_NAMES = frozenset({"len", "length", "size", "count"})


#: los primitivos que cumplen 'Print'
_PRINTABLE_PRIMITIVES = frozenset({
    TypeKind.INT, TypeKind.FLOAT, TypeKind.BOOL, TypeKind.CHAR, TypeKind.STR,
    TypeKind.BYTE,
})


#: lo que devuelve '_call_on_bounded_param' cuando ninguna cota lo promete
_NOT_BOUND = object()


#: origen de un argumento de tipo que dio el receptor ('v.sort()' sobre 'Vector<P>')
_FROM_RECEIVER = "receptor"


#: la lista por instancia de 'check_copies' que una cota hace innecesaria
_CONCEPT_OF_LIST = {"ordenes": _ORD, "hashes": _HASH}


#: la regla de la deducción, tal como la cita AST007
_DEDUCTION_RULE = (
    "Un argumento de tipo se deduce de un argumento cuyo parametro es 'T', "
    "'T ptr', 'T?', 'Nombre<..T..>' o 'fn(..T..) -> R', con el tipo identico "
    "(sin conversiones); no de un 'null' ni del retorno")


#: parámetro que la llamada no comparó con un argumento: no se sabe si es de tipo función
_UNKNOWN_PARAM = object()
