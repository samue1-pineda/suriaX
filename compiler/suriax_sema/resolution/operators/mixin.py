"""Operadores, compuestos de sus partes. La clase que compone los sub-mixins de este paquete."""

from __future__ import annotations

from .unary import UnaryMixin
from .binary import BinaryMixin
from .comparison import ComparisonMixin
from .coalesce import CoalesceMixin


class OperatorsMixin(UnaryMixin, BinaryMixin, ComparisonMixin, CoalesceMixin):
    __slots__ = ()
