"""Decoradores, @impl y traits."""

from __future__ import annotations

from dataclasses import dataclass, field
from compiler.syntax.types_ast import Type
from typing import Dict, List, Optional, TYPE_CHECKING, Union
from .base import ASTNode, Declaration, TypeExpr
from .decl_functions import FunctionDecl

if TYPE_CHECKING:
    from .decl_functions import TypeBound
    from .decl_types import EnumDecl, StructDecl


@dataclass(slots=True)
class DecoratorDecl(Declaration):
    """``@name [ "(" args ")" ] decl``: un decorador sobre una ``fn``, un ``struct`` o un ``enum``.

    ``args`` son los nombres entre paréntesis (``@impl(iterable)`` ->
    ``["iterable"]``). ``@trait`` no produce este nodo sino un ``TraitDecl``.
    """
    name: str
    target: Union[FunctionDecl, "StructDecl", "EnumDecl"]
    args: List[str] = field(default_factory=list)
    visibility: Optional[str] = None
    """Reserva de visibilidad; se aplica a la declaración decorada
    (``target``). Ver ``FunctionDecl.visibility``."""


def undecorated(item: "ASTNode") -> "ASTNode":
    """La declaración bajo un decorador (``@impl(X) struct`` -> el ``struct``), o ``item`` si no está decorado."""
    return item.target if isinstance(item, DecoratorDecl) else item


@dataclass(slots=True)
class ImplDecl(Declaration):
    """``@impl Tipo { fn m(...) ... }``: bloque de métodos con receptor explícito.

    El parser lo aplana en ``FunctionDecl`` con ``specifier="dunder"``; las
    fases siguientes no ven un ``ImplDecl``.
    """
    type_name: str
    methods: List[FunctionDecl] = field(default_factory=list)
    type_params: List[str] = field(default_factory=list)
    """``@impl Vector<T> { ... }``: los parametros del tipo, para que los
    metodos puedan nombrar ``T`` en su firma. Se declaran como tipos opacos
    igual que los del ``struct``, y por el mismo motivo."""
    type_bounds: Dict[str, List["TypeBound"]] = field(default_factory=dict)
    """COTAS de sus parametros de tipo (``<T: Ord + Hash>`` ->
    ``{"T": [Ord, Hash]}``). Solo aparecen los parametros que llevan alguna;
    vacio en un generico sin cotas y en una declaracion corriente."""


@dataclass(slots=True)
class TraitMethod(ASTNode):
    """Un método requerido por un trait: prototipo cuyos parámetros son solo tipos, sin nombre."""
    name: str
    params: List[TypeExpr] = field(default_factory=list)
    return_type: Optional[TypeExpr] = None
    param_restypes: Optional[List[Type]] = None
    return_restype: Optional[Type] = None


@dataclass(slots=True)
class TraitDecl(Declaration):
    """``@trait``: un contrato con nombre, un conjunto de firmas de método.

    Forma struct (``@trait struct { ... } Nombre;``) o suelta
    (``@trait fn __x__(<tipos>) -> T;``, que se llama como su método).
    """
    name: str
    methods: List[TraitMethod] = field(default_factory=list)
    visibility: Optional[str] = None
