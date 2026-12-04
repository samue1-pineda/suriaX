"""Las sentencias, compuestas de sus partes. La clase que compone los sub-mixins de este paquete."""

from __future__ import annotations

from .var_decl import VarDeclMixin
from .control import ControlMixin
from .returns import ReturnMixin
from .memory import MemoryStmtMixin
from .expr_stmt import ExprStmtMixin
from .exceptions import ExceptionsMixin
from .reachability import ReachabilityMixin


class StatementsMixin(VarDeclMixin, ControlMixin, ReturnMixin, MemoryStmtMixin, ExprStmtMixin, ExceptionsMixin, ReachabilityMixin):
    __slots__ = ()
