"""``PatternsMixin``: compone los mixins de ``patterns/`` en una base de ``ScopeResolver``."""

from __future__ import annotations

from .match import MatchMixin
from .exhaustiveness import ExhaustivenessMixin
from .bindings import PatternBindingsMixin
from .variants import VariantsMixin


class PatternsMixin(MatchMixin, ExhaustivenessMixin, PatternBindingsMixin, VariantsMixin):
    __slots__ = ()
