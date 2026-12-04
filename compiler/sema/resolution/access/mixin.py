"""Acceso a nombres, direcciones, índices y miembros. La clase que compone los sub-mixins de este paquete."""

from __future__ import annotations

from .names import NamesAccessMixin
from .address import AddressAccessMixin
from .index import IndexAccessMixin
from .members import MembersAccessMixin


class AccessMixin(NamesAccessMixin, AddressAccessMixin, IndexAccessMixin, MembersAccessMixin):
    __slots__ = ()
