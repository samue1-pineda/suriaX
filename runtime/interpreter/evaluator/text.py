"""El texto de un valor y la interpolación de f-strings."""

from __future__ import annotations

from typing import Any, List, Optional
from ..enviroment.environment import Frame
from ..values import EnumItem, EnumValue, StructValue, VariantCtor, format_value
from .formatting import _formatted, _string_repr
from .kinds import _KINDS_TEXT, _TK_CHAR, _TK_STR


class TextMixin:
    __slots__ = ()

    def _expr_interp(self, expr, frame: Frame) -> str:
        parts: List[str] = []
        for part in expr.interp.parts:
            if part.WhichOneof("part") == "text":
                parts.append(part.text)
            else:
                valor = self.eval_expr(part.expr, frame)
                tipo = (self.unit.module.types[part.expr.type_id]
                        if part.expr.type_id else None)
                texto = self._text_of_value(valor, tipo, self.unit, repr_=part.repr)
                if part.spec:
                    texto = _formatted(valor, tipo, texto, part.spec)
                parts.append(texto)
        return "".join(parts)

    # ------------------------------------------------------------------ #
    # un valor escrito con su TIPO: el nombre de una variante
    # ------------------------------------------------------------------ #
    def _text_of_value(self, valor: Any, tipo, unidad, *, repr_: bool = False,
               mapa: Optional[dict] = None) -> str:
        """``format_value`` sabiendo el tipo estático del valor.

        Un item de un enum estilo C es un entero en ejecución (``Color.Verde``
        vale 1, ``OK = 200`` vale 200): con el tipo se escribe su NOMBRE,
        igual que una variante con payload (``Circulo(2.5)``). La VM hace lo
        mismo con la tabla de nombres del MIR. Cuando el tipo estático no
        describe el valor (un ``T`` de un genérico), decide el valor:
        ver :meth:`_value_text`.

        Con ``repr_`` (``{x!r}``) se escribe la REPRESENTACION: una cadena con
        sus comillas y escapes, un ``char`` entre apostrofes y un enum con su
        tipo (``Color.Verde``). Un struct se escribe siempre asi, con sus
        campos en el orden declarado y cada uno en su representacion
        (``Punto{x: 1, nombre: "a"}``), como el ``str`` de Python que por
        defecto es el ``repr``.

        ``mapa`` lleva los parametros de tipo del struct que se esta
        escribiendo (``T`` -> ``(tipo, unidad)``): el campo ``T v`` de un
        ``Caja<Color>`` se escribe como un ``Color``.
        """
        if valor is None:
            return "null"
        if tipo is not None:
            global _KINDS_TEXT
            if _KINDS_TEXT is None:
                from compiler.hir.stubs import load_hir_pb2
                k = load_hir_pb2().TypeKind
                _KINDS_TEXT = (k.Value("ERROR"), k.Value("NULLABLE"), k.Value("NOMINAL"))
            error, nulable, nominal = _KINDS_TEXT
            while tipo.kind == error and tipo.HasField("inner"):
                tipo = tipo.inner
            if tipo.kind == nulable and tipo.HasField("inner"):
                tipo = tipo.inner
            if tipo.kind == nominal and mapa and not tipo.args and tipo.name in mapa:
                tipo, unidad = mapa[tipo.name]
                return self._text_of_value(valor, tipo, unidad, repr_=repr_)
            if repr_ and tipo.kind == _TK_STR:
                return _string_repr(valor, '"')
            if repr_ and tipo.kind == _TK_CHAR:
                return _string_repr(valor, "'")
            if tipo.kind != nominal:
                # un tipo concreto que no es nominal ('int', un puntero...)
                # manda: 'var int n = Color.VERDE;' escribe 1, no VERDE
                return format_value(valor)
            if tipo.kind == nominal:
                enum = self._enum_of(tipo.name, unidad)
                if enum is not None:
                    suya, decl = enum
                    prefijo = f"{decl.name}." if repr_ else ""
                    if isinstance(valor, int) and not isinstance(valor, bool):
                        for nombre, v in suya.enum_values[decl.name].items():
                            if v == valor and not isinstance(v, VariantCtor):
                                return prefijo + nombre
                    if isinstance(valor, EnumValue):
                        # un enum GENERICO ('Res<int, str>'): su payload 'T'
                        # se escribe como el argumento que lo sustituye
                        propio = {}
                        for param, arg in zip(decl.type_params, tipo.args):
                            if mapa and arg.kind == nominal and not arg.args \
                                    and arg.name in mapa:
                                propio[param] = mapa[arg.name]
                            else:
                                propio[param] = (arg, unidad)
                        for item in decl.items:
                            if item.name != valor.variant:
                                continue
                            if not item.payload_type_ids:
                                # variante SIN datos de un enum suma: su nombre
                                return prefijo + valor.variant
                            campos = [
                                self._text_of_value(c.value, suya.module.types[t], suya,
                                            repr_=repr_, mapa=propio)
                                for c, t in zip(valor.fields, item.payload_type_ids)]
                            return f"{prefijo}{valor.variant}({', '.join(campos)})"
                struct = self._struct_of(tipo.name, unidad)
                if struct is not None and isinstance(valor, StructValue):
                    suya, decl = struct
                    propio = {}
                    for param, arg in zip(decl.type_params, tipo.args):
                        if mapa and arg.kind == nominal and not arg.args \
                                and arg.name in mapa:
                            propio[param] = mapa[arg.name]
                        else:
                            propio[param] = (arg, unidad)
                    campos = []
                    for campo in decl.fields:
                        celda = valor.fields.get(campo.name)
                        texto = self._text_of_value(
                            celda.value if celda is not None else None,
                            suya.module.types[campo.type_id], suya,
                            repr_=True, mapa=propio)
                        campos.append(f"{campo.name}: {texto}")
                    corto = valor.type_name.rsplit(".", 1)[-1]
                    return f"{corto}{{{', '.join(campos)}}}"
        # el tipo estatico no describe el valor (es un 'T' de un generico, o
        # no hay tipo): lo dice el VALOR, que sabe de que tipo concreto es
        return self._value_text(valor, unidad, repr_)

    def _value_text(self, value: Any, unit, repr_: bool) -> str:
        """El texto de ``valor`` decidido por el VALOR y no por el tipo
        estatico (A08).

        Dentro de un generico, ``f"{x}"`` con ``x: T`` tiene a ``T`` como tipo
        estatico, y ``T`` no nombra ningun struct ni enum: el cuerpo es UNO
        para todas las instancias. Lo que si sabe de que tipo es, es el valor:
        un struct lleva su nombre, una variante su enum, y un item estilo C es
        un :class:`EnumItem`. Con eso se escribe EXACTAMENTE igual que con el
        tipo concreto: ``P{x: 3, s: "hi"}``, ``Dot``, ``VERDE``,
        ``Ok(ROJO)``. Los campos y el payload se escriben con el tipo que
        declara SU declaracion; si ese tipo es otra vez un parametro (un
        ``Caja<T>`` dentro de un generico), vuelve a decidir el valor.

        Lo que el valor NO distingue es un ``str`` de un ``char`` (aqui los
        dos son una cadena): ``{x!r}`` de un ``T`` primitivo sigue saliendo
        sin comillas, como antes."""
        if isinstance(value, EnumItem):
            return (f"{value.enum_of}." if repr_ else "") + value.variant
        if isinstance(value, EnumValue):
            enum = self._decl_of_value(self._enum_of, "_enums", value.enum_name, unit)
            if enum is not None:
                owner, decl = enum
                prefix = f"{decl.name}." if repr_ else ""
                for item in decl.items:
                    if item.name != value.variant:
                        continue
                    if not item.payload_type_ids:
                        return prefix + value.variant
                    fields_text = [
                        self._text_of_value(c.value, owner.module.types[t], owner,
                                    repr_=repr_)
                        for c, t in zip(value.fields, item.payload_type_ids)]
                    return f"{prefix}{value.variant}({', '.join(fields_text)})"
        if isinstance(value, StructValue):
            found = self._decl_of_value(self._struct_of, "_structs",
                                        value.type_name, unit)
            if found is not None:
                owner, decl = found
                fields_text = []
                for field in decl.fields:
                    cell = value.fields.get(field.name)
                    text = self._text_of_value(
                        cell.value if cell is not None else None,
                        owner.module.types[field.type_id], owner, repr_=True)
                    fields_text.append(f"{field.name}: {text}")
                short = value.type_name.rsplit(".", 1)[-1]
                return f"{short}{{{', '.join(fields_text)}}}"
        return format_value(value)

    def _decl_of_value(self, lookup, table: str, name: str, unit):
        """La declaracion del tipo que lleva un VALOR: la que resuelve
        ``lookup`` (como un tipo escrito en ``unit``) o, si no, la UNICA de
        cualquier unidad con ese nombre corto. Un valor creado dentro de una
        libreria lleva el nombre con que esa libreria lo declara, y el
        f-string que lo escribe puede estar en otra unidad. Con dos
        candidatas no se adivina: ``None``, y se escribe sin tipo."""
        found = lookup(name, unit)
        if found is not None:
            return found
        short = name.rsplit(".", 1)[-1]
        candidates = [v for (alias, n), v in getattr(self, table).items()
                      if n == short]
        return candidates[0] if len(candidates) == 1 else None
