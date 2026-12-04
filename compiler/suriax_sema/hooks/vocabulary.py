"""El vocabulario fijo de hooks y su firma."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto
from typing import Optional


class HookKind(Enum):
    FREE = auto()      # __free__:   fn __free__(T ptr x) -> void
    SIZEOF = auto()    # __sizeof__: fn __sizeof__(T ptr x) -> int
    PRINT = auto()     # __print__:  fn __print__(T ptr x) -> void
    LEN = auto()       # __len__:    fn __len__(T ptr x) -> int
    CAST = auto()      # __cast__:   fn __cast__(X x) -> T  (T nominal, plano o ptr)
    INDEX = auto()     # __index__:  fn __index__(T ptr x, int i) -> Elem  (v[i])
    INDEX_SET = auto() # __index_set__: fn __index_set__(T ptr mutable x, int i, Elem v) -> void  (v[i] = x)
    EQ = auto()        # __eq__:     fn __eq__(T ptr a, T ptr b) -> bool  (a == b)
    MIN = auto()       # __min__:    fn __min__(T ptr x) -> int   (cota inferior)
    MAX = auto()       # __max__:    fn __max__(T ptr x) -> int   (cota superior)
    HASH = auto()      # __hash__:   fn __hash__(T ptr x) -> int  (hash(x))
    CMP = auto()       # __cmp__:    fn __cmp__(T ptr a, T ptr b) -> int  (a < b ...)
    EXTENDED = auto()  # hook DECLARADO POR EL PROYECTO (HTIMS): su identidad


                       # es el NOMBRE, no este miembro. Ver semantic/extensions.py
@dataclass(slots=True, frozen=True)
class HookSpec:
    """Convención de firma de un hook: qué exige y cómo se asocia a su tipo.

    ``owner_from_return``: el dueño sale del tipo de RETORNO en vez del
    primer parámetro. ``return_primitive``: nombre del primitivo que el hook
    debe devolver (``None`` = el retorno define al dueño). ``exact_params``:
    número exacto de parámetros exigido (``None`` = libre).
    """
    kind: HookKind
    owner_from_return: bool
    return_primitive: Optional[str]
    exact_params: Optional[int]
    #: firma EXACTA que prometió una extensión del proyecto (HTIMS). Cuando
    #: está presente manda sobre las convenciones genéricas de arriba: no se
    #: comprueba "el retorno debe ser int" sino "la firma debe ser LA que
    #: declaró physics.py". ``None`` en los hooks del vocabulario fijo.
    declared: Optional[object] = None


# nombre "dunder" SIN guiones (Token.value, ver scanners/ident.py) -> spec.
# Única fuente de verdad de qué nombres son hooks reconocidos y su firma.
HOOK_SPECS: dict[str, HookSpec] = {
    "free":   HookSpec(HookKind.FREE,   owner_from_return=False, return_primitive="void", exact_params=1),
    "sizeof": HookSpec(HookKind.SIZEOF, owner_from_return=False, return_primitive="int",  exact_params=1),
    "print":  HookSpec(HookKind.PRINT,  owner_from_return=False, return_primitive="void", exact_params=1),
    "len":    HookSpec(HookKind.LEN,    owner_from_return=False, return_primitive="int",  exact_params=1),
    # __cast__ tiene convención PROPIA (ver validate_hook): el dueño es el
    # lado NOMINAL de la firma — el retorno si es nominal (T plano o T ptr:
    # 'fn __cast__(int x) -> int8' pertenece a int8), o si no el primer
    # parámetro ('fn __cast__(int8 x) -> int' también pertenece a int8).
    # Se dispara con 'cast<T>(x)', nunca escribiendo '__cast__' a mano.
    "cast":   HookSpec(HookKind.CAST,   owner_from_return=True,  return_primitive=None,   exact_params=1),
    # __index__: 'v[i]'. Dueño = primer parámetro (el receptor 'T ptr'); el
    # SEGUNDO parámetro es el índice y el retorno es el ELEMENTO (tipo libre:
    # return_primitive=None NO fuerza un retorno concreto, ver validate_hook).
    "index":  HookSpec(HookKind.INDEX,  owner_from_return=False, return_primitive=None,   exact_params=2),
    # __index_set__: 'v[i] = x'. Receptor 'T ptr mutable' (escribe), índice y
    # valor; sin retorno. 3 parámetros; el valor es de tipo libre (el elemento).
    "index_set": HookSpec(HookKind.INDEX_SET, owner_from_return=False, return_primitive="void", exact_params=3),
    # __eq__: 'a == b'. Dos receptores del MISMO tipo, retorna 'bool'.
    "eq":     HookSpec(HookKind.EQ,     owner_from_return=False, return_primitive="bool",  exact_params=2),
    # __min__/__max__: el RANGO de un tipo numerico de libreria. Son los
    # unicos hooks que el compilador lee en COMPILACION (no los ejecuta: lee
    # el literal de su 'return'), y existen porque sin ellos un
    # 'const dt.int8 a = 10;' no se puede aceptar sin mentir — el compilador
    # sabe que int8 mide 1 byte pero no si ese byte va de -128 a 127 o de 0 a
    # 255, asi que no puede decidir si el 10 cabe. Con ellos la conversion
    # implicita de un LITERAL es exacta: cabe o es un error que dice el rango.
    "min":    HookSpec(HookKind.MIN,    owner_from_return=False, return_primitive="int",   exact_params=1),
    "max":    HookSpec(HookKind.MAX,    owner_from_return=False, return_primitive="int",   exact_params=1),
    # __hash__: 'hash(x)'. Con '__eq__' es lo que hace falta para ser clave de
    # un 'collections.Dictionary'. Dos valores iguales tienen que dar el
    # mismo hash; al reves no hace falta.
    "hash":   HookSpec(HookKind.HASH,   owner_from_return=False, return_primitive="int",   exact_params=1),
    # __cmp__: '<', '<=', '>', '>='. Dos receptores del MISMO tipo y un 'int'
    # que dice de que lado cae 'a' (negativo: antes que 'b'; cero: empatan;
    # positivo: despues). Un solo hook y no cuatro ('__lt__', '__le__'...)
    # porque cuatro se pueden contradecir entre si y uno no: los cuatro
    # operadores salen del mismo numero.
    "cmp":    HookSpec(HookKind.CMP,    owner_from_return=False, return_primitive="int",   exact_params=2),
}


# compatibilidad con el vocabulario anterior (nombre -> HookKind)
KNOWN_HOOKS: dict[str, HookKind] = {name: spec.kind for name, spec in HOOK_SPECS.items()}


# hooks que se disparan con una LLAMADA por nombre plano o member-access
# ('print(x)' / 'x.print()'); free/make/sizeof se disparan con sus keywords.
CALL_HOOKS: dict[str, HookKind] = {
    "print": HookKind.PRINT,
    "len": HookKind.LEN,
    # 'min(T)' / 'max(T)': el rango de un tipo numerico de libreria. NO son
    # keywords (no cuestan vocabulario) y su argumento puede nombrar un TIPO
    # o un VALOR — igual que 'sizeof'. La diferencia con print/len es que
    # estos no despachan en ejecucion: el rango YA es una constante de
    # compilacion (por eso '__min__'/'__max__' tienen el cuerpo restringido a
    # un literal), asi que la llamada se pliega al entero que devuelven.
    "min": HookKind.MIN,
    "max": HookKind.MAX,
    "hash": HookKind.HASH,
}


def classify_hook(dunder_name: str) -> Optional[HookKind]:
    """``FunctionDecl.dunder`` -> ``HookKind`` reconocido, o ``None`` si el
    nombre no es un hook conocido (se ignora de forma permisiva)."""
    spec = HOOK_SPECS.get(dunder_name)
    return spec.kind if spec is not None else None
