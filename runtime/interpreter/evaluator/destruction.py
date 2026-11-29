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

    # ------------------------------------------------------------------ #
    # statements
    # ------------------------------------------------------------------ #
    def _exec_block(self, block, frame: Frame) -> None:
        if not block.drops:
            # camino rapido: la inmensa mayoria de los bloques no destruye
            # nada, y no deben pagar el 'try' ni la llamada extra.
            for stmt in block.statements:
                self.exec_stmt(stmt, frame)
            return
        try:
            for stmt in block.statements:
                self.exec_stmt(stmt, frame)
        finally:
            # 'finally' y no un simple final: el bloque tambien se cierra por
            # 'return', 'break', 'continue' y 'throw', y en todos esos casos
            # los valores mueren igual. Un drop que solo corriera en la salida
            # normal seria una fuga en cuanto hubiera un 'return' temprano.
            self._drop_scope(block, frame)

    def _drop_scope(self, block, frame: Frame) -> None:
        """Destruye los valores del bloque que sigan VIVOS.

        La lista de candidatos es estatica (la decidio la Semantica por el
        TIPO); lo que es dinamico es cuales siguen vivos. Esa pregunta no
        necesita maquinaria nueva: la celda ya lleva su estado, porque es la
        misma que hace cumplir el use-after-move y el use-after-free. Asi un
        'move' dentro de un 'if' sale correcto sin analisis de flujo — si la
        rama corrio, la celda esta MOVED y aqui no se toca.
        """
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
            # un dueño 'R?' que vale null no tiene nada que destruir: 'T?' es
            # un envoltorio y hereda la respuesta de lo que envuelve (A09).
            # Antes se llamaba al '__free__' CON null: RT004 si leía un campo,
            # o una destrucción contada de más.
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
                # un temporal 'R?' que vale null: nada que destruir (A09)
                continue
            self._destroy(bound, Pointer(Cell(valor), mut=True),
                           hook.owner_type)
            if self.trace:
                self.emit("[mem] drop temporal")

    def _destroy(self, bound, puntero, dueno: str, *,
                  ln: int = 0, col: int = 0) -> None:
        """Corre el ``__free__`` de ``dueno``. Si lanza, el programa termina
        con RT021: un destructor nunca puede lanzar.

        Los tres sitios que destruyen (fin de ambito, temporal, ``free``)
        pasan por aqui para que la regla no dependa de por donde murio el
        valor. Sin ella, un ``__free__`` que lanzaba durante el desenrollado
        REEMPLAZABA al ``throw`` en curso: el ``catch`` recibia el segundo y
        el primero se perdia sin rastro.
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
                # la posicion es la del 'throw', en el archivo del __free__
                self.set_error_unit(error, lanzado.unit)
            raise error from None

    def _destroy_by_type(self, valor, *, ln: int = 0, col: int = 0) -> None:
        """DESTRUIR POR TIPO (el 'drop glue'): ``valor`` muere, y lo que
        corre lo decide su tipo CONCRETO, que aqui se lee del valor.

        La misma regla con que el frontend aplana los drops de un tipo que
        conoce (``resolution/drops.py: _flatten_drops``), para lo que el frontend no
        puede aplanar (``Drop.by_type``):

        - si el tipo declara ``__free__``, corre ese, y se hace cargo de sus
          campos;
        - si no, sus campos, del ultimo al primero;
        - un BLOQUE de ``mem`` (el de un campo, o uno que se suelta) destruye
          sus celdas no vacias, de la ultima a la primera, y las deja
          liberadas.

        Con una PILA y no con recursion: una lista enlazada de bloques puede
        ser larga, y la pila de Python no.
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
                # apilados en orden: el ULTIMO campo sale primero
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
        """Destruye la variable global ``nombre`` al terminar el programa (la
        llama ``interpreter._destroy_globals``, en orden inverso).

        Una global movida (``return move g;``) o ya liberada no tiene nada que
        destruir: es la misma pregunta al estado de la celda que se hace al
        cerrar un bloque. Tras destruirla, la celda queda LIBERADA: si el
        destructor de otra global la leyera después, es un uso tras ``free``
        que se dice, no un valor muerto que se lee en silencio."""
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
        """¿Destruir ``valor`` por su tipo correría algún ``__free__``?

        Es la pregunta de ``type_service.owns_resources`` hecha sobre el valor
        y no sobre el tipo, porque al terminar el programa el intérprete no
        tiene la lista que el frontend arma para un bloque. Recorre lo mismo
        que ``_destroy_by_type``: un puntero no es dueño (no se sigue) y un
        bloque de ``mem`` solo cuenta dentro de un campo (es el almacenamiento
        de un contenedor); en una variable es un puntero."""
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
        """Apila un valor sin dueno para destruirlo al cerrar la sentencia:
        con su ``__free__``, o POR SU TIPO (``hook`` None)."""
        if hook_ref.owner_type:
            self._temporales.append((valor, hook_ref))
        elif por_tipo:
            self._temporales.append((valor, None))

    def _invalidate(self, target, frame: Frame, *, ln: int, col: int) -> None:
        """Marca como MOVIDA la celda que nombra ``target``.

        La comparten la sentencia y la expresión: las dos transfieren, y que
        el drop del bloque respete la transferencia no puede depender de en
        qué posición se escribió el ``move``.
        """
        if target.WhichOneof("node") == "identifier":
            cell = frame.lookup(target.identifier.name, ln=ln, col=col)
            cell.move_out(ln=ln, col=col)
            if self.trace:
                self.emit(f"[mem] move '{cell.name}' (celda invalidada)  "
                          f"{ln}:{col}")
            return
        # forma compuesta ('move p.x'): el CAMPO tiene su propia celda, asi
        # que la transferencia se marca ahi. Sin esto el drop del bloque
        # bajaria a ese campo y destruiria lo que ya se habia entregado.
        cell = self._local_path(target, frame)
        if cell is not None:
            cell.move_out(ln=ln, col=col)
            if self.trace:
                self.emit(f"[mem] move campo '{cell.name}' (celda invalidada)  "
                          f"{ln}:{col}")
            return
        # ruta dinamica ('move a[i].x'): sus lecturas si se verifican; el
        # rastreo fino queda para el MIR (mismo criterio que memory_check).
        self.eval_expr(target, frame)

    def _old_value_dies(self, cell, expr) -> None:
        """El valor que tenia un destino que POSEE muere al recibir otro
        (``Assignment.drops_old``). Una celda vacia, movida o liberada no
        tiene nada que destruir. La celda NO se libera: se escribe ya."""
        if cell.state is CellState.LIVE and cell.value is not None:
            self._destroy_by_type(cell.value, ln=expr.ln, col=expr.col)
