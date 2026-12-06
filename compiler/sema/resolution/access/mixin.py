"""``AccessMixin``: compone los mixins de ``access/`` en una base de ``ScopeResolver``."""

from __future__ import annotations

from .names import NamesAccessMixin
from .address import AddressAccessMixin
from .index import IndexAccessMixin
from .members import MembersAccessMixin


class AccessMixin(NamesAccessMixin, AddressAccessMixin, IndexAccessMixin, MembersAccessMixin):
    __slots__ = ()
