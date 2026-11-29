"""Conversiones, compuestas de sus partes. La clase que compone los sub-mixins de este paquete."""

from __future__ import annotations

from .casts import CastsMixin
from .literal_coercion import LiteralCoercionMixin
from .assignability import AssignabilityMixin


class ConversionsMixin(CastsMixin, LiteralCoercionMixin, AssignabilityMixin):
    __slots__ = ()
