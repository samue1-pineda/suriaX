"""Reglas de propiedad, compuestas de sus partes. La clase que compone los sub-mixins de este paquete."""

from __future__ import annotations

from .transfers import TransfersMixin
from .borrows import BorrowsMixin
from .copies import CopiesMixin


class OwnershipMixin(TransfersMixin, BorrowsMixin, CopiesMixin):
    __slots__ = ()
