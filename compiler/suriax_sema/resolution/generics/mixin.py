"""Genéricos, compuestos de sus partes. La clase que compone los sub-mixins de este paquete."""

from __future__ import annotations

from .instances import InstancesMixin
from .propagation import PropagationMixin
from .deduction import DeductionMixin


class GenericsMixin(InstancesMixin, PropagationMixin, DeductionMixin):
    __slots__ = ()
