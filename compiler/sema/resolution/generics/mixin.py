"""``GenericsMixin``: compone los mixins de ``generics/`` en una base de ``ScopeResolver``."""

from __future__ import annotations

from .instances import InstancesMixin
from .propagation import PropagationMixin
from .deduction import DeductionMixin


class GenericsMixin(InstancesMixin, PropagationMixin, DeductionMixin):
    __slots__ = ()
