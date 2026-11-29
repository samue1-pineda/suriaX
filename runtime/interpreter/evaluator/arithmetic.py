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
        """El ``int`` de suriaX es de 64 bits CON SIGNO: envuelve al desbordar.

        Python no tiene ese límite, así que sin esto el intérprete daba
        9223372036854775808 donde el target web —que sí envuelve, con
        ``BigInt.asIntN(64, …)``— daba el mínimo negativo, y donde una VM
        nativa dará lo mismo que el web. Es el MISMO argumento que ya obligó
        a que ``%`` tome el signo del dividendo: dos targets del mismo
        programa no pueden dar números distintos.

        Y además evitaba un fallo peor: guardar el valor desbordado en una
        celda del backend nativo reventaba con un error de pybind11
        ("Unable to cast Python instance of type int to C++ type"), porque
        ahí una celda es un ``int64_t`` de verdad. Un error del binding no es
        un diagnóstico del lenguaje.
        """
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
            # 'x ?? d': el contenido de 'x' si no es null. El defecto SOLO se
            # evalua si hace falta (cortocircuito, como 'or'): 'x ?? caro()'
            # no llama a 'caro' cuando 'x' tiene valor. Ligar el resultado a
            # un nombre lo copia, como cualquier lectura (la Semantica ya
            # rechazo un contenido con destructor, SEM032).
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
            # división entera para ints (idioma 'i / 3 * 3 == i' de los
            # ejemplos); real para floats — el tipado fuerte ya garantizó
            # operandos homogéneos.
            #
            # Dividir por cero es un ERROR solo entre ENTEROS: ahí no hay
            # respuesta y la instrucción del hardware trapea. Entre flotantes
            # sí la hay y está en la norma que el lenguaje declara seguir —
            # IEEE-754 dice '1.0 / 0.0 == +inf'—, así que lanzar ahí inventaba
            # un error donde el target web (y cualquier FPU) daba un valor.
            if right == 0 and isinstance(left, int) \
                    and not isinstance(left, bool):
                raise DivisionByZeroError(
                    "división por cero", ln=expr.ln, col=expr.col)
            if isinstance(left, int) and not isinstance(left, bool):
                # TRUNCA HACIA CERO (como C y como 'i64.div_s', no como el
                # '//' de Python, que redondea hacia abajo): '-7 / 2' es -3,
                # no -4. Es la misma decisión que ya estaba tomada dos casos
                # más abajo para el resto — y tenía que serlo, porque las dos
                # operaciones se sostienen mutuamente: con este cociente y
                # aquel resto se cumple '(a/b)*b + a%b == a', que con el
                # cociente de Python NO se cumplía ('-9' en vez de '-7').
                cociente = abs(left) // abs(right)
                if (left < 0) != (right < 0):
                    cociente = -cociente
                # ...y la división también desborda, en un solo punto:
                # INT_MIN / -1 no cabe en 64 bits con signo.
                return self._wrap64(cociente)
            # IEEE-754 a mano: el '/' de Python lanza tambien entre flotantes,
            # asi que el infinito con signo (y el NaN de '0.0/0.0') se
            # construyen aqui. Es lo que hace la FPU y lo que ya hacia el
            # target web.
            if right == 0:
                if left == 0:
                    return math.nan
                signo = math.copysign(1.0, left) * math.copysign(1.0, right)
                return math.copysign(math.inf, signo)
            return left / right
        if op == "%":
            # resto CON EL SIGNO DEL DIVIDENDO (como C, no como Python):
            # '-7 % 3' es -1, no 2. El backend nativo bajará a la instrucción
            # de resto del hardware, que hace justo esto; si el intérprete
            # usara el '%' de Python, los dos targets darían números distintos
            # para el mismo programa.
            # mismo criterio que la división: entre flotantes, IEEE-754 da
            # NaN y no hay error que reportar.
            if right == 0 and isinstance(left, int) \
                    and not isinstance(left, bool):
                raise DivisionByZeroError(
                    "resto de una división por cero", ln=expr.ln, col=expr.col)
            if isinstance(left, int) and not isinstance(left, bool):
                resto = abs(left) % abs(right)
                return -resto if left < 0 else resto
            # 'fmod(x, 0.0)' lanza en Python; IEEE-754 dice NaN.
            return math.nan if right == 0 else math.fmod(left, right)
        # BITS, sobre enteros de 64 bits con signo. '&', '|' y '^' de dos
        # valores en rango dan un valor en rango (complemento a dos); '<<'
        # envuelve como la maquina y '>>' es aritmetico (conserva el signo),
        # que es lo que hace el '>>' de Python sobre un negativo.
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
            # la negacion de '==', nunca otra comparacion: con un '__eq__'
            # declarado, 'a != b' es 'not a.__eq__(b)'
            return not self._equal(left, right, expr)
        if op in ("<", "<=", ">", ">="):
            if isinstance(left, (StructValue, EnumValue)):
                # un tipo propio se ordena por su '__cmp__': los cuatro
                # operadores salen del mismo entero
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
