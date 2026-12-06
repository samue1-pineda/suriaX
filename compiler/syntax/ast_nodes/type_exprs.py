"""Los tipos ESCRITOS en el fuente (int, Caja<T>, T ptr, T?, fn(A) -> R...)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional
from .base import TypeExpr


@dataclass(slots=True)
class PrimitiveTypeExpr(TypeExpr):
    name: str  # 'int' | 'float' | 'bool' | 'char' | 'str' | 'void'


@dataclass(slots=True)
class NominalTypeExpr(TypeExpr):
    """Tipo definido por el usuario (struct/enum/``type``), sin resolver; ``name`` puede ir cualificado (``dt.int8``)."""
    name: str
    args: List["TypeExpr"] = field(default_factory=list)
    """ARGUMENTOS DE TIPO de un generico (``Vector<int>``). Vacio en un tipo
    corriente. Se transportan sin resolver: que es cada uno lo decide la
    Semantica, igual que con ``name``."""


@dataclass(slots=True)
class MetaTypeExpr(TypeExpr):
    """El token ``type`` como anotación: el metatipo (``const type int8;``, ``fn f() -> type``)."""


@dataclass(slots=True)
class PointerTypeExpr(TypeExpr):
    """``ptr T`` (solo lectura a través del puntero) o ``ptr mutable T``; ``mutable`` califica al puntero, no al binding."""
    inner: TypeExpr
    mutable: bool = False


@dataclass(slots=True)
class NullableTypeExpr(TypeExpr):
    inner: TypeExpr


@dataclass(slots=True)
class SelfTypeExpr(TypeExpr):
    """El placeholder ``self`` de una firma de trait (un nominal llamado ``self``, no un keyword)."""


@dataclass(slots=True)
class ErrorTypeExpr(TypeExpr):
    """``error T`` (un ``T`` o un error propagado) o ``error`` a secas (``inner`` ``None``)."""
    inner: Optional[TypeExpr] = None


@dataclass(slots=True)
class FunctionTypeExpr(TypeExpr):
    """``fn(int, str) -> bool``: el tipo de una función usada como valor.

    Sin flecha el retorno es ``void``; los sufijos tras la flecha son del
    retorno, así que una función que puede faltar es ``(fn(int) -> int)?``.
    """
    params: List[TypeExpr] = field(default_factory=list)
    ret: Optional[TypeExpr] = None
