"""Llamar a una función o a una lambda: argumentos, préstamos y retorno."""

from __future__ import annotations

from typing import Any, List
from .. import intrinsics
from ..enviroment.environment import Frame
from ..errors import MissingIntrinsicError, MissingReturnError, StackOverflowError, SuriaXRuntimeError
from ..memory.block import Block
from ..memory.pointer import Cell, CellState
from ..values import EnumItem, LambdaValue, copy_on_bind, format_value
from .kinds import _POINTER_KIND, _TK_INT, _VOID_KIND, _void_kind_value
from .signals import Thrown, _Return


class CallsMixin:
    __slots__ = ()

    def call_function(self, unit, decl, args: List[Any], *,
                      ln: int = 0, col: int = 0) -> Any:
        """Ejecuta una ``fn`` del HIR (o su intrínseco si es prototipo)."""
        if not decl.HasField("body"):
            native = intrinsics.lookup(decl.name)
            if native is None:
                raise MissingIntrinsicError(
                    f"el prototipo '{decl.name}' no tiene intrínseco "
                    "registrado en el host (runtime/interpreter/intrinsics/)",
                    ln=ln, col=col,
                )
            if self.trace_exec:
                self.emit(f"[call] {decl.name}(intrinseco) "
                          f"args={[format_value(a) for a in args]}")
            if decl.name == "__release__" and args and isinstance(args[0], Block):
                # un bloque posee sus celdas no vacías: soltarlo las destruye
                for celda in reversed(args[0].cells):
                    if celda.state is CellState.LIVE and celda.value is not None:
                        self._destroy_by_type(celda.value, ln=ln, col=col)
            try:
                return native(*args)
            except SuriaXRuntimeError as exc:
                # el host no sabe desde dónde lo llamaron: se usa el sitio de llamada
                raise exc.ubicar(ln, col)

        if self.trace_exec:
            self.emit(f"[call] {decl.name}("
                      f"{', '.join(format_value(a) for a in args)})  {ln}:{col}")
        self.depth += 1

        frame = Frame(parent=unit.globals_frame)
        # si cruza del usuario a la stdlib, su posición es la que llevará una
        # excepción lanzada ahí dentro
        previous_user_call = self._user_call
        if self._is_stdlib(unit) and not self._is_stdlib(self.unit):
            self._user_call = (self.unit, ln, col)
        for param, value in zip(decl.params, args):
            # cada parámetro recibe su copia, salvo uno declarado 'ptr' (un préstamo)
            frame.define(param.name,
                         Cell(value if self._is_borrow(unit, param)
                              else self._as_declared(unit, param.type_id,
                                                     copy_on_bind(value)),
                              name=param.name))
        result = None
        devolvio = False
        previa = self.unit
        self.unit = unit
        if self.depurador is not None:
            self.depurador.entra(unit, decl, frame)
        try:
            # el cuerpo corre en el mismo marco que los parámetros: sus drops
            # incluyen los parámetros que la función posee
            self._exec_block(decl.body, frame)
        except _Return as ret:
            result = ret.value
            devolvio = True
        except RecursionError:
            # Si construir el RT019 vuelve a agotar la pila, lo convierte el
            # marco de arriba: nunca sale un traceback.
            raise StackOverflowError(
                f"desbordamiento de pila al llamar a '{decl.name}': "
                f"{self.depth} llamadas anidadas (¿una recursión sin caso "
                "base?)",
                ln=ln, col=col,
            ) from None
        finally:
            if self.depurador is not None:
                self.depurador.sale()
            self.unit = previa
            self._user_call = previous_user_call
            self.depth -= 1
        # caerse por el final de una función con tipo de retorno es RT017
        if not devolvio and self._returns_value(unit, decl):
            raise MissingReturnError(
                f"la función '{decl.name}' terminó sin devolver un valor y su "
                "tipo de retorno no es 'void'",
                ln=ln, col=col,
            )
        if self.trace_exec:
            self.emit(f"[ret ] {decl.name} -> {format_value(result)}")
        return result

    def call_lambda(self, lam: LambdaValue, args: List[Any], *,
                    ln: int = 0, col: int = 0) -> Any:
        """Ejecuta una ``lambda`` como una ``fn``, pero con el marco donde se escribió como padre."""
        node = lam.node
        unit = lam.unit
        if self.trace_exec:
            self.emit(f"[call] {lam.name}("
                      f"{', '.join(format_value(a) for a in args)})  {ln}:{col}")
        self.depth += 1
        frame = Frame(parent=lam.frame)
        for param, value in zip(node.params, args):
            frame.define(param.name,
                         Cell(value if self._is_borrow(unit, param)
                              else self._as_declared(unit, param.type_id,
                                                     copy_on_bind(value)),
                              name=param.name))
        result = None
        returned = False
        previous = self.unit
        self.unit = unit
        if self.depurador is not None:
            self.depurador.entra(unit, lam, frame)
        try:
            self._exec_block(node.body, frame)
        except _Return as ret:
            result = ret.value
            returned = True
        except RecursionError:
            raise StackOverflowError(
                f"desbordamiento de pila al llamar a la lambda de la linea "
                f"{lam.ln}: {self.depth} llamadas anidadas",
                ln=ln, col=col,
            ) from None
        finally:
            if self.depurador is not None:
                self.depurador.sale()
            self.unit = previous
            self.depth -= 1
        if not returned and self._returns_value(unit, node):
            raise MissingReturnError(
                f"la lambda de la linea {lam.ln} termino sin devolver un valor "
                "y su tipo de retorno no es 'void'",
                ln=ln, col=col,
            )
        if self.trace_exec:
            self.emit(f"[ret ] {lam.name} -> {format_value(result)}")
        return result

    @staticmethod
    def _as_declared(unit, type_id: int, value: Any) -> Any:
        """``value`` ligado a algo de tipo ``type_id``: un :class:`EnumItem` que entra en un ``int`` pasa a ser el entero."""
        if type(value) is EnumItem and type_id:
            types = unit.module.types
            if type_id < len(types) and types[type_id].kind == _TK_INT:
                return int(value)
        return value

    @staticmethod
    def _is_borrow(unit, param) -> bool:
        """¿El parámetro está declarado como puntero (un préstamo)? Se resuelve en la unidad de la función."""
        global _POINTER_KIND
        if _POINTER_KIND is None:
            from compiler.hir.stubs import load_hir_pb2
            _POINTER_KIND = load_hir_pb2().TypeKind.Value("POINTER")
        type_id = param.type_id
        types = unit.module.types
        if type_id == 0 or type_id >= len(types):
            return False
        return types[type_id].kind == _POINTER_KIND

    @staticmethod
    def _returns_value(unit, decl) -> bool:
        """¿``decl`` declara un tipo de retorno distinto de ``void``? Se resuelve en la unidad de la función.

        El índice 0 ("sin tipo") y ``void`` significan lo mismo aquí.
        """
        global _VOID_KIND
        if _VOID_KIND is None:
            _VOID_KIND = _void_kind_value()
        type_id = decl.return_type_id
        if type_id == 0:
            return False
        types = unit.module.types
        if type_id >= len(types):
            return False
        return types[type_id].kind != _VOID_KIND

    #: las expresiones que producen un valor nuevo: si un argumento posterior
    #: lanza, nadie lo recibió y muere
    _FRESH_KINDS = frozenset(("struct_literal", "call", "move_expr", "cast_expr"))

    #: las expresiones cuyo valor nadie más tiene (un literal, el resultado de
    #: una llamada): ligarlas no necesita otra copia
    _NEW_KINDS = frozenset(("struct_literal", "call"))

    def _bound_value(self, expr, valor):
        """El valor que se liga a un nombre, campo o elemento: una copia, salvo que sea nuevo."""
        if expr.WhichOneof("node") in self._NEW_KINDS:
            return valor
        return copy_on_bind(valor)

    def _arguments(self, exprs, frame: Frame) -> list:
        """Los valores de ``exprs``, en orden; si uno lanza, los ya evaluados que eran nuevos se destruyen."""
        valores: list = []
        try:
            for e in exprs:
                valores.append(self.eval_expr(e, frame))
        except Thrown:
            for e, v in reversed(list(zip(exprs, valores))):
                if e.WhichOneof("node") in self._FRESH_KINDS:
                    self._destroy_by_type(v, ln=e.ln, col=e.col)
            raise
        return valores
