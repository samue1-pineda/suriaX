"""``OwnershipMixin``: compone los mixins de ``ownership/`` en una base de ``ScopeResolver``."""

from __future__ import annotations

from .transfers import TransfersMixin
from .borrows import BorrowsMixin
from .copies import CopiesMixin


class OwnershipMixin(TransfersMixin, BorrowsMixin, CopiesMixin):
    __slots__ = ()
