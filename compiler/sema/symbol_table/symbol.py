"""Un símbolo: lo que la Semántica sabe de un nombre."""

from __future__ import annotations

from dataclasses import dataclass
from compiler.syntax.types_ast import Type
from typing import Dict, Optional, Tuple
from ..hooks import HookKind
from .kinds import SymbolKind


@dataclass(slots=True)
class Symbol:
    """Lo que la Semántica sabe de un nombre; los campos se llenan según ``kind``."""

    name: str
    kind: SymbolKind
    ln: int
    col: int
    type: Optional[Type] = None
    mutable: bool = False
    visibility: Optional[str] = None
    """Reserva de visibilidad del simbolo: ``"public"`` (o ``None``, el
    default) / ``"private"`` (mismo paquete) / ``"internal"`` (mismo archivo).
    La usa el enforcement en ``linker_p`` + ``collect.define_import`` para
    filtrar que se expone a cada consumidor."""
    moved_at: Optional[int] = None
    # solo en kind HOOK
    hook_kind: Optional[HookKind] = None
    hook_owner: Optional[str] = None
    # nombre completo ('__gravity__') solo en HookKind.EXTENDED: su identidad
    # no cabe en el enum
    hook_name: Optional[str] = None
    # extensión que declaró el hook ('physics'); None en el vocabulario fijo
    hook_module: Optional[str] = None
    # HOOK __min__/__max__: el literal que devuelve su cuerpo, leído en
    # compilación; es el único dato de un cuerpo que mira el frontend
    const_value: Optional[int] = None
    #: nombre canónico ('a.Node') del tipo que declara; 'name' es la clave
    #: del scope, y dentro de la librería el tipo se sigue llamando 'Node'
    type_name: Optional[str] = None
    # STRUCT/TYPE genérico: sus parámetros de tipo ('Vector<T>' -> ('T',))
    type_params: Tuple[str, ...] = ()
    # FUNCTION/HOOK: tipos de los parámetros en orden; 'type' es el retorno
    param_types: Optional[Tuple[Type, ...]] = None
    # IMPORT: nombres que este consumidor no ve, con el motivo ('internal' |
    # 'private'); solo para explicar el diagnóstico
    ocultos: Optional[Dict[str, str]] = None
    # STRUCT: campos | ENUM: items | IMPORT: exports. No participa de la
    # cadena de scopes.
    members: Optional[Dict[str, "Symbol"]] = None
    # Scope.sid donde se definió; lo pone 'define_*'
    scope_id: int = 0
    # Función genérica: lo que su cuerpo hace con valores de un parámetro de
    # tipo, con dónde ('vector.libsrx:128: ...'). Cada instancia se comprueba
    # en la llamada y viaja con el Symbol a quien importe la librería.
    # copias: con un tipo con destructor es SEM038 (se destruiría dos veces)
    copias: Tuple[Tuple[Type, str], ...] = ()
    # ordenes ('a < b'): con un tipo que no se ordena es SEM039
    ordenes: Tuple[Tuple[Type, str], ...] = ()
    # elem_borrows ('&b[i]'): un escalar no se presta (SEM013); ningún motor
    # tiene punteros al interior de un bloque
    elem_borrows: Tuple[Tuple[Type, str], ...] = ()
    # hashes ('hash(x)') y sizes ('sizeof'): el mismo error que fuera de un genérico
    hashes: Tuple[Tuple[Type, str], ...] = ()
    sizes: Tuple[Tuple[Type, str], ...] = ()
    # FUNCTION sin cuerpo (prototipo): no es un valor; cada motor la implementa
    prototype: bool = False
    # genérico: cotas resueltas, '<T: Ord>' -> (('T', (BoundRef Ord,)),). En
    # un método incluye las de su '@impl Tipo<T: ...>'.
    type_bounds: Tuple[Tuple[str, Tuple["object", ...]], ...] = ()
    # STRUCT: los traits de su '@impl(Contrato)' (BoundRef); la conformidad
    # es explícita
    traits: Tuple["object", ...] = ()


@dataclass(slots=True, frozen=True)
class TraitSig:
    """Firma de un método requerido por un trait.

    ``params`` incluye el receptor y puede contener ``SELF_TYPE``."""
    name: str
    params: Tuple[Type, ...]
    ret: Optional[Type]
