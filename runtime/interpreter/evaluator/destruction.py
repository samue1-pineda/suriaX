"""Destruir: cerrar un ámbito, temporales, destructores, globales."""

from __future__ import annotations

from ..enviroment.environment import Frame
from ..errors import DestructorThrewError
from ..hook.dispatch import ref_key
from ..memory.block import Block
from ..memory.pointer import Cell, CellState, Pointer
from ..values import EnumValue, StructValue, format_value
from .signals import Thrown


class DestructionMixin:
    __slots__ = ()

    def _exec_block(self, block, frame: Frame) -> None:
        if not block.drops:
            # camino rápido: casi ningún bloque destruye nada
            for stmt in block.statements:
                self.exec_stmt(stmt, frame)
            return
        try:
            for stmt in block.statements:
                self.exec_stmt(stmt, frame)
        finally:
            # también se cierra por return, break, continue y throw
            self._drop_scope(block, frame)

    def _drop_scope(self, block, frame: Frame) -> None:
        """Destruye los candidatos de ``Block.drops`` cuya celda siga viva."""
        for drop in block.drops:
            cell = self._cell_of_path(frame, drop.path)
            if cell is None:
                continue
            if drop.by_type:
                self._destroy_by_type(cell.value)
                cell.free()
                if self.trace:
                    self.emit(f"[mem] drop -> celda '{'.'.join(drop.path)}' "
                              "(por su tipo)")
                continue
            bound = self.image.hooks.get(ref_key(drop.hook))
            # un 'R?' que vale null no tiene nada que destruir
            if bound is not None and cell.value is not None:
                self._destroy(bound, Pointer(cell, mut=True),
                               drop.hook.owner_type)
            cell.free()
            if self.trace:
                self.emit(f"[mem] drop -> celda '{'.'.join(drop.path)}'")

    def _release_temporaries(self, marca: int) -> None:
        while len(self._temporales) > marca:
            valor, hook = self._temporales.pop()
            if hook is None:
                # POR SU TIPO: posee sin declarar '__free__', o es un 'T'
                self._destroy_by_type(valor)
                continue
            bound = self.image.hooks.get(ref_key(hook))
            if bound is None or valor is None:
                # un temporal 'R?' que vale null: nada que destruir
                continue
            self._destroy(bound, Pointer(Cell(valor), mut=True),
                           hook.owner_type)
            if self.trace:
                self.emit("[mem] drop temporal")

    def _destroy(self, bound, puntero, dueno: str, *,
                  ln: int = 0, col: int = 0) -> None:
        """Corre el ``__free__`` de ``dueno``; si lanza, RT021.

        Todo lo que destruye (fin de ámbito, temporal, ``free``) pasa por aquí.
        """
        try:
            self.call_function(bound[0], bound[1], [puntero], ln=ln, col=col)
        except Thrown as lanzado:
            error = DestructorThrewError(
                f"el __free__ de '{dueno}' lanzó "
                f"{format_value(lanzado.value)}: un destructor nunca puede "
                "lanzar. Si liberar puede fallar, registra el fallo y deja "
                "que el __free__ termine normalmente",
                ln=lanzado.ln or ln, col=lanzado.col or col,
            )
            if lanzado.ln:
                # la posición es la del 'throw', en el archivo del __free__
                self.set_error_unit(error, lanzado.unit)
            raise error from None

    def _destroy_by_type(self, valor, *, ln: int = 0, col: int = 0) -> None:
        """Destruye ``valor`` según su tipo concreto (el *drop glue* de ``Drop.by_type``).

        Su ``__free__`` si lo declara; si no, sus campos del último al primero;
        un bloque de ``mem``, sus celdas no vacías de la última a la primera.
        Con una pila explícita: una lista enlazada puede ser más larga que la
        pila de Python.
        """
        pendientes = [valor]
        while pendientes:
            v = pendientes.pop()
            if isinstance(v, StructValue):
                bound = self.image.hooks.get((v.type_name, self._free_kind, ""))
                if bound is not None:
                    self._destroy(bound, Pointer(Cell(v), mut=True),
                                   v.type_name, ln=ln, col=col)
                    continue
                # apilados en orden: el último campo sale primero
                for celda in v.fields.values():
                    if celda.state is CellState.LIVE:
                        pendientes.append(celda.value)
            elif isinstance(v, EnumValue):
                for celda in v.fields:
                    if celda.state is CellState.LIVE:
                        pendientes.append(celda.value)
            elif isinstance(v, Block):
                for celda in v.cells:
                    if celda.state is CellState.LIVE:
                        if celda.value is not None:
                            pendientes.append(celda.value)
                        celda.free()

    def destruir_global(self, globales: Frame, nombre: str, *,
                        ln: int = 0, col: int = 0) -> None:
        """Destruye la global ``nombre`` si sigue viva, y deja su celda liberada."""
        cell = globales.cells.get(nombre)
        if cell is None or cell.state is not CellState.LIVE:
            return
        if not self._has_destructor(cell.value):
            return
        self._destroy_by_type(cell.value, ln=ln, col=col)
        cell.free()
        if self.trace:
            self.emit(f"[mem] drop global '{nombre}' (fin del programa)")

    def _has_destructor(self, valor) -> bool:
        """¿Destruir ``valor`` por su tipo correría algún ``__free__``? (``owns_resources`` sobre el valor)

        Un puntero no es dueño; un bloque de ``mem`` solo cuenta dentro de un campo.
        """
        if not isinstance(valor, (StructValue, EnumValue)):
            return False
        pendientes = [valor]
        while pendientes:
            v = pendientes.pop()
            if isinstance(v, StructValue):
                if (v.type_name, self._free_kind, "") in self.image.hooks:
                    return True
                for celda in v.fields.values():
                    if celda.state is CellState.LIVE:
                        pendientes.append(celda.value)
            elif isinstance(v, EnumValue):
                for celda in v.fields:
                    if celda.state is CellState.LIVE:
                        pendientes.append(celda.value)
            elif isinstance(v, Block):
                for celda in v.cells:
                    if celda.state is CellState.LIVE and celda.value is not None:
                        pendientes.append(celda.value)
        return False

    def _register_temporary(self, valor, hook_ref, por_tipo: bool = False) -> None:
        """Apila un valor sin dueño para destruirlo al cerrar la sentencia, con su ``__free__`` o por su tipo."""
        if hook_ref.owner_type:
            self._temporales.append((valor, hook_ref))
        elif por_tipo:
            self._temporales.append((valor, None))

    def _invalidate(self, target, frame: Frame, *, ln: int, col: int) -> None:
        """Marca como movida la celda que nombra ``target`` (``move`` como sentencia o expresión)."""
        if target.WhichOneof("node") == "identifier":
            cell = frame.lookup(target.identifier.name, ln=ln, col=col)
            cell.move_out(ln=ln, col=col)
            if self.trace:
                self.emit(f"[mem] move '{cell.name}' (celda invalidada)  "
                          f"{ln}:{col}")
            return
        # 'move p.x': el campo tiene su propia celda y se marca ahí
        cell = self._local_path(target, frame)
        if cell is not None:
            cell.move_out(ln=ln, col=col)
            if self.trace:
                self.emit(f"[mem] move campo '{cell.name}' (celda invalidada)  "
                          f"{ln}:{col}")
            return
        # ruta dinámica ('move a[i].x'): solo se verifican sus lecturas, como
        # en memory_check
        self.eval_expr(target, frame)

    def _old_value_dies(self, cell, expr) -> None:
        """El valor viejo de un destino que posee muere al recibir otro (``Assignment.drops_old``); la celda no se libera."""
        if cell.state is CellState.LIVE and cell.value is not None:
            self._destroy_by_type(cell.value, ln=expr.ln, col=expr.col)
