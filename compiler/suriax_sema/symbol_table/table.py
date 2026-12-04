"""La tabla: el ámbito global y los registros de hooks, casts y dunders."""

from __future__ import annotations

from suriax_ast.types_ast import Type
from typing import Dict, List, Optional, Tuple
from ..hooks import HookKind
from .kinds import ScopeKind
from .scope import Scope
from .symbol import Symbol


class SymbolTable:
    __slots__ = ("global_scope", "hooks", "casts", "dunders", "traits",
                 "scopes", "uses")

    def __init__(self) -> None:
        self.global_scope = Scope(kind=ScopeKind.GLOBAL)
        # TODOS los scopes creados durante el analisis, en orden de creacion
        # (el 0 es el global). El resolver los apila y los desapila; aqui
        # quedan registrados para poder recorrer el ARBOL despues, que es
        # como se lee una tabla de simbolos de verdad: 'x' de 'main' y 'x'
        # del bucle son dos entradas distintas, y la lista global no lo dice.
        self.scopes: List[Scope] = [self.global_scope]
        # REFERENCIAS CRUZADAS: id(Symbol) -> [(linea, columna), ...] de cada
        # USO del nombre. Quien resuelve un nombre es el unico que sabe a que
        # simbolo apunta —dos 'x' en scopes distintos se escriben igual—, asi
        # que la lista se llena alli y no re-recorriendo el arbol despues.
        self.uses: Dict[int, List[Tuple[int, int]]] = {}
        # (nombre de tipo nominal, HookKind) -> Symbol del hook que lo implementa.
        # __cast__ NO vive aqui: un tipo puede declarar VARIOS (ver 'casts').
        self.hooks: Dict[Tuple[str, HookKind], Symbol] = {}
        # DUNDERS del usuario (metodos especiales LIBRES): (tipo_dueno, nombre)
        # -> Symbol. Indexados por tipo igual que los hooks, para que varios
        # tipos tengan su propio '__next__' sin colisionar. Se despachan con
        # 'x.__nombre__()' (member-dispatch) y habilitan los traits.
        self.dunders: Dict[Tuple[str, str], Symbol] = {}
        # TRAITS (contratos definidos por el usuario): nombre -> lista de firmas
        # requeridas. '@impl(trait)' verifica que un tipo las provea todas.
        self.traits: Dict[str, Tuple["TraitSig", ...]] = {}
        # TABLA DE CONVERSIONES: (Type origen, Type destino) -> Symbol del
        # __cast__ que la implementa. Clave por PAR, no por tipo dueño: un
        # tipo puede declarar tantas conversiones como pares distintos
        # (int->int8, int8->int, str->Estado, Estado->vec...). 'Type' es
        # frozen/hashable, el lookup es O(1). El encadenamiento NO es
        # automatico: cada paso se escribe (cast<B>(cast<A>(x))).
        self.casts: Dict[Tuple[Type, Type], Symbol] = {}

    def register_hook(self, owner_type: str, kind: HookKind, symbol: Symbol,
                      *, name: Optional[str] = None) -> bool:
        """Registra un hook para ``owner_type``. ``False`` si ya existe uno
        con la misma clave (el llamador reporta
        ``SemanticError.DuplicateHookError``).

        La clave es la TERNA ``(dueño, kind, nombre)``: los hooks del
        vocabulario fijo la cierran con ``""`` porque el ``kind`` ya los
        distingue, y los declarados por el proyecto (``EXTENDED``) necesitan
        el nombre — si no, dos hooks de usuario del mismo tipo colisionarían
        entre sí. Es la misma clave que viaja al HIR y con la que despacha el
        intérprete.
        """
        key = (owner_type, kind, name or "")
        if key in self.hooks:
            return False
        self.hooks[key] = symbol
        return True

    def lookup_hook(self, owner_type: str, kind: HookKind,
                    *, name: Optional[str] = None) -> Optional[Symbol]:
        return self.hooks.get((owner_type, kind, name or ""))

    def register_cast(self, source: Type, target: Type, symbol: Symbol) -> bool:
        """Registra una conversión ``source -> target``. ``False`` si ese par
        exacto ya tiene un ``__cast__`` (duplicado; el llamador reporta)."""
        key = (source, target)
        if key in self.casts:
            return False
        self.casts[key] = symbol
        return True

    def lookup_cast(self, source: Optional[Type], target: Optional[Type]) -> Optional[Symbol]:
        if source is None or target is None:
            return None
        return self.casts.get((source, target))

    def register_dunder(self, owner_type: str, name: str, symbol: Symbol) -> bool:
        """Registra un dunder ``name`` (con guiones, p. ej. ``__next__``) para
        ``owner_type``. ``False`` si ya existe ese par exacto (duplicado)."""
        key = (owner_type, name)
        if key in self.dunders:
            return False
        self.dunders[key] = symbol
        return True

    def lookup_dunder(self, owner_type: Optional[str], name: str) -> Optional[Symbol]:
        if owner_type is None:
            return None
        return self.dunders.get((owner_type, name))
