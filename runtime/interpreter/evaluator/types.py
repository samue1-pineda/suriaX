"""Tipos en ejecución: cast, enums, byte, el struct o enum de un valor."""

from __future__ import annotations

from typing import Any
from .. import intrinsics
from ..enviroment.environment import Frame
from ..errors import ConversionError, InvalidCastRuntimeError, SuriaXRuntimeError
from ..hook.dispatch import type_key
from ..values import EnumItem, format_value
from .kinds import _SK_ENUM, _TK_BOOL, _TK_BYTE, _TK_CHAR, _TK_FLOAT, _TK_INT, _TK_NOMINAL, _TK_STR


class TypesMixin:
    __slots__ = ()

    def _struct_of(self, nombre: str, unidad):
        """La declaración del struct que nombra un tipo canónico (como :meth:`_enum_of`)."""
        if self._structs is None:
            self._structs = {}
            for u in [self.image.main, *self.image.units.values()]:
                for d in u.module.items:
                    if d.WhichOneof("node") == "struct_decl":
                        self._structs[(u.alias, d.struct_decl.name)] = (u, d.struct_decl)
        if "." in nombre:
            prefijo, suelto = nombre.rsplit(".", 1)
            for (alias, n), valor in self._structs.items():
                if n == suelto and (alias == prefijo or alias.endswith("." + prefijo)):
                    return valor
            return None
        return (self._structs.get((unidad.alias, nombre))
                or self._structs.get((self.image.main.alias, nombre)))

    def _enum_of(self, nombre: str, unidad):
        """La declaración del enum que nombra un tipo canónico.

        Suelto es de la unidad que lo usa (o del main); ``alias.Nombre`` es de
        esa librería (último tramo del alias, como el MIR).
        """
        if self._enums is None:
            self._enums = {}
            for u in [self.image.main, *self.image.units.values()]:
                for d in u.module.items:
                    if d.WhichOneof("node") == "enum_decl":
                        self._enums[(u.alias, d.enum_decl.name)] = (u, d.enum_decl)
        if "." in nombre:
            prefijo, suelto = nombre.rsplit(".", 1)
            for (alias, n), valor in self._enums.items():
                if n == suelto and (alias == prefijo or alias.endswith("." + prefijo)):
                    return valor
            return None
        return (self._enums.get((unidad.alias, nombre))
                or self._enums.get((self.image.main.alias, nombre)))

    def _expr_cast(self, expr, frame: Frame) -> Any:
        node = expr.cast_expr
        value = self.eval_expr(node.value, frame)
        kind = node.type.kind

        # conversiones NATIVAS entre primitivos (misma tabla que SEM016)
        if kind == _TK_INT:
            if isinstance(value, str):  # char -> int
                return ord(value)
            if isinstance(value, (bool, float, int)):
                return int(value)
        elif kind == _TK_FLOAT and isinstance(value, (int, float)):
            return float(value)
        elif kind == _TK_CHAR and isinstance(value, int):
            # un 'char' es un escalar de Unicode: 0..0x10FFFF sin los
            # sustitutos 0xD800..0xDFFF
            if not 0 <= value <= 0x10FFFF or 0xD800 <= value <= 0xDFFF:
                raise ConversionError(
                    f"{value} no es un carácter: un 'char' va de 0 a 1114111 "
                    "(0x10FFFF), sin 55296..57343 (0xD800..0xDFFF)",
                    ln=expr.ln, col=expr.col)
            return chr(value)
        elif kind == _TK_BOOL and isinstance(value, bool):
            return value
        elif kind == _TK_BYTE and isinstance(value, int) and not isinstance(value, bool):
            return value & 0xFF   # trunca (modulo 256), como la VM
        elif kind == _TK_STR and isinstance(value, (str, bool, int, float)):
            # el mismo texto que un f-string: 'cast<str>(true)' == f"{true}"
            return value if isinstance(value, str) else format_value(value)

        # '__cast__' se busca por el par (origen estático, destino): un tipo
        # puede declarar varias conversiones y el HookRef no las distingue.
        # Hacia un enum sin payload el valor ya es el entero: va antes de la
        # tabla para no exigir un '__cast__' que no haría nada.
        if self._is_enum(node.type) and isinstance(value, int) \
                and not isinstance(value, bool):
            # salvo darle su nombre, para que un genérico escriba 'VERDE'
            return self._enum_item_of(node.type.name, value)

        destino = type_key(node.type)
        bound = self.image.casts.get((self._type_of(node.value), destino))
        if bound is not None:
            # un '__cast__' prototipo lo resuelve el host por el tipo destino:
            # todos se llaman '__cast__', así que no sirve el registro por nombre
            if not bound[1].HasField("body"):
                nativa = intrinsics.lookup_cast(node.type.name)
                if nativa is not None:
                    try:
                        return nativa(value)
                    except SuriaXRuntimeError as exc:
                        raise exc.ubicar(expr.ln, expr.col)
            return self.call_function(bound[0], bound[1], [value],
                                      ln=expr.ln, col=expr.col)
        raise InvalidCastRuntimeError(
            f"sin conversión registrada para este par (valor: "
            f"{format_value(value)})", ln=expr.ln, col=expr.col,
        )

    def _is_enum(self, tipo) -> bool:
        """¿``tipo`` nombra un enum sin payload de la unidad activa? (según ``Module.symbols.types``)"""
        if tipo.kind != _TK_NOMINAL or not tipo.name:
            return False
        sym = self.unit.module.symbols.types.get(tipo.name)
        if sym is None or sym.kind != _SK_ENUM:
            return False
        # con payload el enum es un tipo suma: sus valores no son enteros.
        return not any(m.param_types for m in sym.members.values())

    def _enum_item_of(self, name: str, value: int) -> int:
        """El :class:`EnumItem` de valor ``value`` del enum ``name``, o el mismo entero si ninguno vale eso."""
        enum = self._enum_of(name, self.unit)
        if enum is not None:
            owner, decl = enum
            for item in owner.enum_values.get(decl.name, {}).values():
                if isinstance(item, EnumItem) and item == value:
                    return item
        return value

    def _is_byte(self, expr) -> bool:
        """¿El tipo estatico de ``expr`` es ``byte``?"""
        if not expr.type_id:
            return False
        return self.unit.module.types[expr.type_id].kind == _TK_BYTE

    def _type_of(self, expr):
        """Clave del tipo estático de ``expr`` en el pool de la unidad activa (``None`` sin tipo anotado)."""
        if not expr.type_id:
            return None
        return type_key(self.unit.module.types[expr.type_id])
