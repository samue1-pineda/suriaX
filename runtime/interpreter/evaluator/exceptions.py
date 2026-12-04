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
            # 'catch (e) { ...; throw e; }': el tipo de 'e' no se sabe al
            # compilar, pero el valor LLEGÓ con uno. Se relanza con ese —como
            # 'raise' en Python— para que un 'catch (T x)' de más arriba lo
            # siga reconociendo. Antes se relanzaba como "error" y caía en la
            # rama equivocada.
            if expr.WhichOneof("node") == "identifier":
                tipo = frame.lanzado(expr.identifier.name) or tipo
        if expr.WhichOneof("node") not in self._NEW_KINDS and \
                expr.WhichOneof("node") != "move_expr":
            # lo lanzado lo recibe el 'catch' por VALOR, como un 'return': una
            # copia. Sin ella 'throw g;' le daba al 'catch' la global misma.
            value = copy_on_bind(value)
        if self._user_call is not None and self._is_stdlib(self.unit):
            raise self._thrown_at_user_call(value, tipo)
        raise Thrown(value, ln=stmt.ln, col=stmt.col, tipo=tipo)

    def _thrown_at_user_call(self, value, tipo) -> "Thrown":
        """Un ``throw`` de la STDLIB, situado en la llamada del programa que
        entro en ella (H03): la linea de ``vector.libsrx`` no le dice nada a
        quien llamo a ``v.get(9)``, y sin atrapar el error tiene que nombrar
        SU linea. Si lo lanzado es una excepcion con posicion
        (``linea``/``columna``) que la libreria dejo en 0 porque no la conoce
        (``IndiceFueraDeRango`` de ``Vector``), se rellena con la misma. Una
        posicion distinta de 0 ya la puso quien la sabia (un ``catch`` que
        relanza): no se toca."""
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
        # 'finally': corre al salir por CUALQUIER camino. Los errores
        # fatales (RTxxx que no son del programa) no lo corren: terminan el
        # programa, como un proceso que muere.
        try:
            self._try_catch(stmt, frame)
        except (Thrown, ExcepcionDelPrograma) as en_vuelo:
            self._run_finally(stmt, frame, en_vuelo)
            raise
        except (_Return, _Break, _Continue, ExpectFallido):
            # un 'expect' fallido sale como un salto: no lo atrapa nadie,
            # pero el 'finally' corre
            self._run_finally(stmt, frame, None)
            raise
        self._run_finally(stmt, frame, None)

    def _run_finally(self, stmt, frame: Frame, en_vuelo) -> None:
        """El bloque ``finally``. Si lanza mientras ``en_vuelo`` ya viajaba,
        el programa termina con RT022: el ``catch`` de afuera solo puede
        recibir una excepcion, y la primera se perderia sin rastro."""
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
        # el depurador cuenta los 'try' que pueden atrapar algo: asi sabe,
        # cuando se lanza un error, si alguien lo espera.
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
            # una excepcion del runtime (EXCxxx) entra por las MISMAS ramas
            # que un 'throw': se convierte aqui, en el unico sitio que sabe
            # que alguien quiere atraparla. Si ninguna rama la acepta, el
            # 'raise' de abajo relanza la ORIGINAL y conserva su codigo.
            thrown = fallo if isinstance(fallo, Thrown) \
                else self._as_thrown(fallo)
            for rama in node.catches:
                if not self._catches(rama, thrown):
                    continue
                # el binding de la rama vive SOLO en el scope de su bloque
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
            # ninguna rama sabe manejarlo: sigue propagandose. Es lo que hace
            # util filtrar por tipo — un 'catch' que no entiende el fallo no
            # se lo queda.
            raise

    @staticmethod
    def _as_thrown(fallo: ExcepcionDelPrograma) -> "Thrown":
        """La excepcion del runtime como el valor que la libreria
        ``excepciones`` declara: ``excepciones.DivisionPorCero{mensaje,
        linea, columna}``. La clave de tipo es la CANONICA (la del export de
        la libreria), la misma que el HIR escribe en un ``catch
        (exc.DivisionPorCero e)`` aunque el import use otro alias."""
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

        Sin tipo declarado, cualquiera. Con tipo, se compara el tipo ESTATICO
        del valor lanzado —el que la Semántica anotó en la expresión del
        ``throw`` y viaja en el HIR— con el de la rama, entero y canónico. Es
        lo que hace la VM de C++ (una etiqueta por tipo).

        Antes se miraba el VALOR en ejecución, y eso confundía dos cosas: un
        ``char`` es aquí una cadena de longitud 1, así que ``catch (str s)``
        atrapaba un ``char`` y ``catch (char c)`` atrapaba ``"y"``; y un tipo
        nominal se comparaba por su nombre CORTO, así que ``catch (b.Error e)``
        atrapaba un ``a.Error`` de otra librería.

        Si el HIR no trae el tipo (``type_id`` 0), queda la prueba dinámica
        de antes como respaldo.
        """
        if not rama.HasField("type"):
            return True
        esperado = type_key(rama.type)
        if thrown.tipo is not None and esperado is not None:
            return thrown.tipo == esperado
        return self._is_of_type(thrown.value, rama.type)

    def _is_of_type(self, valor: Any, tipo) -> bool:
        """¿``valor`` es del tipo ``tipo``? (prueba DINAMICA, solo para catch)

        Es la unica parte del intérprete que pregunta el tipo de un valor: en
        todo lo demas el frontend ya decidió. Aqui no puede, porque lo que
        lanzo el ``throw`` se sabe en ejecucion.
        """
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
