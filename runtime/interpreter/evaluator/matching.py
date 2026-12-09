"""match/case: qué rama encaja."""

from __future__ import annotations

from ..enviroment.environment import Frame
from ..errors import MatchFailureError, SuriaXRuntimeError
from ..loader.unit import Unit
from ..memory.pointer import Cell
from ..values import EnumValue, VariantCtor
from .kinds import _TK_ERROR, _TK_NOMINAL, _TK_NULLABLE, _TK_POINTER


class MatchingMixin:
    unit: Unit   # la unidad en curso: la pone el Evaluator

    __slots__ = ()

    def _stmt_match(self, stmt, frame: Frame) -> None:
        node = stmt.match_stmt
        subject = self.eval_expr(node.subject, frame)
        optional = self._is_optional(node.subject)
        for arm in node.cases:
            propio = Frame(parent=frame)
            if optional:
                # 'case null' mira el sujeto sin desreferenciar (en un
                # 'T ptr?' es el puntero el que puede ser null)
                if self._is_null(arm.pattern):
                    if subject is None:
                        self.exec_stmt(arm.body, propio)
                        return
                    continue
                if subject is None:
                    continue
            if arm.binds:
                # 'case v' liga el contenido prestado, sin copiarlo
                nombre = arm.pattern.identifier.name
                propio.define(nombre, Cell(subject, name=nombre))
                self.exec_stmt(arm.body, propio)
                return
            if self._matches(arm.pattern, subject, frame, propio):
                self.exec_stmt(arm.body, propio)
                return
        # F10a: solo donde 'SEM030' sabe qué falta (un enum o un 'T?'); sobre
        # un 'int' o un 'str' no hay todavía rama comodín (F10b)
        if optional or self._subject_is_enum(node.subject):
            raise MatchFailureError(
                "ninguna rama del 'match' encaja con el valor",
                ln=stmt.ln, col=stmt.col)

    def _is_optional(self, expr) -> bool:
        """¿El tipo estático de ``expr`` es un ``T?`` (``error T?`` incluido)? Sin tipo, no."""
        if not expr.type_id:
            return False
        tipos = self.unit.module.types
        if expr.type_id >= len(tipos):
            return False
        tipo = tipos[expr.type_id]
        while tipo.kind == _TK_ERROR and tipo.HasField("inner"):
            tipo = tipo.inner
        return tipo.kind == _TK_NULLABLE

    def _subject_is_enum(self, expr) -> bool:
        """¿El tipo estático de ``expr`` es un enum, con datos o sin ellos (o
        un puntero a uno)?"""
        if not expr.type_id:
            return False
        tipos = self.unit.module.types
        if expr.type_id >= len(tipos):
            return False
        tipo = tipos[expr.type_id]
        while tipo.kind in (_TK_ERROR, _TK_POINTER) and tipo.HasField("inner"):
            tipo = tipo.inner
        return tipo.kind == _TK_NOMINAL \
                and self._enum_of(tipo.name, self.unit) is not None

    @staticmethod
    def _is_null(patron) -> bool:
        return patron.WhichOneof("node") == "literal" \
            and patron.literal.kind == "null"

    def _matches(self, patron, subject, frame: Frame, propio: Frame) -> bool:
        """¿El patrón de una rama describe a ``subject``?

        Un patrón es una expresión que se evalúa y se compara (``case 0``), o
        desestructura una variante (``case Nodo.Literal(v)``): entonces no se
        evalúa y el payload se liga en ``propio``.
        """
        ctor = self._constructor_of(patron, frame)
        if ctor is None:
            # con un patrón de valor también se compara lo apuntado
            subject = self._pointee(subject, ln=patron.ln, col=patron.col)
            # una variante sin datos es un objeto único: '==' de Python
            # compara la variante, sin pasar por el '__eq__' del programa
            return self.eval_expr(patron, frame) == subject
        # deref implícito, como en '.campo': un árbol recursivo llega como puntero
        subject = self._pointee(subject, ln=patron.ln, col=patron.col)
        if not isinstance(subject, EnumValue) or \
                subject.variant != ctor.variant or \
                subject.enum_name != ctor.enum_name:
            return False
        for arg, celda in zip(patron.call.args, subject.fields):
            if arg.WhichOneof("node") == "identifier":
                # se liga la celda: mutar el payload en la rama se ve fuera
                propio.define(arg.identifier.name, celda)
        return True

    def _constructor_of(self, patron, frame: Frame):
        """El :class:`VariantCtor` que nombra un patrón, o ``None``, sin evaluar sus argumentos."""
        if patron.WhichOneof("node") != "call":
            return None
        try:
            valor = self._eval_callee(patron.call.callee, frame)
        except SuriaXRuntimeError:
            return None
        return valor if isinstance(valor, VariantCtor) else None
