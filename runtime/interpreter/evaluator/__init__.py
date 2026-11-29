"""El tree-walk: ``exec_stmt`` / ``eval_expr`` por despacho O(1) (secc. 4).

Recorre los messages del HIR despachando por ``WhichOneof`` contra tablas
``str -> método`` construidas UNA vez por instancia (mismo patrón de
tabla-de-despacho que todo el frontend). No re-decide semántica: ejecuta lo
que el HIR trae resuelto — tipos en ``restype``, hooks en ``HookRef``,
mutabilidad en ``AddrOf.mut``.

Las INSTRUCCIONES DE MEMORIA (``&``, deref implícito, ``move``, ``free``)
delegan en :mod:`memory.pointer`: la celda es quien valida su estado
(use-after-move/free) — el evaluator solo enruta.

Control de flujo por señales (excepciones internas ``_Return``/``_Break``/
``_Continue``): coste solo cuando ocurren, cero banderas en el camino
caliente.
"""

# Este paquete reemplaza al modulo evaluator.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .kinds import _PRINTABLE_PRIMITIVES, _void_kind_value, _VOID_KIND, _POINTER_KIND, _NOMINAL_KIND, _ERROR_KIND, _KINDS_TEXT, _STDLIB_PREFIX, _TK_BOOL, _TK_INT, _TK_FLOAT, _TK_CHAR, _TK_STR, _TK_BYTE, _TK_NOMINAL, _TK_POINTER, _TK_NULLABLE, _TK_META, _TK_FUNCTION, _TK_ERROR, _SK_ENUM
from .signals import _Return, _Break, _Continue, ExpectFallido, Thrown
from .formatting import _ESCAPES, _string_repr, _FORMAT_SPEC, _formatted, _fixed, _signed
from .hashing import _M64, _splitmix64, _fnv1a
from .evaluator import Evaluator

__all__ = ["Evaluator", "ExpectFallido", "Thrown"]
