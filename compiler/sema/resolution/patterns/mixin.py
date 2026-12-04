"""match/case, compuesto de sus partes. La clase que compone los sub-mixins de este paquete."""

from __future__ import annotations

from .match import MatchMixin
from .exhaustiveness import ExhaustivenessMixin
from .bindings import PatternBindingsMixin
from .variants import VariantsMixin


class PatternsMixin(MatchMixin, ExhaustivenessMixin, PatternBindingsMixin, VariantsMixin):
    __slots__ = ()
