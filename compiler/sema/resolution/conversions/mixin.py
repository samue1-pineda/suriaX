"""``ConversionsMixin``: compone los mixins de ``conversions/`` en una base de ``ScopeResolver``."""

from __future__ import annotations

from .casts import CastsMixin
from .literal_coercion import LiteralCoercionMixin
from .assignability import AssignabilityMixin


class ConversionsMixin(CastsMixin, LiteralCoercionMixin, AssignabilityMixin):
    __slots__ = ()
