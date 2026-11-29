"""Cotas, compuestas de sus partes. La clase que compone los sub-mixins de este paquete."""

from __future__ import annotations

from .environment import BoundEnvironmentMixin
from .failures import BoundFailuresMixin
from .checks import BoundCheckingMixin


class BoundChecksMixin(BoundEnvironmentMixin, BoundFailuresMixin, BoundCheckingMixin):
    __slots__ = ()
