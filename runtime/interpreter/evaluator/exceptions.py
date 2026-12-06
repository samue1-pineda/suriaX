"""throw, try/catch/finally y expect."""

from __future__ import annotations

from typing import Any
from ..enviroment.environment import Frame
from ..errors import ExcepcionDelPrograma, FinallyThrewError
from ..hook.dispatch import type_key
from ..memory.pointer import Cell
from ..values import EnumValue, StructValue, copy_on_bind, format_value
from .kinds import _ERROR_KIND, _NOMINAL_KIND, _TK_BOOL, _TK_CHAR, _TK_FLOAT, _TK_INT, _TK_NOMINAL, _TK_STR
from .signals import ExpectFallido, Thrown, _Break, _Continue, _Return


class ExceptionsMixin:
    __slots__ = ()

    def _stmt_throw(self, stmt, frame: Frame) -> None:
        expr = stmt.throw_stmt.value
        value = self.eval_expr(expr, frame)
        tipo = self._type_of(expr)
        if self._is_unknown(tipo):
            # 'throw e;' en un 'catch (e)' relanza con el tipo con que llegó
            if expr.WhichOneof("node") == "identifier":
                tipo = frame.lanzado(expr.identifier.name) or tipo
        if expr.WhichOneof("node") not in self._NEW_KINDS and \
                expr.WhichOneof("node") != "move_expr":
            # el 'catch' recibe una copia, como un 'return'
            value = copy_on_bind(value)
        if self._user_call is not None and self._is_stdlib(self.unit):
            raise self._thrown_at_user_call(value, tipo)
        raise Thrown(value, ln=stmt.ln, col=stmt.col, tipo=tipo)

    def _thrown_at_user_call(self, value, tipo) -> "Thrown":
        """Un ``throw`` de la stdlib, situado en la llamada del programa que entró en ella.

        Una excepción con ``linea``/``columna`` en 0 recibe esa misma posición;
        una distinta de 0 no se toca.
        """
        caller, ln, col = self._user_call
        if isinstance(value, StructValue):
            line = value.fields.get("linea")
            column = value.fields.get("columna")
            if line is not None and column is not None \
                    and line.value == 0 and column.value == 0:
                line.write(ln)
                column.write(col)
        return Thrown(value, ln=ln, col=col, tipo=tipo, unit=caller)

    @staticmethod
    def _is_unknown(tipo) -> bool:
        """¿Es la clave del tipo 'error' a secas (lo que no se sabe)?"""
        global _ERROR_KIND
        if _ERROR_KIND is None:
            from compiler.hir.stubs import load_hir_pb2
            _ERROR_KIND = load_hir_pb2().TypeKind.Value("ERROR")
        return tipo is None or (tipo[0] == _ERROR_KIND and tipo[3] is None)

    def _stmt_expect(self, stmt, frame: Frame) -> None:
        """``expect (condicion) [bloque]``: si no se cumple, la prueba termina
        (:class:`ExpectFallido`); si se cumple, corre su bloque y sigue."""
        node = stmt.expect_stmt
        previo = (self._expect_expr, self._expect_valores)
        self._expect_expr, self._expect_valores = node.condition, None
        try:
            cumple = self.eval_expr(node.condition, frame)
            valores = self._expect_valores
        finally:
            self._expect_expr, self._expect_valores = previo
        if not cumple:
            raise ExpectFallido(node.text, ln=stmt.ln, col=stmt.col, valores=valores)
        if node.HasField("body"):
            self._exec_block(node.body, Frame(parent=frame))

    def _stmt_try(self, stmt, frame: Frame) -> None:
        node = stmt.try_stmt
        if not node.HasField("finally_block"):
            self._try_catch(stmt, frame)
            return
        # 'finally' corre al salir por cualquier camino, salvo un RT: ese
        # termina el programa
        try:
            self._try_catch(stmt, frame)
        except (Thrown, ExcepcionDelPrograma) as en_vuelo:
            self._run_finally(stmt, frame, en_vuelo)
            raise
        except (_Return, _Break, _Continue, ExpectFallido):
            # un 'expect' fallido no lo atrapa nadie, pero el 'finally' corre
            self._run_finally(stmt, frame, None)
            raise
        self._run_finally(stmt, frame, None)

    def _run_finally(self, stmt, frame: Frame, en_vuelo) -> None:
        """El bloque ``finally``; si lanza mientras ``en_vuelo`` ya viajaba, RT022."""
        bloque = stmt.try_stmt.finally_block
        if en_vuelo is None:
            self._exec_block(bloque, Frame(parent=frame))
            return
        try:
            self._exec_block(bloque, Frame(parent=frame))
        except (Thrown, ExcepcionDelPrograma) as otra:
            primera = en_vuelo if isinstance(en_vuelo, Thrown) \
                else self._as_thrown(en_vuelo)
            segunda = otra if isinstance(otra, Thrown) else self._as_thrown(otra)
            error = FinallyThrewError(
                f"el 'finally' lanzó {format_value(segunda.value)} mientras ya "
                f"viajaba {format_value(primera.value)}: un 'finally' no puede "
                "lanzar durante un desenrollado. Si limpiar puede fallar, "
                "registra el fallo y deja que el 'finally' termine",
                ln=segunda.ln or stmt.ln, col=segunda.col or stmt.col,
            )
            if segunda.ln:
                self.set_error_unit(error, segunda.unit)
            raise error from None

    def _try_catch(self, stmt, frame: Frame) -> None:
        node = stmt.try_stmt
        # el depurador cuenta los 'try' para saber si alguien espera un error
        vigila = self.depurador is not None and len(node.catches) > 0
        try:
            if vigila:
                self.depurador.entra_try()
            try:
                self._exec_block(node.try_block, Frame(parent=frame))
            finally:
                if vigila:
                    self.depurador.sale_try()
        except (Thrown, ExcepcionDelPrograma) as fallo:
            # una EXCxxx entra por las mismas ramas que un 'throw'; si ninguna
            # la acepta, se relanza la original con su código
            thrown = fallo if isinstance(fallo, Thrown) \
                else self._as_thrown(fallo)
            for rama in node.catches:
                if not self._catches(rama, thrown):
                    continue
                # el binding vive solo en el scope de la rama
                catch_frame = Frame(parent=frame)
                catch_frame.define(rama.name,
                                   Cell(thrown.value, name=rama.name))
                catch_frame.lanzados = {rama.name: thrown.tipo}
                if self.trace:
                    self.emit(f"[err] catch '{rama.name}' = "
                              f"{format_value(thrown.value)}  "
                              f"{stmt.ln}:{stmt.col}")
                self._exec_block(rama.block, catch_frame)
                return
            # ninguna rama lo acepta: sigue propagándose
            raise

    @staticmethod
    def _as_thrown(fallo: ExcepcionDelPrograma) -> "Thrown":
        """La excepción del runtime como ``excepciones.<Tipo>{mensaje, linea, columna}``, con su clave canónica."""
        global _NOMINAL_KIND
        if _NOMINAL_KIND is None:
            from compiler.hir.stubs import load_hir_pb2
            _NOMINAL_KIND = load_hir_pb2().TypeKind.Value("NOMINAL")
        nombre = f"excepciones.{fallo.tipo_excepcion}"
        valor = StructValue(nombre, {
            "mensaje": Cell(fallo.message, name="mensaje"),
            "linea": Cell(fallo.ln, name="linea"),
            "columna": Cell(fallo.col, name="columna"),
        })
        return Thrown(valor, ln=fallo.ln, col=fallo.col,
                      tipo=(_NOMINAL_KIND, nombre, False, None, ()),
                      unit=fallo.unit)

    def _catches(self, rama, thrown: "Thrown") -> bool:
        """¿La rama ``catch`` acepta lo que se lanzó?

        Sin tipo, cualquiera; con tipo, se compara el tipo estático del valor
        lanzado con el de la rama, entero y canónico, como la VM. Si el HIR no
        trae el tipo, queda la prueba dinámica (:meth:`_is_of_type`).
        """
        if not rama.HasField("type"):
            return True
        esperado = type_key(rama.type)
        if thrown.tipo is not None and esperado is not None:
            return thrown.tipo == esperado
        return self._is_of_type(thrown.value, rama.type)

    def _is_of_type(self, valor: Any, tipo) -> bool:
        """¿``valor`` es del tipo ``tipo``? Prueba dinámica, solo para un ``catch`` sin tipo en el HIR."""
        kind = tipo.kind
        if kind == _TK_NOMINAL:
            nombre = tipo.name.rsplit(".", 1)[-1]
            if isinstance(valor, StructValue):
                return valor.type_name.rsplit(".", 1)[-1] == nombre
            if isinstance(valor, EnumValue):
                return valor.enum_name.rsplit(".", 1)[-1] == nombre
            return False
        if kind == _TK_INT:
            return isinstance(valor, int) and not isinstance(valor, bool)
        if kind == _TK_STR:
            return isinstance(valor, str)
        if kind == _TK_BOOL:
            return isinstance(valor, bool)
        if kind == _TK_FLOAT:
            return isinstance(valor, float)
        if kind == _TK_CHAR:
            return isinstance(valor, str) and len(valor) == 1
        return False
