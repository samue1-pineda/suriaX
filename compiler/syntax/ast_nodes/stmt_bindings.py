"""Sentencias que declaran: bloques, variables, tipos e imports ligados."""

from __future__ import annotations

from dataclasses import dataclass, field
from compiler.syntax.types_ast import Type
from typing import Dict, List, Optional, TYPE_CHECKING, Union
from .base import Expression, Statement, TypeExpr
from .drops import Drop

if TYPE_CHECKING:
    from .decl_functions import TypeBound
    from .directives import FromDirective, ImportDirective


@dataclass(slots=True)
class Block(Statement):
    statements: List[Statement] = field(default_factory=list)
    drops: List[Drop] = field(default_factory=list)
    """Destrucciones al cerrar el bloque, en orden INVERSO al de declaracion
    (lo ultimo que nace es lo primero que muere). Las anota la Semantica."""
    azucar: str = ""
    """De qué AZÚCAR salió este nodo (``"'+=': ..."``, ``"with: ..."``), o
    ``""`` si se escribió tal cual. No viaja al HIR: lo lee la vista
    ``--emit-stage desugar``."""


@dataclass(slots=True)
class VarDecl(Statement):
    qualifier: Optional[str]  # 'const' | 'var' | None (None equivale a 'var', estilo C)
    type: TypeExpr
    name: str
    value: Optional[Expression] = None
    restype: Optional[Type] = None
    visibility: Optional[str] = None
    """Reserva de visibilidad; solo aplica a un binding de NIVEL SUPERIOR
    (ver ``FunctionDecl.visibility``). En una variable local queda ``None``."""
    inferido: bool = False
    """Lo declaro el parser para un ``with`` SIN nombre (``with (guardian())``):
    no hay nombre que anotar, asi que su tipo es el de su valor. Es el unico
    binding del lenguaje sin tipo escrito, y no se puede escribir a mano."""
    capacity: Optional[Expression] = None
    """Capacidad ESCRITA de un contenedor: la ``n`` de ``int vec.Vector v[n];``.

    La declaracion con corchetes es AZUCAR — el parser la convierte en el
    ``var`` y la llamada al constructor que ya existian—, pero la capacidad se
    conserva aqui para que la Semantica pueda avisar cuando un ``push`` se
    salga de lo reservado sin esperar a la ejecucion. Es informativa: ninguna
    fase la necesita para producir codigo."""


    azucar: str = ""
    """De qué AZÚCAR salió este nodo (``"'+=': ..."``, ``"with: ..."``), o
    ``""`` si se escribió tal cual. No viaja al HIR: lo lee la vista
    ``--emit-stage desugar``."""


@dataclass(slots=True)
class TypeDecl(Statement):
    """``[qualifier] "type" IDENTIFIER [ "=" expression ] ";"``: un tipo nominal opaco.

    Un tipo con nombre y sin representación escrita (``const type int8;``);
    ``value`` lo calcula con una función que devuelve ``type``. El nombre va
    al namespace de tipos.
    """
    qualifier: Optional[str]  # 'const' | 'var' | None (None equivale a 'var')
    name: str
    value: Optional[Expression] = None
    restype: Optional[Type] = None
    """Siempre :data:`include.types_ast.META_TYPE` — el tipo del BINDING
    (``int8`` es un valor de tipo ``type``), no el tipo que declara."""
    visibility: Optional[str] = None
    """Reserva de visibilidad de nivel superior (ver ``FunctionDecl.visibility``)."""
    type_params: List[str] = field(default_factory=list)
    """PARAMETROS DE TIPO del generico: ``const type Caja<T>;`` -> ``["T"]``.
    Van con el NOMBRE, al final, que es donde el lenguaje pone siempre lo que
    identifica una declaracion. Vacio en un tipo corriente."""
    type_bounds: Dict[str, List["TypeBound"]] = field(default_factory=dict)
    """COTAS de sus parametros de tipo (``<T: Ord + Hash>`` ->
    ``{"T": [Ord, Hash]}``). Solo aparecen los parametros que llevan alguna;
    vacio en un generico sin cotas y en una declaracion corriente."""


@dataclass(slots=True)
class ImportBinding(Statement):
    """``[qualifier] IDENTIFIER "=" ( import_dir | from_dir )``: ``const IO = #import IO;``, sin tipo escrito."""
    qualifier: Optional[str]  # 'const' | 'mutable' | None
    name: str
    source: Union["ImportDirective", "FromDirective"]
    visibility: Optional[str] = None
    """Reserva de visibilidad de nivel superior (ver ``FunctionDecl.visibility``).
    El ``#import``/``#from`` en si es una directiva (sin visibilidad); lo que
    puede llevarla es el BINDING que le da nombre local."""
