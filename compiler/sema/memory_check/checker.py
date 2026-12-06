"""El verificador de propiedad: compone sentencias, expresiones y estado."""

from __future__ import annotations

from typing import Dict
from ..context import SemanticContext
from ..symbol_table import Symbol
from .statements import StatementsCheckMixin
from .expressions import ExpressionsCheckMixin
from .marks import MarksMixin


class _PropiedadChecker(StatementsCheckMixin, ExpressionsCheckMixin, MarksMixin):
    """Recorre el cuerpo de una función con el conjunto de rutas muertas."""

    __slots__ = ("ctx", "locals")

    def __init__(self, ctx: SemanticContext, fn_locals: Dict[str, Symbol]) -> None:
        self.ctx = ctx
        self.locals = fn_locals


# 'expressions' lo usa en ejecución y no puede importarlo sin un ciclo
from . import expressions as _expressions_module  # noqa: E402
_expressions_module._PropiedadChecker = _PropiedadChecker
