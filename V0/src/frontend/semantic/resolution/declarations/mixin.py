"""Declaraciones, compuestas de sus partes. La clase que compone los sub-mixins de este paquete."""

from __future__ import annotations

from .functions import FunctionDeclMixin
from .types import TypeDeclMixin
from .globals import GlobalDeclMixin


class DeclarationsMixin(FunctionDeclMixin, TypeDeclMixin, GlobalDeclMixin):
    __slots__ = ()
