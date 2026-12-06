"""``BoundChecksMixin``: compone los mixins de ``bound_checks/`` en una base de ``ScopeResolver``."""

from __future__ import annotations

from .environment import BoundEnvironmentMixin
from .failures import BoundFailuresMixin
from .checks import BoundCheckingMixin


class BoundChecksMixin(BoundEnvironmentMixin, BoundFailuresMixin, BoundCheckingMixin):
    __slots__ = ()
