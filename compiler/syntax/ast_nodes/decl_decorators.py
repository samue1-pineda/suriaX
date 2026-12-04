"""Decoradores, @impl y traits."""

from __future__ import annotations

from dataclasses import dataclass, field
from compiler.syntax.types_ast import Type
from typing import Dict, List, Optional, Union
from .base import ASTNode, Declaration, TypeExpr
from .decl_functions import FunctionDecl


@dataclass(slots=True)
class DecoratorDecl(Declaration):
    """``@name [ "(" args ")" ] decl`` -- decorador GENERALIZADO.

    ``target`` es la declaración decorada: una función (``@inline fn``), un
    ``struct`` (``@impl(iterable) struct``) o un ``enum``. ``args`` son los
    nombres entre paréntesis (``@impl(iterable)`` -> ``["iterable"]``); vacío
    para un decorador sin argumentos. El parser solo transporta el hecho; qué
    hace cada decorador es de la Semántica (``@impl`` verifica conformidad de
    trait, ver ``TraitDecl``). ``@trait`` NO produce un ``DecoratorDecl``: tiene
    cuerpo propio y produce un :class:`TraitDecl`."""
    name: str
    target: Union[FunctionDecl, "StructDecl", "EnumDecl"]
    args: List[str] = field(default_factory=list)
    visibility: Optional[str] = None
    """Reserva de visibilidad; se aplica a la declaración decorada
    (``target``). Ver ``FunctionDecl.visibility``."""


def undecorated(item: "ASTNode") -> "ASTNode":
    """La declaracion que hay debajo de un decorador (``@impl(X) struct`` ->
    el ``struct``), o ``item`` tal cual si no esta decorado. Es la forma
    comun de recorrer los items de un programa sin preguntar por el decorador
    en cada fase."""
    return item.target if isinstance(item, DecoratorDecl) else item


@dataclass(slots=True)
class ImplDecl(Declaration):
    """``@impl Tipo { fn m(...) ... }`` -- bloque de MÉTODOS de ``Tipo``.

    Azúcar de agrupación: cada ``fn`` del bloque es un método con RECEPTOR
    EXPLÍCITO (primer parámetro ``Tipo ptr [mutable] self``), registrado como
    un ``dunder`` de nombre LLANO (``(Tipo, "push")``) para despacharse como
    ``x.push(...)``. El parser lo APLANA en sus ``methods`` (cada uno un
    ``FunctionDecl`` con ``specifier="dunder"`` y ``dunder=name``): las fases
    posteriores nunca ven un ``ImplDecl``, solo los métodos ya marcados."""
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
    """Un método REQUERIDO por un trait: un prototipo (sin cuerpo) cuyos
    parámetros son solo TIPOS (sin nombre). ``self`` en un tipo representa el
    tipo que implementará el trait (:class:`SelfTypeExpr`)."""
    name: str
    params: List[TypeExpr] = field(default_factory=list)
    return_type: Optional[TypeExpr] = None
    param_restypes: Optional[List[Type]] = None
    return_restype: Optional[Type] = None


@dataclass(slots=True)
class TraitDecl(Declaration):
    """``@trait`` -> contrato con nombre = conjunto de firmas de método dunder.

    Dos formas (ambas producen este nodo):

     - **struct**: ``@trait [vis] struct { <trait_method>... } Nombre;`` --
       agrupa varios métodos bajo ``Nombre``.
     - **suelta**: ``@trait [vis] [dunder] fn __x__(<tipos>) -> T;`` -- un
       trait de UN método, cuyo nombre ES el del método (``__x__``).

    Un tipo declara que lo cumple con ``@impl(Nombre) struct { ... } T;``; la
    Semántica (``semantic/traits.py``) verifica que ``T`` provea cada método
    con la firma exacta (``self`` -> ``T``)."""
    name: str
    methods: List[TraitMethod] = field(default_factory=list)
    visibility: Optional[str] = None
