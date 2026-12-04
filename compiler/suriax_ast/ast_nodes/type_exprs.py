"""Los tipos ESCRITOS en el fuente (int, Caja<T>, T ptr, T?, fn(A) -> R...)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional
from .base import TypeExpr


# ============================================================================
# tipos (sintacticos, sin resolver)
# ============================================================================

@dataclass(slots=True)
class PrimitiveTypeExpr(TypeExpr):
    name: str  # 'int' | 'float' | 'bool' | 'char' | 'str' | 'void'


@dataclass(slots=True)
class NominalTypeExpr(TypeExpr):
    """Tipo definido por el usuario (struct/enum/``type``), sin resolucion.

    ``name`` puede venir CUALIFICADO con puntos (``dt.int8``) cuando el tipo
    lo publica una libreria importada. El parser solo transporta el nombre
    completo; recorrer los miembros hasta el simbolo es de la Semantica (ver
    ``semantic/type_service.lookup_type_path``).
    """
    name: str
    args: List["TypeExpr"] = field(default_factory=list)
    """ARGUMENTOS DE TIPO de un generico (``Vector<int>``). Vacio en un tipo
    corriente. Se transportan sin resolver: que es cada uno lo decide la
    Semantica, igual que con ``name``."""


@dataclass(slots=True)
class MetaTypeExpr(TypeExpr):
    """El token ``type`` usado como anotacion: el TIPO de un tipo.

    Aparece en las dos posiciones del metatipo: el binding de un
    ``type_decl`` (``const type int8;``) y el retorno de una funcion que
    produce tipos (``fn _block_def(int len) -> type``).
    """


@dataclass(slots=True)
class PointerTypeExpr(TypeExpr):
    """``ptr T`` (solo lectura a traves del puntero) o ``ptr mutable T``
    (permite escribir a traves de el — analogo a const-correctness de C).
    ``mutable`` califica al PUNTERO, no al binding (los bindings usan
    ``var``/``const``)."""
    inner: TypeExpr
    mutable: bool = False


@dataclass(slots=True)
class NullableTypeExpr(TypeExpr):
    inner: TypeExpr


@dataclass(slots=True)
class SelfTypeExpr(TypeExpr):
    """El placeholder ``self`` en una firma de trait: el tipo que hará
    ``@impl``. Se escribe como un tipo nominal de nombre ``self`` (no es
    keyword) y ``typed_ast`` lo resuelve a :data:`include.types_ast.SELF_TYPE`.
    Solo tiene sentido dentro de un prototipo de trait; usarlo en otra posición
    es un error semántico."""


@dataclass(slots=True)
class ErrorTypeExpr(TypeExpr):
    """``error T`` (union "T o error") o ``error`` a secas (solo error).

    Modelo de errores del lenguaje: un binding ``error T`` puede contener un
    valor de tipo ``T`` O un error propagado. ``try``/``catch`` interceptan
    la propagacion; ``throw`` la inicia (ver ``ThrowStmt``/``TryStmt``).
    ``inner`` es ``None`` para ``error`` sin tipo envuelto."""
    inner: Optional[TypeExpr] = None


@dataclass(slots=True)
class FunctionTypeExpr(TypeExpr):
    """``fn(int, str) -> bool``: el TIPO de una funcion usada como valor.

    Reusa la palabra ``fn``: en posicion de tipo la sigue un ``(``, y en una
    declaracion, un nombre (``fn doble(...)``). Esa diferencia de UN token es
    lo que permite distinguirlas sin retroceder.

    Sin flecha el retorno es ``void``, igual que en una declaracion. Los
    sufijos que siguen a la flecha son del RETORNO (``fn(int) -> int?``
    devuelve un ``int?``); una funcion que puede faltar se escribe entre
    parentesis: ``(fn(int) -> int)?``.
    """
    params: List[TypeExpr] = field(default_factory=list)
    ret: Optional[TypeExpr] = None
