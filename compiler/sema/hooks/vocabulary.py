"""El vocabulario fijo de hooks y su firma."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto
from typing import Optional


class HookKind(Enum):
    """El hook del vocabulario fijo, o ``EXTENDED`` si lo declaró el proyecto."""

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
    EXTENDED = auto()  # declarado por el proyecto: su identidad es el nombre


@dataclass(slots=True, frozen=True)
class HookSpec:
    """Convención de firma de un hook: qué exige y cómo se asocia a su tipo.

    ``owner_from_return``: el dueño sale del retorno, no del primer
    parámetro. ``return_primitive``: primitivo que debe devolver (``None`` =
    libre). ``exact_params``: número de parámetros (``None`` = libre).
    """
    kind: HookKind
    owner_from_return: bool
    return_primitive: Optional[str]
    exact_params: Optional[int]
    #: firma exacta que declaró una extensión; manda sobre los campos de
    #: arriba. ``None`` en el vocabulario fijo.
    declared: Optional[object] = None


#: nombre sin guiones -> spec; la única fuente de qué nombres son hooks
HOOK_SPECS: dict[str, HookSpec] = {
    "free":   HookSpec(HookKind.FREE,   owner_from_return=False, return_primitive="void", exact_params=1),
    "sizeof": HookSpec(HookKind.SIZEOF, owner_from_return=False, return_primitive="int",  exact_params=1),
    "print":  HookSpec(HookKind.PRINT,  owner_from_return=False, return_primitive="void", exact_params=1),
    "len":    HookSpec(HookKind.LEN,    owner_from_return=False, return_primitive="int",  exact_params=1),
    # dueño: el lado nominal de la firma, el retorno primero (validate_hook)
    "cast":   HookSpec(HookKind.CAST,   owner_from_return=True,  return_primitive=None,   exact_params=1),
    # 'v[i]': receptor, índice; el retorno es el elemento, de tipo libre
    "index":  HookSpec(HookKind.INDEX,  owner_from_return=False, return_primitive=None,   exact_params=2),
    # 'v[i] = x': receptor 'T ptr mutable', índice y valor de tipo libre
    "index_set": HookSpec(HookKind.INDEX_SET, owner_from_return=False, return_primitive="void", exact_params=3),
    # 'a == b': dos receptores del mismo tipo
    "eq":     HookSpec(HookKind.EQ,     owner_from_return=False, return_primitive="bool",  exact_params=2),
    # el rango de un tipo numérico de librería: el compilador lee el literal
    # de su 'return', no los ejecuta
    "min":    HookSpec(HookKind.MIN,    owner_from_return=False, return_primitive="int",   exact_params=1),
    "max":    HookSpec(HookKind.MAX,    owner_from_return=False, return_primitive="int",   exact_params=1),
    # invariante: dos valores iguales ('__eq__') dan el mismo hash
    "hash":   HookSpec(HookKind.HASH,   owner_from_return=False, return_primitive="int",   exact_params=1),
    # '<', '<=', '>', '>=': negativo si 'a' va antes que 'b', cero si empatan
    "cmp":    HookSpec(HookKind.CMP,    owner_from_return=False, return_primitive="int",   exact_params=2),
}


#: nombre -> HookKind
KNOWN_HOOKS: dict[str, HookKind] = {name: spec.kind for name, spec in HOOK_SPECS.items()}


#: hooks que dispara una llamada por nombre ('print(x)' / 'x.print()')
CALL_HOOKS: dict[str, HookKind] = {
    "print": HookKind.PRINT,
    "len": HookKind.LEN,
    # 'min(T)'/'max(T)' no despachan en ejecución: se pliegan al literal
    "min": HookKind.MIN,
    "max": HookKind.MAX,
    "hash": HookKind.HASH,
}


def classify_hook(dunder_name: str) -> Optional[HookKind]:
    """``FunctionDecl.dunder`` -> ``HookKind``, o ``None`` si no es un hook conocido."""
    spec = HOOK_SPECS.get(dunder_name)
    return spec.kind if spec is not None else None
