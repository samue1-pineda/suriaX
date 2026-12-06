"""El Evaluator: compone un mixin por responsabilidad."""

from __future__ import annotations

import os
from typing import Any, List, Optional
from ..enviroment.environment import Frame
from ..errors import ExcepcionDelPrograma, StepLimitError, SuriaXRuntimeError
from ..values import format_value
from .kinds import _STDLIB_PREFIX
from .signals import ExpectFallido, Thrown
from .calls import CallsMixin
from .destruction import DestructionMixin
from .cells import CellsMixin
from .statements import StatementsMixin
from .matching import MatchingMixin
from .memory_ops import MemoryOpsMixin
from .exceptions import ExceptionsMixin
from .expressions import ExpressionsMixin
from .text import TextMixin
from .arithmetic import ArithmeticMixin
from .equality import EqualityMixin
from .assignment import AssignmentMixin
from .call_exprs import CallExpressionsMixin
from .access import AccessMixin
from .types import TypesMixin


class Evaluator(CallsMixin, DestructionMixin, CellsMixin, StatementsMixin, MatchingMixin, MemoryOpsMixin, ExceptionsMixin, ExpressionsMixin, TextMixin, ArithmeticMixin, EqualityMixin, AssignmentMixin, CallExpressionsMixin, AccessMixin, TypesMixin):
    """Ejecuta una :class:`~..loader.Image`; un mixin por área del lenguaje."""
    __slots__ = ("image", "trace", "trace_exec", "max_steps", "steps",
                 "events", "depth", "unit", "_stmt_dispatch", "_expr_dispatch",
                 "_index_kind", "_index_set_kind", "_eq_kind", "_free_kind", "_structs", "_len_kind",
                 "_hash_kind", "_print_kind", "_cmp_kind",
                 "_temporales", "_enums", "_expect_expr", "_expect_valores",
                 "depurador", "_user_call", "_stdlib_units")

    def __init__(self, image, *, trace: bool = False, max_steps: int = 0,
                 trace_exec: bool = False,
                 events: Optional[List[str]] = None,
                 depurador=None) -> None:
        self.image = image
        # el depurador; None = nadie mira, y solo cuesta una comparación en 'exec_stmt'
        self.depurador = depurador
        self.trace = trace          # traza de MEMORIA (&, move, free, catch)
        self.trace_exec = trace_exec  # traza de EJECUCION (llamadas/sentencias)
        self.max_steps = max_steps
        self.steps = 0
        # si es una lista, la traza se acumula ahí; None = solo consola
        self.events: Optional[List[str]] = events
        self.depth = 0
        # la condición del 'expect' en curso y, si es una comparación, sus
        # dos lados ya evaluados (para citarlos sin evaluar dos veces)
        self._expect_expr = None
        self._expect_valores = None
        # temporales de la sentencia en curso: (valor, HookRef)
        self._temporales: List[Any] = []
        # (unidad, ln, col) de la llamada más interna del usuario a la stdlib,
        # o None fuera de ella: la posición de una excepción que lanza la stdlib
        self._user_call = None
        # id(unidad) -> ¿es de la stdlib? (se pregunta en cada llamada)
        self._stdlib_units: dict = {}
        # unidad cuyo código se ejecuta: los Expr.type_id son índices en su pool
        self.unit = image.main
        # (unidad, nombre) -> (Unit, EnumDecl); se arma la primera vez que hace falta
        self._enums: Optional[dict] = None
        self._structs: Optional[dict] = None
        # los HookKind que despacha la sintaxis ('v[i]', 'v[i]=x', 'a==b'), leídos del esquema
        from compiler.hir.stubs import load_hir_pb2
        _hk = load_hir_pb2().HookKind
        self._index_kind = _hk.Value("INDEX")
        self._index_set_kind = _hk.Value("INDEX_SET")
        self._len_kind = _hk.Value("LEN")
        self._hash_kind = _hk.Value("HASH")
        self._print_kind = _hk.Value("PRINT")
        self._eq_kind = _hk.Value("EQ")
        self._cmp_kind = _hk.Value("CMP")
        self._free_kind = _hk.Value("FREE")

        self._stmt_dispatch = {
            "block": self._stmt_block,
            "var_decl": self._stmt_var_decl,
            "type_decl": self._stmt_type_decl,
            "if_stmt": self._stmt_if,
            "while_stmt": self._stmt_while,
            "match_stmt": self._stmt_match,
            "return_stmt": self._stmt_return,
            "break_stmt": self._stmt_break,
            "continue_stmt": self._stmt_continue,
            "move_stmt": self._stmt_move,
            "free_stmt": self._stmt_free,
            "expr_stmt": self._stmt_expr,
            "import_binding": self._stmt_import_binding,
            "throw_stmt": self._stmt_throw,
            "expect_stmt": self._stmt_expect,
            "try_stmt": self._stmt_try,
        }
        self._expr_dispatch = {
            "literal": self._expr_literal,
            "interp": self._expr_interp,
            "identifier": self._expr_identifier,
            "unary": self._expr_unary,
            "addr_of": self._expr_addr_of,
            "binary": self._expr_binary,
            "assignment": self._expr_assignment,
            "call": self._expr_call,
            "index": self._expr_index,
            "member": self._expr_member,
            "sizeof": self._expr_sizeof,
            "cast_expr": self._expr_cast,
            "move_expr": self._expr_move,
            "struct_literal": self._expr_struct_literal,
            "lambda_expr": self._expr_lambda,
        }

    def emit(self, text: str) -> None:
        line = f"{'  ' * self.depth}{text}"
        if self.events is not None:
            self.events.append(line)
        else:
            print(line)

    def set_error_unit(self, fallo, unit=None) -> None:
        """Sitúa ``fallo`` en ``unit`` (por defecto, la activa): su ``ln``/``col`` son de ese archivo.

        Solo la primera vez, y a un error de ejecución solo si ya tiene
        posición (uno de un intrínseco la recibe después con ``ubicar``).
        """
        unit = unit if unit is not None else self.unit
        if unit is None:
            return
        if isinstance(fallo, Thrown):
            if fallo.unit is None:
                fallo.unit = unit
        elif isinstance(fallo, SuriaXRuntimeError):
            if fallo.unit is None and isinstance(fallo, ExcepcionDelPrograma) \
                    and self._user_call is not None and self._is_stdlib(unit):
                # una excepción nacida en la stdlib lleva la posición de la
                # llamada del programa; un RT conserva la de la librería
                caller, ln, col = self._user_call
                fallo.ln, fallo.col = ln, col
                fallo.set_file(caller, self.unit_file(caller))
            elif fallo.ln and fallo.unit is None:
                fallo.set_file(unit, self.unit_file(unit))

    def _is_stdlib(self, unit) -> bool:
        """¿``unit`` es de la stdlib (``<stdlib>/...``)?"""
        if unit is None:
            return False
        key = id(unit)
        known = self._stdlib_units.get(key)
        if known is None:
            known = unit is not self.image.main and \
                (unit.module.source_file or "").startswith(_STDLIB_PREFIX)
            self._stdlib_units[key] = known
        return known

    def unit_file(self, unit) -> Optional[str]:
        """El archivo de ``unit`` para un mensaje de error, o ``None`` si es el programa principal.

        De una librería, su ruta pública (``Module.source_file``), como
        ``<stdlib>/array/vector.libsrx``.
        """
        if unit is None or unit is self.image.main:
            return None
        return unit.module.source_file or os.path.basename(unit.path)

    def _avisa_del_error(self, fallo, stmt, frame: Frame) -> None:
        if isinstance(fallo, Thrown):
            atrapable, codigo = True, "throw"
            descripcion = f"throw {format_value(fallo.value)}"
        elif isinstance(fallo, ExpectFallido):
            atrapable, codigo = False, "expect"
            descripcion = f"expect falló: {fallo.texto}"
        else:
            atrapable = isinstance(fallo, ExcepcionDelPrograma)
            codigo = getattr(fallo, "code", "") or type(fallo).__name__
            descripcion = str(fallo)
        self.depurador.en_error(fallo, atrapable, codigo, descripcion,
                                self.unit, stmt, frame)

    def _tick(self, ln: int, col: int) -> None:
        if self.max_steps:
            self.steps += 1
            if self.steps > self.max_steps:
                raise StepLimitError(
                    f"límite de pasos alcanzado ({self.max_steps}); ajusta "
                    "'interpreter.max_steps' en .suriaX_config.yaml",
                    ln=ln, col=col,
                )
