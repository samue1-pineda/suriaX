"""Aritmética de 64 bits y operadores binarios."""

from __future__ import annotations

import math
from typing import Any
from ..enviroment.environment import Frame
from ..errors import DivisionByZeroError, ShiftOutOfRangeError, UnsupportedNodeError
from ..values import EnumValue, StructValue


class ArithmeticMixin:
    __slots__ = ()

    @staticmethod
    def _wrap64(value: int) -> int:
        """Envuelve a 64 bits con signo, como la VM y el target web."""
        value &= 0xFFFFFFFFFFFFFFFF
        return value - 0x10000000000000000 if value >= 0x8000000000000000 else value

    @classmethod
    def _arith(cls, value: Any) -> Any:
        """Resultado de una operación aritmética, envuelto si es entero."""
        return cls._wrap64(value) if type(value) is int else value

    def _expr_binary(self, expr, frame: Frame) -> Any:
        node = expr.binary
        op = node.op
        if op == "and":  # corto-circuito: el derecho solo si hace falta
            return bool(self.eval_expr(node.left, frame)) and \
                bool(self.eval_expr(node.right, frame))
        if op == "or":
            return bool(self.eval_expr(node.left, frame)) or \
                bool(self.eval_expr(node.right, frame))
        if op == "??":
            # 'x ?? d' con cortocircuito: 'd' solo se evalúa si 'x' es null
            # (un contenido con destructor ya es SEM032)
            valor = self.eval_expr(node.left, frame)
            if valor is not None:
                return valor
            return self.eval_expr(node.right, frame)
        left = self.eval_expr(node.left, frame)
        right = self.eval_expr(node.right, frame)
        if expr is self._expect_expr and op in ("==", "!=", "<", "<=", ">", ">="):
            self._expect_valores = (left, right)
        if op == "+":
            return self._arith(left + right)
        if op == "-":
            return self._arith(left - right)
        if op == "*":
            return self._arith(left * right)
        if op == "/":
            # Entera entre ints y real entre floats. Dividir por cero solo es
            # error entre enteros; entre flotantes IEEE-754 da ±inf o NaN.
            if right == 0 and isinstance(left, int) \
                    and not isinstance(left, bool):
                raise DivisionByZeroError(
                    "división por cero", ln=expr.ln, col=expr.col)
            if isinstance(left, int) and not isinstance(left, bool):
                # trunca hacia cero, como C ('-7 / 2' es -3): con el resto de
                # abajo se cumple '(a/b)*b + a%b == a'
                cociente = abs(left) // abs(right)
                if (left < 0) != (right < 0):
                    cociente = -cociente
                # INT_MIN / -1 no cabe en 64 bits con signo
                return self._wrap64(cociente)
            # el '/' de Python lanza también entre flotantes: IEEE-754 a mano
            if right == 0:
                if left == 0:
                    return math.nan
                signo = math.copysign(1.0, left) * math.copysign(1.0, right)
                return math.copysign(math.inf, signo)
            return left / right
        if op == "%":
            # resto con el signo del dividendo, como C ('-7 % 3' es -1);
            # entre flotantes, IEEE-754 da NaN y no hay error
            if right == 0 and isinstance(left, int) \
                    and not isinstance(left, bool):
                raise DivisionByZeroError(
                    "resto de una división por cero", ln=expr.ln, col=expr.col)
            if isinstance(left, int) and not isinstance(left, bool):
                resto = abs(left) % abs(right)
                return -resto if left < 0 else resto
            # 'fmod(x, 0.0)' lanza en Python; IEEE-754 dice NaN.
            return math.nan if right == 0 else math.fmod(left, right)
        # bits sobre 64 bits con signo: '<<' envuelve y '>>' es aritmético
        if op == "&":
            return left & right
        if op == "|":
            return left | right
        if op == "^":
            return left ^ right
        if op in ("<<", ">>"):
            if right < 0 or right > 63:
                raise ShiftOutOfRangeError(
                    f"desplazamiento de {right} bits fuera de [0, 64)",
                    ln=expr.ln, col=expr.col)
            return self._wrap64(left << right) if op == "<<" else left >> right
        if op == "==":
            return self._equal(left, right, expr)
        if op == "!=":
            # 'a != b' es la negación de '==', también con un '__eq__' declarado
            return not self._equal(left, right, expr)
        if op in ("<", "<=", ">", ">="):
            if isinstance(left, (StructValue, EnumValue)):
                # los cuatro operadores salen del mismo '__cmp__'
                c = self._dispatch_cmp(left, right, expr)
                left, right = c, 0
            if op == "<":
                return left < right
            if op == "<=":
                return left <= right
            if op == ">":
                return left > right
            return left >= right
        raise UnsupportedNodeError(f"operador binario '{op}' desconocido",
                                   ln=expr.ln, col=expr.col)
