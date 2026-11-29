"""Expresiones simples: despacho, literales, nombres, unarios, &, lambdas, literales de struct y sizeof."""

from __future__ import annotations

from typing import Any
from ..enviroment.environment import Frame
from ..errors import UnsupportedNodeError
from ..hook.dispatch import ref_key
from ..memory.pointer import Cell, Pointer
from ..values import EnumValue, LambdaValue, StructValue


class ExpressionsMixin:
    __slots__ = ()

    # ------------------------------------------------------------------ #
    # expresiones
    # ------------------------------------------------------------------ #
    def eval_expr(self, expr, frame: Frame) -> Any:
        self._tick(expr.ln, expr.col)
        which = expr.WhichOneof("node")
        handler = self._expr_dispatch.get(which)
        if handler is None:
            raise UnsupportedNodeError(
                f"expresión '{which}' sin soporte de ejecución",
                ln=expr.ln, col=expr.col,
            )
        valor = handler(expr, frame)
        # un valor recien producido que POSEE recursos y que nadie recibe se
        # apila para destruirlo al cerrar la sentencia. Quien marco el nodo fue
        # el frontend; aqui solo se obedece.
        if which == "call":
            self._register_temporary(valor, expr.call.temp_drop,
                                     expr.call.temp_by_type)
        elif which == "struct_literal":
            self._register_temporary(valor, expr.struct_literal.temp_drop,
                                     expr.struct_literal.temp_by_type)
        return valor

    def _expr_literal(self, expr, frame: Frame) -> Any:
        lit = expr.literal
        which = lit.WhichOneof("value")
        if which is None:
            return None  # 'null'
        return getattr(lit, which)

    def _expr_identifier(self, expr, frame: Frame) -> Any:
        return frame.lookup(expr.identifier.name, ln=expr.ln,
                            col=expr.col).read(ln=expr.ln, col=expr.col)

    def _expr_unary(self, expr, frame: Frame) -> Any:
        node = expr.unary
        operand = self.eval_expr(node.operand, frame)
        if node.op == "not":
            return not operand
        if node.op == "~":
            if self._is_byte(expr):
                return ~operand & 0xFF   # un byte no tiene signo: 8 bits
            return ~operand   # -x-1: con un int de 64 bits nunca desborda
        return self._arith(-operand)  # '-' (negar INT_MIN también desborda)

    def _receiver(self, method, obj, frame: Frame) -> Any:
        """El primer argumento de ``x.metodo()``.

        Un objeto (un struct, un enum con payload) se COMPARTE tal cual: sus
        campos son celdas, así que es su propio préstamo. Un ESCALAR —un enum
        sin payload es un entero— no tiene campos que compartir: si el método
        lo toma por ``T ptr``, recibe el préstamo de la celda que lo guarda,
        como ``&x``. Antes recibía el valor y ``self[0]`` fallaba (``RT014``).
        """
        valor = self.eval_expr(obj, frame)
        unit, decl = method
        # solo un ESCALAR: un objeto ya es su préstamo, y un puntero YA es
        # un préstamo (envolverlo daría un puntero a un puntero)
        if not isinstance(valor, (int, float, str)) or not decl.params \
                or not self._is_borrow(unit, decl.params[0]):
            return valor
        which = obj.WhichOneof("node")
        if which == "identifier":
            return Pointer(frame.lookup(obj.identifier.name, ln=obj.ln, col=obj.col), mut=True)
        if which == "member":
            base = self.eval_expr(obj.member.obj, frame)
            return Pointer(self._field_cell(base, obj.member.member, ln=obj.ln, col=obj.col),
                           mut=True)
        return valor

    def _expr_addr_of(self, expr, frame: Frame) -> Pointer:
        node = expr.addr_of
        operand = node.operand
        which = operand.WhichOneof("node")
        if which == "identifier":
            cell = frame.lookup(operand.identifier.name,
                                ln=expr.ln, col=expr.col)
            if self.trace:
                self.emit(f"[mem] &{cell.name} -> ptr"
                          f"{' mutable' if node.mut else ''}  {expr.ln}:{expr.col}")
            return Pointer(cell, mut=node.mut)
        if which == "member":
            base = self.eval_expr(operand.member.obj, frame)
            cell = self._field_cell(base, operand.member.member,
                                    ln=expr.ln, col=expr.col)
            return Pointer(cell, mut=node.mut)
        if which == "index":
            # '&b[i]': el PRESTAMO de un elemento. Solo de un objeto (un
            # struct, un enum con payload): la VM lo presta por su handle y no
            # tiene punteros al interior de un bloque para un escalar. Es lo
            # que usa 'Vector.at'.
            base = self.eval_expr(operand.index.obj, frame)
            idx = self.eval_expr(operand.index.index, frame)
            cell = self._element_cell(base, idx, ln=expr.ln, col=expr.col)
            if isinstance(cell.value, (StructValue, EnumValue)):
                # presta ESE objeto: si el contenedor lo reemplaza o lo saca,
                # el prestamo muere con el (RT003, como en la VM)
                return Pointer(cell, mut=node.mut, target=cell.value)
            raise UnsupportedNodeError(
                "'&' sobre un elemento que no es un objeto: la dirección de "
                "un escalar dentro de un bloque no tiene soporte de ejecución",
                ln=expr.ln, col=expr.col,
            )
        raise UnsupportedNodeError(
            f"'&' sobre '{which}' sin soporte de ejecución",
            ln=expr.ln, col=expr.col,
        )

    def _expr_lambda(self, expr, frame: Frame) -> LambdaValue:
        """Una ``lambda`` vale su cuerpo y el marco ACTUAL: lo que captura
        (``LambdaExpr.captures``) se lee de ahi cuando se la llama. No se
        copia nada al crearla, y no hace falta: no escapa."""
        return LambdaValue(self.unit, expr.lambda_expr, frame, expr.ln, expr.col)

    def _expr_struct_literal(self, expr, frame: Frame) -> Any:
        node = expr.struct_literal
        valores = self._arguments(node.values, frame)
        # un CAMPO se liga como una variable: 'Caja{ c: x }' guarda una copia
        # de 'x'. Antes guardaba el mismo objeto, y quien recibia la caja sin
        # copiarla (un 'return', un receptor) compartia su campo con 'x'.
        fields: dict = {name: Cell(self._bound_value(expr, valor), name=name)
                        for name, expr, valor in zip(node.field_names,
                                                     node.values, valores)}
        return StructValue(node.type_name, fields)

    def _expr_sizeof(self, expr, frame: Frame) -> Any:
        node = expr.sizeof
        if node.hook.owner_type:
            bound = self.image.hooks.get(ref_key(node.hook))
            if bound is not None:
                return self.call_function(bound[0], bound[1], [None],
                                          ln=expr.ln, col=expr.col)
        raise UnsupportedNodeError(
            "sizeof sin '__sizeof__' declarado: el layout nativo es del backend",
            ln=expr.ln, col=expr.col,
        )
