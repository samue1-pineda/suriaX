"""Nombres, llamadas, índices y acceso a miembros."""

from __future__ import annotations

from dataclasses import dataclass, field
from compiler.syntax.types_ast import Type
from typing import Any, List, Optional
from .base import Expression, TypeExpr


@dataclass(slots=True)
class Identifier(Expression):
    name: str
    restype: Optional[Type] = None
    type_args: List[TypeExpr] = field(default_factory=list)
    """Los ARGUMENTOS DE TIPO escritos tras el nombre de un enum GENERICO
    cuando nombra una variante: ``Res<int, str>.Ok(5)`` (el ``obj`` del
    acceso es ``Res`` con ``[int, str]``). Vacio en cualquier otro uso."""


@dataclass(slots=True)
class Call(Expression):
    callee: Expression
    args: List[Expression] = field(default_factory=list)
    type_args: List[TypeExpr] = field(default_factory=list)
    """ARGUMENTOS DE TIPO escritos en la llamada: ``make<int>(4)`` -> el
    ``TypeExpr`` de ``int``. Vacio en una llamada corriente y tambien cuando
    el generico se resuelve por los argumentos (``primero(1)``): esto es lo
    que se ESCRIBIO, no lo que se dedujo."""
    restype: Optional[Type] = None
    valor_constante: Optional[int] = None
    """La llamada se RESOLVIO a un entero en compilacion (``min(dt.int8)`` ->
    ``-128``). Solo lo usan ``min``/``max``, cuyo resultado es el rango que el
    tipo declara con ``__min__``/``__max__`` — un dato que ya se conoce al
    compilar. El emisor pone un literal en vez de la llamada, asi que ningun
    consumidor del HIR se entera de que hubo una llamada."""
    hook: Optional[Any] = None
    temp_drop: Optional[Any] = None
    temp_by_type: bool = False
    """``Symbol`` del ``__free__`` que destruye el resultado de esta expresion
    al terminar la sentencia, cuando el valor producido NO queda en manos de
    nadie (un temporal). ``None`` si lo recibe un binding, un ``return`` o una
    asignacion — en ese caso su nuevo dueno se encarga."""
    """Anotado en sitio por la Semantica (mismo patron que ``restype``):
    ``Symbol`` del hook de tipo al que despacha la llamada cuando el callee
    es un hook invocable por convencion (``print(x)`` -> ``__print__`` del
    tipo de ``x``, ``len(x)`` -> ``__len__``). ``None`` si es una llamada
    normal. Ver ``semantic/hooks/``."""
    ambiguity_hint: str = ""
    """La llamada se leyo como GENERICA en un sitio donde tambien eran dos
    comparaciones: ``dos(a < b, c > (d))`` es ``a<b, c>(d)``. La lectura
    generica se mantiene (decision del mantenedor); el parser deja aqui la
    explicacion con la sugerencia de parentesis, y la Semantica la pega al
    primer error que salga de esta llamada. Vacio en cualquier otra."""


@dataclass(slots=True)
class Index(Expression):
    obj: Expression
    index: Expression
    restype: Optional[Type] = None


@dataclass(slots=True)
class MemberAccess(Expression):
    obj: Expression
    member: str
    restype: Optional[Type] = None
    type_args: List[TypeExpr] = field(default_factory=list)
    """Como :attr:`Identifier.type_args`, para un enum generico de una
    libreria: ``lib.Res<int, str>.Ok(5)``."""
    nombre_de_item: Optional[str] = None
    """``TType.PLUS.name`` -> ``"PLUS"``, resuelto al COMPILAR.

    El nombre de un item de enum se conoce sin ejecutar nada, asi que el
    emisor pone la cadena y ningun consumidor del HIR se entera de que hubo
    un acceso a miembro. Es el mismo trato que reciben ``min``/``max`` sobre
    un tipo de libreria (ver ``Call.valor_constante``). ``None`` en cualquier
    otro acceso."""


    azucar: str = ""
    """De qué AZÚCAR salió este nodo (``"'+=': ..."``, ``"with: ..."``), o
    ``""`` si se escribió tal cual. No viaja al HIR: lo lee la vista
    ``--emit-stage desugar``."""
