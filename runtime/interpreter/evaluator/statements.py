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
        # Los temporales con recursos mueren al terminar la sentencia, también
        # si sale por una excepción: la marca es el largo de la pila.
        marca = len(self._temporales)
        try:
            handler(stmt, frame)
        except (SuriaXRuntimeError, Thrown, ExpectFallido) as fallo:
            # la sentencia más interna que ve el error es la que falló: su
            # unidad dice de qué archivo es la posición
            self.set_error_unit(fallo)
            # el depurador se detiene aquí, con la pila entera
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
        # 'var T x;' es SEM040; un .phir anterior puede traerlo y vale 'null'
        value = self._bound_value(vd.value, self.eval_expr(vd.value, frame)) \
            if vd.HasField("value") else None
        value = self._as_declared(self.unit, vd.type_id, value)
        # ligar un struct a un nombre nuevo lo copia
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
        """La condición de un ``if``/``while``; sus temporales mueren al terminar de evaluarla, como en C++."""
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
        # Devolver una ruta local con recursos ('transfers', lo decide el
        # frontend) transfiere su propiedad: el drop del bloque no debe
        # destruir lo que recibe el llamador. Una global se presta.
        cell = self._local_path(node.value, frame) if node.transfers else None
        if cell is not None and cell.state is CellState.LIVE:
            # 'move_out' y no asignar 'state': en la celda nativa es de solo lectura
            cell.move_out(ln=stmt.ln, col=stmt.col)
        elif node.value.WhichOneof("node") not in self._NEW_KINDS:
            # devolver por valor copia; lo transferido y lo recién creado no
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
