"""Las llamadas, compuestas de sus partes. La clase que compone los sub-mixins de este paquete."""

from __future__ import annotations

from .dispatch import CallDispatchMixin
from .members import CallMembersMixin
from .type_range import CallRangeMixin
from .arguments import CallArgumentsMixin


class CallsMixin(CallDispatchMixin, CallMembersMixin, CallRangeMixin, CallArgumentsMixin):
    __slots__ = ()
