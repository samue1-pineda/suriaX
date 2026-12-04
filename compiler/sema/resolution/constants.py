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


# operadores que producen bool sin importar los operandos
_BOOL_OPS = frozenset({"==", "!=", "<", "<=", ">", ">=", "and", "or"})


#: operadores de BITS: entre 'int' (y los tres que no desbordan, entre 'byte')
_BITS = frozenset({"&", "|", "^", "<<", ">>"})


_BYTE_BITS = frozenset({"&", "|", "^"})


# pares (origen, destino) de 'cast<T>(x)' NATIVOS entre primitivos. Tabla
# O(1) construida una vez (mismo patron que KEYWORDS del lexer). La
# identidad T->T no esta aqui: se acepta antes de consultar la tabla.
_NATIVE_CASTS = frozenset({
    (TypeKind.INT, TypeKind.FLOAT), (TypeKind.FLOAT, TypeKind.INT),
    (TypeKind.INT, TypeKind.CHAR), (TypeKind.CHAR, TypeKind.INT),
    (TypeKind.BOOL, TypeKind.INT),
    # 'byte': de 'int' TRUNCA (modulo 256, como 'cast<dt.int8>'); a 'int' es
    # exacto
    (TypeKind.INT, TypeKind.BYTE), (TypeKind.BYTE, TypeKind.INT),
    (TypeKind.BYTE, TypeKind.STR),
    # cualquier primitivo -> 'str': total y SIN perdida, la unica conversion de
    # la que eso se puede decir. La sabia hacer el interpolador de f-strings y
    # no habia forma de pedirla: sin ella, imprimir algo que no fuera ya una
    # cadena obligaba a envolverlo en un f-string. La vuelta ('str' -> int) NO
    # es nativa: puede fallar, y una conversion que falla necesita decir como.
    (TypeKind.INT, TypeKind.STR), (TypeKind.FLOAT, TypeKind.STR),
    (TypeKind.BOOL, TypeKind.STR), (TypeKind.CHAR, TypeKind.STR),
})


#: cuanto se ve cada reserva de visibilidad (sin token = publico)
_VISIBILITY_RANK = {"internal": 0, "private": 1, "public": 2, None: 2}


_VISIBILITY_TEXT = {"internal": "'internal' (solo su archivo)",
                    "private": "'private' (solo su paquete)"}


#: primitivas GENÉRICAS de las librerías (prototipos, sin cuerpo que mirar)
#: que COPIAN su ``T``. ``mem.copy`` copia celda a celda: con un ``T`` que
#: tiene destructor, cada celda quedaría con dos dueños.
_COPYING_PRIMITIVES = {
    "__copy__": "'__copy__' copia celda a celda (para mover, 'mem.move')",
}


#: hook SINTETICO del 'len' nativo de 'str'. No lo declara nadie: existe para
#: que la llamada viaje al HIR por el MISMO camino que cualquier otro
#: '__len__' (una HookRef con dueño), en vez de que el consumidor tenga que
#: reconocer el NOMBRE 'len' en runtime. El dueño 'str' es lo que la marca.
_STR_LEN = Symbol(name="__len__", kind=SymbolKind.HOOK, ln=0, col=0,
                     type=_INT, hook_kind=HookKind.LEN, hook_owner="str")


#: los conceptos nativos como cota resuelta (ver 'bounds')
_EQ = BoundRef(_bounds.CONCEPT, "Eq")


_ORD = BoundRef(_bounds.CONCEPT, "Ord")


_HASH = BoundRef(_bounds.CONCEPT, "Hash")


_PRINT = BoundRef(_bounds.CONCEPT, "Print")


#: los primitivos que cumplen 'Print': dentro de un generico, 'print(x)' los
#: escribe como los escribe un f-string (sin salto de linea)
#: los nombres con que otros lenguajes piden la longitud ('s.len()' en Rust,
#: 's.length' en JS, 's.size()' en C++): la pista es 'len(s)'
_LENGTH_NAMES = frozenset({"len", "length", "size", "count"})


_PRINTABLE_PRIMITIVES = frozenset({
    TypeKind.INT, TypeKind.FLOAT, TypeKind.BOOL, TypeKind.CHAR, TypeKind.STR,
    TypeKind.BYTE,
})


#: lo que devuelve '_call_on_bounded_param' cuando ninguna cota lo promete
_NOT_BOUND = object()


#: origen de un argumento de tipo que no se dedujo: lo dio el receptor
#: ('v.sort()' sobre un 'Vector<P>')
_FROM_RECEIVER = "receptor"


#: la lista por instancia de 'check_copies' que una cota hace innecesaria
_CONCEPT_OF_LIST = {"ordenes": _ORD, "hashes": _HASH}


#: la regla de la deduccion, tal como la cita AST007
_DEDUCTION_RULE = (
    "Un argumento de tipo se deduce de un argumento cuyo parametro es 'T', "
    "'T ptr', 'T?', 'Nombre<..T..>' o 'fn(..T..) -> R', con el tipo identico "
    "(sin conversiones); no de un 'null' ni del retorno")


#: parametro que la llamada nunca llego a comparar con un argumento (una
#: variante, un hook, un 'print'): no se sabe si es de tipo funcion
_UNKNOWN_PARAM = object()
