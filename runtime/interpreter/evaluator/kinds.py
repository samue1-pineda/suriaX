"""Constantes: los tipos y símbolos del esquema del HIR tal como los lee el intérprete."""

from __future__ import annotations



#: los primitivos que 'print(x)' escribe sin hook (el dueño de su HookRef)
_PRINTABLE_PRIMITIVES = frozenset({"int", "float", "bool", "char", "str", "byte"})


def _void_kind_value() -> int:
    """El valor de ``TypeKind.VOID``, leído del esquema (no cableado)."""
    from compiler.hir.stubs import load_hir_pb2
    return load_hir_pb2().TypeKind.Value("VOID")


#: se resuelven una vez por proceso: el enum del esquema no cambia en caliente.
_VOID_KIND = None


_POINTER_KIND = None


_NOMINAL_KIND = None


_ERROR_KIND = None


#: (ERROR, NULLABLE, NOMINAL), para escribir un valor con su tipo
_KINDS_TEXT = None


#: el prefijo de la ruta PUBLICA de una libreria de la stdlib
#: (``Module.source_file``), el mismo que escribe el linker
_STDLIB_PREFIX = "<stdlib>/"


# TypeKind del esquema (valores estables del .proto; ver hir.proto)
_TK_BOOL = 2


_TK_INT = 3


_TK_FLOAT = 4


_TK_CHAR = 5


_TK_STR = 6


_TK_BYTE = 12   # 'byte': un int de Python en 0..255


_TK_NOMINAL = 9   # espejo de TypeKind.NOMINAL en el esquema del HIR


_TK_POINTER = 7


_TK_NULLABLE = 8


_TK_META = 10


_TK_FUNCTION = 13  # 'fn(A) -> R': args = parametros, inner = retorno


_TK_ERROR = 11     # 'error T': transparente en la ruta de exito


_SK_ENUM = 3      # espejo de SymbolKind.ENUM
