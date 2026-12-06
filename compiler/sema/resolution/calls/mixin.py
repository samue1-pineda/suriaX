"""``CallsMixin``: compone los mixins de ``calls/`` en una base de ``ScopeResolver``."""

from __future__ import annotations

from .dispatch import CallDispatchMixin
from .members import CallMembersMixin
from .type_range import CallRangeMixin
from .arguments import CallArgumentsMixin


class CallsMixin(CallDispatchMixin, CallMembersMixin, CallRangeMixin, CallArgumentsMixin):
    __slots__ = ()
