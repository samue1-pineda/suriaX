"""match/case: qué rama encaja."""

from __future__ import annotations

from ..enviroment.environment import Frame
from ..errors import SuriaXRuntimeError
from ..memory.pointer import Cell
from ..values import EnumValue, VariantCtor
from .kinds import _TK_ERROR, _TK_NULLABLE


class MatchingMixin:
    __slots__ = ()

    def _stmt_match(self, stmt, frame: Frame) -> None:
        node = stmt.match_stmt
        subject = self.eval_expr(node.subject, frame)
        optional = self._is_optional(node.subject)
        for arm in node.cases:
            propio = Frame(parent=frame)
            if optional:
                # sujeto 'T?': 'case null' mira el SUJETO, sin desreferenciar
                # (en un 'T ptr?' es el puntero el que puede ser null), y
                # ninguna otra rama encaja con null
                if self._is_null(arm.pattern):
                    if subject is None:
                        self.exec_stmt(arm.body, propio)
                        return
                    continue
                if subject is None:
                    continue
            if arm.binds:
                # 'case v': liga el contenido tal cual —sin copiarlo: es el
                # del sujeto, PRESTADO, como el payload de 'case E.A(x)'—
                nombre = arm.pattern.identifier.name
                propio.define(nombre, Cell(subject, name=nombre))
                self.exec_stmt(arm.body, propio)
                return
            if self._matches(arm.pattern, subject, frame, propio):
                self.exec_stmt(arm.body, propio)
                return

    def _is_optional(self, expr) -> bool:
        """¿El tipo ESTATICO de ``expr`` es un ``T?`` (``error T?`` incluido)?
        Lo dice el HIR (``Expr.type_id``); sin tipo, no se supone."""
        if not expr.type_id:
            return False
        tipos = self.unit.module.types
        if expr.type_id >= len(tipos):
            return False
        tipo = tipos[expr.type_id]
        while tipo.kind == _TK_ERROR and tipo.HasField("inner"):
            tipo = tipo.inner
        return tipo.kind == _TK_NULLABLE

    @staticmethod
    def _is_null(patron) -> bool:
        return patron.WhichOneof("node") == "literal" \
            and patron.literal.kind == "null"

    def _matches(self, patron, subject, frame: Frame, propio: Frame) -> bool:
        """¿El patrón de una rama describe a ``subject``?

        Dos clases de patrón. La corriente es una EXPRESIÓN que se evalúa y se
        compara (``case 0``, ``case Color.ROJO``). La otra DESESTRUCTURA una
        variante (``case Nodo.Literal(v)``): ahí el patrón no se evalúa —sus
        argumentos son nombres que se van a LIGAR, no valores que leer—, se
        compara la variante y, si coincide, el payload entra en el frame de la
        rama. Que las dos formas se escriban igual es lo que evitó tener que
        inventar sintaxis de patrones.
        """
        ctor = self._constructor_of(patron, frame)
        if ctor is None:
            # el sujeto se DESREFERENCIA solo también con un patrón de VALOR:
            # 'match (p)' con 'p: int ptr' (o un enum sin payload) compara lo
            # apuntado; antes comparaba el puntero y no coincidía nunca
            subject = self._pointee(subject, ln=patron.ln, col=patron.col)
            # 'case Forma.Punto' (variante sin datos de un enum suma): el
            # loader crea UN 'EnumValue' por variante y nada lo copia (no
            # tiene campos), asi que '==' de Python —la identidad— compara la
            # VARIANTE. No pasa por el '__eq__' del enum: un 'match' elige la
            # forma, no la igualdad que el programa haya declarado.
            return self.eval_expr(patron, frame) == subject
        # DEREF IMPLICITO, igual que en '.campo': un arbol recursivo se
        # escribe con punteros ('Suma(Expr ptr, Expr ptr)'), asi que el sujeto
        # de un match casi siempre LLEGA como puntero. Exigir un deref
        # explicito haria imposible escribir el caso que motiva los tipos
        # suma.
        subject = self._pointee(subject, ln=patron.ln, col=patron.col)
        if not isinstance(subject, EnumValue) or \
                subject.variant != ctor.variant or \
                subject.enum_name != ctor.enum_name:
            return False
        for arg, celda in zip(patron.call.args, subject.fields):
            if arg.WhichOneof("node") == "identifier":
                # se liga la CELDA, no una copia: mutar el payload dentro de
                # la rama se ve fuera, igual que con un campo de struct.
                propio.define(arg.identifier.name, celda)
        return True

    def _constructor_of(self, patron, frame: Frame):
        """El :class:`VariantCtor` que nombra un patrón, o ``None``.

        Se resuelve SIN evaluar los argumentos: evaluarlos es justo lo que no
        se puede hacer, porque todavía no están ligados.
        """
        if patron.WhichOneof("node") != "call":
            return None
        try:
            valor = self._eval_callee(patron.call.callee, frame)
        except SuriaXRuntimeError:
            return None
        return valor if isinstance(valor, VariantCtor) else None
