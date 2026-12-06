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

    def _text_of_value(self, valor: Any, tipo, unidad, *, repr_: bool = False,
               mapa: Optional[dict] = None) -> str:
        """``format_value`` sabiendo el tipo estático del valor: un item de enum se escribe por su nombre.

        Con ``repr_`` (``{x!r}``) una cadena lleva comillas y escapes, un
        ``char`` apóstrofes y un enum su tipo (``Color.Verde``); un struct se
        escribe siempre con sus campos en representación. ``mapa`` lleva los
        parámetros de tipo del struct que se escribe (``T`` -> ``(tipo,
        unidad)``). Si el tipo es un ``T`` de un genérico, decide
        :meth:`_value_text`.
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
                # un tipo concreto no nominal manda: 'var int n = Color.VERDE;' escribe 1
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
        # el tipo estático no describe el valor: decide el valor
        return self._value_text(valor, unidad, repr_)

    def _value_text(self, value: Any, unit, repr_: bool) -> str:
        """El texto de ``value`` decidido por el valor y no por el tipo estático (un ``T`` de un genérico).

        Sale igual que con el tipo concreto. El valor no distingue un ``str``
        de un ``char``: ``{x!r}`` de un ``T`` primitivo sale sin comillas.
        """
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
        """La declaración del tipo que lleva un valor: la que resuelve ``lookup`` o la única de cualquier unidad con ese nombre corto.

        Con dos candidatas no se adivina: ``None``.
        """
        found = lookup(name, unit)
        if found is not None:
            return found
        short = name.rsplit(".", 1)[-1]
        candidates = [v for (alias, n), v in getattr(self, table).items()
                      if n == short]
        return candidates[0] if len(candidates) == 1 else None
