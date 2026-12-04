"""TypeBinder: compone el enlace y las comprobaciones de los tipos escritos."""

from __future__ import annotations

from typing import Dict
from ..context import SemanticContext
from ..symbol_table import Symbol
from .binding import TypeBindingMixin
from .checks import TypeChecksMixin


class TypeBinder(TypeBindingMixin, TypeChecksMixin):
    """Valida y canonicaliza los tipos nominales que escribe el usuario.

    Lo usa ``scope_resolver`` contra el scope ACTUAL; cada método se llama en
    el punto donde su anotación empieza a importar.
    """
    __slots__ = ("ctx", "seen", "bound_check")

    def __init__(self, ctx: SemanticContext) -> None:
        self.ctx = ctx
        # quien comprueba las COTAS de un generico instanciado en una
        # anotacion ('Arbol<Punto, int>' con 'Arbol<K: Ord, V>'). Lo pone
        # scope_resolver, que sabe que cotas tiene cada parametro de la
        # declaracion en curso; sin el (otros usos del binder) no se mira.
        self.bound_check = None
        # nombre escrito -> Symbol del tipo (ya validado). Se cachea el
        # SIMBOLO, no solo el hecho de existir, porque los usuarios del
        # nombre cualificado ('dt.int8') necesitan el nombre CANONICO del
        # tipo ('int8') para buscar sus hooks.
        self.seen: Dict[str, Symbol] = {}

    def invalidate(self) -> None:
        """Olvida lo cacheado: se entra o se sale de un scope con tipos propios.

        Sin esto un tipo local sobreviviria a su bloque y sombrearia al global
        en el resto del archivo — el error mas silencioso posible, porque el
        programa compilaria con el tipo equivocado.
        """
        self.seen.clear()


# Nombres que archivos anteriores de este paquete usan al ejecutar y que
# no podían importar al cargar sin formar un ciclo: se los da este archivo.
from . import binding as _binding_module  # noqa: E402
_binding_module.TypeBinder = TypeBinder
