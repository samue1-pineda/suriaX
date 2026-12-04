"""Funciones: parámetros, cotas y la declaración."""

from __future__ import annotations

from dataclasses import dataclass, field
from compiler.syntax.types_ast import Type
from typing import Dict, List, Optional
from .base import ASTNode, Declaration, TypeExpr
from .stmt_bindings import Block


# ============================================================================
# declaraciones (top-level)
# ============================================================================

@dataclass(slots=True)
class Parameter(ASTNode):
    type: TypeExpr
    name: str
    restype: Optional[Type] = None


@dataclass(slots=True)
class TypeBound(ASTNode):
    """Una COTA de un parametro de tipo: el ``Ord`` de ``<T: Ord + Hash>``.

    ``name`` es lo escrito: un trait del usuario o un concepto nativo
    (``Eq``, ``Ord``, ``Hash``, ``Print``). Que nombra lo decide la Semantica
    (``semantic/bounds.py``); el parser solo transporta el nombre y su
    posicion, para que el diagnostico de una cota desconocida senale donde se
    escribio."""
    name: str


@dataclass(slots=True)
class FunctionDecl(Declaration):
    name: str
    params: List[Parameter]
    return_type: TypeExpr
    body: Optional[Block]
    """``None`` para un PROTOTIPO (``fn put_char(char c) -> void;``): la firma
    se declara pero la implementacion la aporta el backend / ``#extern``. Las
    pasadas que recorren el cuerpo (``scope_resolver``, ``memory_check``) lo
    saltan cuando es ``None``; la firma (params/retorno) se valida igual."""
    return_restype: Optional[Type] = None
    type_params: List[str] = field(default_factory=list)
    """PARAMETROS DE TIPO del generico: ``fn make<T>(int n) -> T ptr;`` ->
    ``["T"]``. Van tras el NOMBRE, igual que en un ``struct``/``type``: el
    lenguaje pone siempre junto al nombre lo que identifica la declaracion.
    Vacio en una funcion corriente."""
    type_bounds: Dict[str, List["TypeBound"]] = field(default_factory=dict)
    """COTAS de sus parametros de tipo (``<T: Ord + Hash>`` ->
    ``{"T": [Ord, Hash]}``). Solo aparecen los parametros que llevan alguna;
    vacio en un generico sin cotas y en una declaracion corriente."""
    impl_type_params: List[str] = field(default_factory=list)
    """Los parametros del ``@impl Vector<T>`` de un METODO (el parser aplana el
    bloque en sus metodos). Van aparte de ``type_params`` para no cambiar la
    firma que ve la Semantica; el HIR los emite juntos en
    ``FunctionDecl.type_params``, que es lo que necesita un backend para
    saber que ``T`` es un parametro y no un tipo desconocido."""
    impl_type_bounds: Dict[str, List["TypeBound"]] = field(default_factory=dict)
    """Las COTAS del ``@impl Vector<T: Ord>`` de un METODO, aparte de las
    propias por la misma razon que ``impl_type_params``."""
    dunder: Optional[str] = None
    """Nombre "dunder" SIN guiones (p. ej. ``"free"`` para ``fn __free__``)
    cuando ``name`` vino de un token ``DUNDER``; ``None`` para una funcion con
    nombre corriente. Puramente estructural: la FORMA ``__x__`` ya NO implica
    que sea un hook -- eso lo decide ``specifier`` (ver abajo)."""
    specifier: Optional[str] = None
    """Especificador explicito de metodo especial (el compilador ya NO adivina
    por la forma del nombre):

     - ``"hook"``: ``hook fn __free__(...)``. Debe ser uno del set FIJO
       reconocido por el compilador (``semantic/hooks/::HOOK_SPECS``:
       free/make/sizeof/print/len/cast), con firma validada, y participa del
       despacho automatico (``free x;`` -> ``__free__``).
     - ``"dunder"``: ``dunder fn __xxx__(...)``. Metodo especial LIBRE del
       usuario: cualquier nombre ``__x__``. Se registra como funcion normal;
       el compilador NO le exige firma ni lo despacha por convencion.
     - ``None``: ``fn ...`` corriente. Incluso si el nombre tiene forma
       ``__x__`` es solo una funcion normal (el usuario puede usar ``__`` sin
       colisionar con el sistema de hooks)."""
    visibility: Optional[str] = None
    """``"public"`` | ``"private"`` | ``"internal"`` | ``None`` (== publico).
    Reserva de visibilidad (prefijo opcional). ``public`` = usable al importar
    el archivo/libreria; ``private`` = solo entre archivos del MISMO paquete;
    ``internal`` = exclusivo de ESTE archivo. El parser solo transporta el
    hecho; el enforcement es de la Semantica + ``linker_p``."""
