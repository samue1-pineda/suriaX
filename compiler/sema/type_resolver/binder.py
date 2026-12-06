"""TypeBinder: compone el enlace y las comprobaciones de los tipos escritos."""

from __future__ import annotations

from typing import Dict
from ..context import SemanticContext
from ..symbol_table import Symbol
from .binding import TypeBindingMixin
from .checks import TypeChecksMixin


class TypeBinder(TypeBindingMixin, TypeChecksMixin):
    """Valida y canonicaliza los tipos nominales que escribe el usuario,
    contra el scope actual de la resolución."""
    __slots__ = ("ctx", "seen", "bound_check")

    def __init__(self, ctx: SemanticContext) -> None:
        self.ctx = ctx
        # comprobador de cotas de un genérico instanciado; lo pone la
        # resolución, y sin él no se miran
        self.bound_check = None
        # nombre escrito -> Symbol ya validado; se vacía con 'invalidate'
        self.seen: Dict[str, Symbol] = {}

    def invalidate(self) -> None:
        """Olvida lo cacheado al entrar o salir de un scope con tipos propios:
        un tipo local no puede sobrevivir a su bloque."""
        self.seen.clear()


# 'binding' lo usa en ejecución y no puede importarlo sin un ciclo
from . import binding as _binding_module  # noqa: E402
_binding_module.TypeBinder = TypeBinder
