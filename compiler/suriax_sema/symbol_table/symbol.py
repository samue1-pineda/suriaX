"""Un símbolo: lo que la Semántica sabe de un nombre."""

from __future__ import annotations

from dataclasses import dataclass
from suriax_ast.types_ast import Type
from typing import Dict, Optional, Tuple
from ..hooks import HookKind
from .kinds import SymbolKind


@dataclass(slots=True)
class Symbol:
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
    # solo relevante si kind is SymbolKind.HOOK (ver semantic/hooks/)
    hook_kind: Optional[HookKind] = None
    hook_owner: Optional[str] = None
    # nombre completo ('__gravity__') SOLO en los hooks declarados por el
    # proyecto (HookKind.EXTENDED): son los unicos cuya identidad no cabe en
    # el enum. Ver semantic/extensions.py y compiler/suriax_htims/readme.md.
    hook_name: Optional[str] = None
    # extensión que DECLARÓ el hook ('physics'): solo procedencia, para los
    # diagnósticos y para el .phir. None en el vocabulario fijo.
    hook_module: Optional[str] = None
    # HOOK __min__/__max__: el valor LITERAL que su cuerpo devuelve, leido en
    # compilacion. Es el unico dato de un cuerpo que el frontend mira, y solo
    # de estos dos hooks: sin el, el rango de un tipo de libreria no existiria
    # hasta la ejecucion y un literal fuera de rango no se podria rechazar.
    const_value: Optional[int] = None
    # STRUCT/TYPE: nombres de sus parametros de tipo ('Vector<T>' -> ('T',)).
    # Vacio en un tipo corriente. Es lo que permite verificar la ARIDAD de un
    # uso ('Vector<int,str>' sobre un generico de un parametro) y saber que
    # sustituir en sus campos y firmas.
    #: Nombre CANONICO del tipo que declara este simbolo ('a.Node'), cuando
    #: declara uno. No es 'name': ese es la clave del scope, y dentro de la
    #: libreria el tipo se sigue nombrando 'Node'. Es lo que hace unica su
    #: identidad frente a un homonimo de otra unidad — hooks, conversiones y
    #: dunders se indexan por el (ver 'SemanticContext.qualify').
    type_name: Optional[str] = None
    type_params: Tuple[str, ...] = ()
    # FUNCTION/HOOK: tipos de sus parametros en orden (para validar aridad y,
    # a futuro Fase 3, compatibilidad de argumentos). 'type' es el retorno.
    param_types: Optional[Tuple[Type, ...]] = None
    # IMPORT: nombres que la libreria tiene pero que ESTE consumidor no ve,
    # con el motivo ('internal' | 'private'). Solo para explicar el
    # diagnostico: acceder a uno sigue siendo un error.
    ocultos: Optional[Dict[str, str]] = None
    # STRUCT: campos | ENUM: items | IMPORT: exports de la libreria.
    # Sub-namespace plano O(1); NO participa de la cadena de scopes.
    members: Optional[Dict[str, "Symbol"]] = None
    # Scope donde se DEFINIO (ver Scope.sid). Lo pone 'define_*', asi que
    # ningun sitio que declare simbolos tiene que acordarse de ponerlo.
    scope_id: int = 0
    # FUNCION GENERICA: los tipos (que nombran sus parametros) de los valores
    # que COPIA su cuerpo, cada uno con donde ('vector.libsrx:128: se copia
    # ...'). Instanciarla con un tipo que tiene destructor es SEM038: la copia
    # lo destruiria dos veces. Lo calcula scope_resolver al cerrar el modulo
    # y viaja con el Symbol a quien importe la libreria.
    copias: Tuple[Tuple[Type, str], ...] = ()
    # FUNCION GENERICA: los tipos (que nombran sus parametros) que su cuerpo
    # ORDENA ('a < b'), con donde. Instanciarla con un tipo que no se ordena
    # (ni primitivo ordenable ni '__cmp__') es SEM039, en la llamada.
    ordenes: Tuple[Tuple[Type, str], ...] = ()
    # FUNCION GENERICA: los tipos de elemento (un parametro de tipo) cuyo
    # elemento PRESTA su cuerpo con '&b[i]' ('Vector.at'). Un escalar no se
    # presta (ningun motor tiene punteros al interior de un bloque): con un
    # tipo concreto escalar es SEM013, en la llamada.
    elem_borrows: Tuple[Tuple[Type, str], ...] = ()
    # FUNCION GENERICA: los tipos (un parametro de tipo) a los que su cuerpo
    # pide 'hash(x)'. Con un tipo sin hash (una funcion, un 'float', un
    # struct sin '__hash__') es el mismo error que fuera de un generico.
    hashes: Tuple[Tuple[Type, str], ...] = ()
    # FUNCION GENERICA: los tipos (un parametro de tipo) cuyo tamano pide su
    # cuerpo con 'sizeof'. Con un tipo sin '__sizeof__' (un primitivo, una
    # funcion) es el mismo error que fuera de un generico.
    sizes: Tuple[Tuple[Type, str], ...] = ()
    # FUNCTION: se declaro SIN cuerpo (un prototipo: el cuerpo lo pone el
    # host o un '#extern'). No es un valor: no hay una funcion del programa
    # que entregar, y cada motor la implementa a su manera (un intrinseco,
    # una llamada a C++). Viaja con el Symbol a quien importe la libreria.
    prototype: bool = False
    # GENERICO (funcion, metodo, struct, enum, type): las COTAS ya resueltas
    # de sus parametros de tipo, '<T: Ord>' -> (('T', (BoundRef Ord,)),). En un
    # metodo van juntas las de su '@impl Tipo<T: ...>' y las propias. Cada
    # instancia tiene que cumplirlas (se comprueba en la llamada o en la
    # anotacion), y viajan con el Symbol a quien importe la libreria.
    type_bounds: Tuple[Tuple[str, Tuple["object", ...]], ...] = ()
    # STRUCT: los traits que declara cumplir con '@impl(Contrato)' (su
    # BoundRef). La conformidad es EXPLICITA: es lo unico que hace que el
    # tipo cumpla una cota de trait.
    traits: Tuple["object", ...] = ()


@dataclass(slots=True, frozen=True)
class TraitSig:
    """Firma de UN método requerido por un trait (ver ``semantic/traits.py``).

    ``params`` incluye el receptor; los tipos pueden contener el placeholder
    ``SELF_TYPE`` (se sustituye por el tipo que implementa al verificar)."""
    name: str
    params: Tuple[Type, ...]
    ret: Optional[Type]
