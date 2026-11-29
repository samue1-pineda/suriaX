"""Sentencias: despacho, declaraciones, if, while, return."""

from __future__ import annotations

from typing import Any
from ..enviroment.environment import Frame
from ..errors import SuriaXRuntimeError, UnsupportedNodeError
from ..memory.pointer import Cell, CellState
from ..values import Namespace, TypeValue, copy_on_bind
from .signals import ExpectFallido, Thrown, _Break, _Continue, _Return


class StatementsMixin:
    __slots__ = ()

    def exec_stmt(self, stmt, frame: Frame) -> None:
        try:
            self._tick(stmt.ln, stmt.col)
        except SuriaXRuntimeError as fallo:
            self.set_error_unit(fallo)
            raise
        if self.depurador is not None:
            self.depurador.en_sentencia(self.unit, stmt, frame)
        which = stmt.WhichOneof("node")
        handler = self._stmt_dispatch.get(which)
        if handler is None:
            raise UnsupportedNodeError(
                f"sentencia '{which}' sin soporte de ejecución",
                ln=stmt.ln, col=stmt.col,
            )
        # TEMPORALES. Un valor que posee recursos y que nadie recibe muere al
        # terminar la SENTENCIA que lo produjo — 'recibe(R{...})' no le da
        # dueno a nadie. La marca es el largo de la pila: lo que se apile
        # durante esta sentencia se suelta al salir de ella, tambien si sale
        # por una excepcion (un 'throw' del programa no debe filtrar).
        marca = len(self._temporales)
        try:
            handler(stmt, frame)
        except (SuriaXRuntimeError, Thrown, ExpectFallido) as fallo:
            # la sentencia MAS INTERNA que ve el error es la que fallo: su
            # unidad es la del archivo de la posicion (antes un error en una
            # libreria salia con su linea y sin decir de que archivo era).
            self.set_error_unit(fallo)
            # con un depurador: se detiene AQUI, en la sentencia que fallo y
            # con la pila entera. Sin el, esta rama solo relanza.
            if self.depurador is not None:
                self._avisa_del_error(fallo, stmt, frame)
            raise
        finally:
            if len(self._temporales) > marca:
                self._release_temporaries(marca)

    def _stmt_block(self, stmt, frame: Frame) -> None:
        self._exec_block(stmt.block, Frame(parent=frame))

    def _stmt_var_decl(self, stmt, frame: Frame) -> None:
        vd = stmt.var_decl
        # Sin valor no llega: 'var T x;' es SEM040. Un .phir anterior a esa
        # regla todavia puede traerlo, y entonces vale 'null', como antes.
        value = self._bound_value(vd.value, self.eval_expr(vd.value, frame)) \
            if vd.HasField("value") else None
        value = self._as_declared(self.unit, vd.type_id, value)
        # ...misma regla que en los parámetros: ligar un struct a un nombre
        # nuevo lo COPIA. El único tipo que refiere a otro sitio es 'ptr'.
        frame.define(vd.name, Cell(value, name=vd.name))

    def _stmt_type_decl(self, stmt, frame: Frame) -> None:
        td = stmt.type_decl
        value: Any = TypeValue(td.name)
        if td.HasField("value"):
            value = self.eval_expr(td.value, frame)
        frame.define(td.name, Cell(value, name=td.name))

    def _stmt_if(self, stmt, frame: Frame) -> None:
        node = stmt.if_stmt
        self._exec_if(node, frame)

    def _condition(self, expr, frame: Frame) -> Any:
        """La condición de un ``if``/``while``: sus temporales con destructor
        mueren al terminar de evaluarla (el final de la expresión completa,
        como en C++), no al terminar la sentencia. En un ``while`` se
        acumulaban uno por vuelta hasta salir del bucle."""
        marca = len(self._temporales)
        valor = self.eval_expr(expr, frame)
        if len(self._temporales) > marca:
            self._release_temporaries(marca)
        return valor

    def _exec_if(self, node, frame: Frame) -> None:
        if self._condition(node.condition, frame):
            self._exec_block(node.then_block, Frame(parent=frame))
        elif node.WhichOneof("else_branch") == "else_block":
            self._exec_block(node.else_block, Frame(parent=frame))
        elif node.WhichOneof("else_branch") == "else_if":
            self._exec_if(node.else_if, frame)

    def _stmt_while(self, stmt, frame: Frame) -> None:
        node = stmt.while_stmt
        while self._condition(node.condition, frame):
            try:
                self._exec_block(node.body, Frame(parent=frame))
            except _Break:
                break
            except _Continue:
                continue

    def _stmt_return(self, stmt, frame: Frame) -> None:
        node = stmt.return_stmt
        if not node.HasField("value"):
            raise _Return(None)
        value = self.eval_expr(node.value, frame)
        # DEVOLVER UN VALOR TRANSFIERE SU PROPIEDAD. Sin esto, el drop del
        # bloque destruiria lo que el llamador acaba de recibir. Solo aplica a
        # un nombre LOCAL: una global se devuelve prestada, no entregada.
        # Vale igual para un campo ('return a.b'): sin esto, el drop del
        # bloque bajaria a 'a.b' y destruiria lo que el llamador recibio.
        # 'transfers' lo decidio el frontend: solo es cierto si el valor
        # POSEE recursos. Devolver un 'int', o un campo de un receptor
        # PRESTADO, no transfiere nada — y marcarlo invalidaria un valor ajeno.
        cell = self._local_path(node.value, frame) if node.transfers else None
        if cell is not None and cell.state is CellState.LIVE:
            # 'move_out' es la API que comparten los dos backends de memoria
            # (el nativo expone 'state' como solo lectura).
            cell.move_out(ln=stmt.ln, col=stmt.col)
        elif node.value.WhichOneof("node") not in self._NEW_KINDS:
            # DEVOLVER POR VALOR COPIA, igual que ligar a un nombre o pasar
            # por parametro. Sin esto el llamador recibia el MISMO objeto que
            # seguia guardado donde se leyo: 'dame().n = 5' cambiaba la global
            # que 'dame' devolvio, y 'v.get(0).push(8)' el vector guardado en
            # 'v'. Lo transferido (un local que se mueve, arriba) y lo recien
            # creado no tienen a nadie con quien compartir: no se copian.
            value = copy_on_bind(value)
        raise _Return(value)

    def _stmt_break(self, stmt, frame: Frame) -> None:
        raise _Break()

    def _stmt_continue(self, stmt, frame: Frame) -> None:
        raise _Continue()

    def _stmt_expr(self, stmt, frame: Frame) -> None:
        self.eval_expr(stmt.expr_stmt.expr, frame)

    def _stmt_import_binding(self, stmt, frame: Frame) -> None:
        node = stmt.import_binding
        frame.define(node.name, Cell(Namespace(node.lib), name=node.name))
