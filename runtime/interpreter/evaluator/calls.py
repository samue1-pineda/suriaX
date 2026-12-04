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

    # ------------------------------------------------------------------ #
    # funciones
    # ------------------------------------------------------------------ #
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
                # un bloque POSEE sus celdas no vacias: soltarlo las destruye
                # (las que se sacaron con 'mem.take' o 'mem.move' ya no estan).
                # Las celdas las marca liberadas el intrinseco.
                for celda in reversed(args[0].cells):
                    if celda.state is CellState.LIVE and celda.value is not None:
                        self._destroy_by_type(celda.value, ln=ln, col=col)
            try:
                return native(*args)
            except SuriaXRuntimeError as exc:
                # el host no sabe desde dónde lo llamaron: la posición es la
                # del sitio de llamada, igual que en la VM
                raise exc.ubicar(ln, col)

        if self.trace_exec:
            self.emit(f"[call] {decl.name}("
                      f"{', '.join(format_value(a) for a in args)})  {ln}:{col}")
        self.depth += 1

        frame = Frame(parent=unit.globals_frame)
        # ¿esta llamada CRUZA del codigo del usuario a la stdlib? Entonces su
        # posicion es la que llevara una excepcion lanzada ahi dentro (H03).
        previous_user_call = self._user_call
        if self._is_stdlib(unit) and not self._is_stdlib(self.unit):
            self._user_call = (self.unit, ln, col)
        for param, value in zip(decl.params, args):
            # Semántica de VALOR: el llamado recibe SU copia, así que mutar
            # un parámetro no toca lo del llamador. Un parámetro declarado
            # 'ptr' NO se copia: un puntero es un préstamo, y copiarlo
            # rompería justo lo que existe para permitir — que un hook o un
            # método muten el receptor. Lo decide el TIPO DECLARADO, que es
            # quien lo dice en el lenguaje.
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
            # El cuerpo corre en el MISMO marco que los parámetros: la
            # Semántica los declara en el mismo scope FUNCTION (un local no
            # puede llamarse como un parámetro), y los drops del cuerpo
            # incluyen los parámetros que la función posee. Con un marco hijo,
            # '_drop_scope' no los encontraba y no se destruían nunca.
            self._exec_block(decl.body, frame)
        except _Return as ret:
            result = ret.value
            devolvio = True
        except RecursionError:
            # La pila de Python se agotó: el PROGRAMA anidó demasiadas
            # llamadas. Se convierte aquí, en el marco donde ocurrió, para
            # reportar la llamada y la profundidad. Si construir el error
            # vuelve a agotar la pila, el marco de arriba (con más margen)
            # atrapa ese RecursionError y lo convierte él: siempre sale un
            # RT019, nunca un traceback.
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
        # Caerse por el final de una función con tipo de retorno entregaba
        # 'null' en silencio. El tipo de retorno viaja en el HIR, así que aquí
        # se sabe que faltaba un valor.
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
        """Ejecuta una ``lambda`` con ``args``, como una ``fn``: sus
        parametros en un marco propio (con la misma semantica de valor), su
        cuerpo, sus drops y su ``return``. Lo distinto es el PADRE del marco:
        el de donde se escribio, asi que lo que lee del entorno (sus
        capturas) lo encuentra vivo y sin copiar."""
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
        """``value`` ligado a algo declarado de tipo ``type_id``: un
        :class:`EnumItem` que entra en un ``int`` (``var int n =
        Color.VERDE;``) deja de ser el item y es el entero. Si no, un
        generico que recibiera ``n`` lo escribiria como ``VERDE`` (A08)."""
        if type(value) is EnumItem and type_id:
            types = unit.module.types
            if type_id < len(types) and types[type_id].kind == _TK_INT:
                return int(value)
        return value

    @staticmethod
    def _is_borrow(unit, param) -> bool:
        """¿El parámetro está declarado como puntero (un préstamo)?

        El pool de tipos es de la UNIDAD, igual que en el retorno: se resuelve
        contra la unidad donde vive la función, no contra la del llamador.
        """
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
        """¿``decl`` declara un tipo de retorno distinto de ``void``?

        El pool de tipos es de la UNIDAD, así que el ``type_id`` se resuelve
        contra el de la unidad donde vive la función — no contra el del
        llamador. Resolverlo en la unidad equivocada daba a ``printf`` de
        ``IO.stdpf`` un tipo de retorno que no era el suyo.

        El índice 0 del pool es "sin tipo" y ``void`` es un tipo con nombre:
        los dos significan "no hay valor que devolver", pero por motivos
        distintos, así que se preguntan los dos.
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

    #: las expresiones que producen un valor NUEVO, que es de la llamada que
    #: lo recibe: si un argumento posterior lanza, nadie lo recibio y muere.
    _FRESH_KINDS = frozenset(("struct_literal", "call", "move_expr", "cast_expr"))

    #: las expresiones cuyo valor NADIE MAS tiene: un literal recien creado y
    #: el resultado de una llamada (que ya es una copia o algo transferido:
    #: ver '_stmt_return'; los intrinsecos entregan valores nuevos o sacados
    #: con 'mem.take'). Ligarlas no necesita otra copia, y copiar un 'Vector'
    #: copia su bloque entero: 'var Vector<int> c = v.get(0);' lo copiaba DOS
    #: veces.
    _NEW_KINDS = frozenset(("struct_literal", "call"))

    def _bound_value(self, expr, valor):
        """El valor que se LIGA a un nombre, a un campo o a un elemento:
        una copia, salvo que sea nuevo (``_NEW_KINDS``)."""
        if expr.WhichOneof("node") in self._NEW_KINDS:
            return valor
        return copy_on_bind(valor)

    def _arguments(self, exprs, frame: Frame) -> list:
        """Los valores de ``exprs``, en orden. Si uno LANZA, los ya evaluados
        que eran nuevos (un literal, un resultado, un ``move``) se destruyen
        por su tipo antes de seguir: ``usa(R{...}, falla())`` no le entrega el
        ``R`` a nadie. Es lo que hace la VM con sus temporales frescos."""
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
