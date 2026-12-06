"""``DeclarationsMixin``: compone los mixins de ``declarations/`` en una base de ``ScopeResolver``."""

from __future__ import annotations

from .functions import FunctionDeclMixin
from .types import TypeDeclMixin
from .globals import GlobalDeclMixin


class DeclarationsMixin(FunctionDeclMixin, TypeDeclMixin, GlobalDeclMixin):
    __slots__ = ()
