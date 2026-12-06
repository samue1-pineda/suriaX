"""El tree-walk sobre el HIR: ``exec_stmt``/``eval_expr`` despachan por ``WhichOneof`` en O(1)."""



from __future__ import annotations

from .kinds import _PRINTABLE_PRIMITIVES, _void_kind_value, _VOID_KIND, _POINTER_KIND, _NOMINAL_KIND, _ERROR_KIND, _KINDS_TEXT, _STDLIB_PREFIX, _TK_BOOL, _TK_INT, _TK_FLOAT, _TK_CHAR, _TK_STR, _TK_BYTE, _TK_NOMINAL, _TK_POINTER, _TK_NULLABLE, _TK_META, _TK_FUNCTION, _TK_ERROR, _SK_ENUM
from .signals import _Return, _Break, _Continue, ExpectFallido, Thrown
from .formatting import _ESCAPES, _string_repr, _FORMAT_SPEC, _formatted, _fixed, _signed
from .hashing import _M64, _splitmix64, _fnv1a
from .evaluator import Evaluator

__all__ = ["Evaluator", "ExpectFallido", "Thrown"]
