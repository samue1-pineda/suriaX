"""Igualdad, orden y hash, con sus hooks."""

from __future__ import annotations

from typing import Any, Optional
from ..errors import UnsupportedNodeError
from ..hook.dispatch import hook_key
from ..memory.block import Block
from ..memory.pointer import Pointer
from ..values import EnumValue, FunctionValue, StructValue, format_value
from .hashing import _fnv1a, _splitmix64


class EqualityMixin:
    __slots__ = ()

    def _hash(self, valor: Any, expr) -> int:
        """El hash de un valor, igual al de la VM.

        ``int``/``bool``/item de enum: splitmix64; ``str``/``char``: FNV-1a
        de 64 bits sobre su UTF-8; struct o enum con payload: su ``__hash__``.
        """
        if isinstance(valor, bool) or (isinstance(valor, int)):
            return _splitmix64(int(valor))
        if isinstance(valor, str):
            return _fnv1a(valor.encode("utf-8"))
        if isinstance(valor, float):
            raise UnsupportedNodeError(
                "un 'float' no tiene hash: NaN no es igual a si mismo",
                ln=expr.ln, col=expr.col)
        if isinstance(valor, FunctionValue):
            # solo por un genérico ('hash(k)' con K un tipo función); fuera de
            # uno la Semántica lo rechaza (AST006)
            raise UnsupportedNodeError(
                f"un valor funcion ({format_value(valor)}) no tiene hash: no "
                "puede ser clave", ln=expr.ln, col=expr.col)
        tipo = getattr(valor, "type_name", None) or getattr(valor, "enum_name", None)
        bound = self.image.hooks.get(hook_key(tipo, self._hash_kind)) if tipo else None
        if bound is None:
            raise UnsupportedNodeError(
                f"'{tipo}' no define '__hash__'", ln=expr.ln, col=expr.col)
        return self.call_function(bound[0], bound[1], [valor],
                                  ln=expr.ln, col=expr.col)

    def _equal(self, left: Any, right: Any, expr) -> bool:
        """``a == b`` con igualdad de valor.

        Struct o enum con ``__eq__``: el hook; sin él, campo a campo con la
        igualdad de cada campo. Un puntero o un bloque compara la dirección,
        no lo apuntado. Primitivos y null: la igualdad de Python.
        """
        # camino rápido: el tipado fuerte garantiza que el otro lado es del mismo tipo
        tipo = type(left)
        if tipo is int or tipo is str or tipo is bool or tipo is float:
            return left == right
        if isinstance(left, StructValue):
            if not isinstance(right, StructValue) \
                    or left.type_name != right.type_name:
                return False
            eq = self._dispatch_eq(left.type_name, left, right, expr)
            if eq is not None:
                return eq
            return all(self._equal(celda.value, right.fields[nombre].value, expr)
                       for nombre, celda in left.fields.items()
                       if nombre in right.fields)
        if isinstance(left, EnumValue):
            if not isinstance(right, EnumValue) \
                    or left.enum_name != right.enum_name:
                return False
            eq = self._dispatch_eq(left.enum_name, left, right, expr)
            if eq is not None:
                return eq
            return left.variant == right.variant \
                and len(left.fields) == len(right.fields) \
                and all(self._equal(a.value, b.value, expr)
                        for a, b in zip(left.fields, right.fields))
        if isinstance(left, Pointer):
            return isinstance(right, Pointer) and left.cell is right.cell
        if isinstance(left, Block) or isinstance(right, Block) \
                or isinstance(right, (StructValue, EnumValue, Pointer)):
            return left is right
        return left == right

    def _dispatch_eq(self, tipo: str, left: Any, right: Any,
                     expr) -> Optional[bool]:
        """El ``__eq__`` de ``tipo`` sobre ``left``/``right``; ``None`` si el tipo no lo declara."""
        bound = self.image.hooks.get(hook_key(tipo, self._eq_kind))
        if bound is None:
            return None
        return bool(self.call_function(bound[0], bound[1], [left, right],
                                       ln=expr.ln, col=expr.col))

    def _dispatch_cmp(self, left: Any, right: Any, expr) -> int:
        """``a < b`` (y ``<=``, ``>``, ``>=``) entre valores de un tipo propio: el entero de su ``__cmp__``.

        La Semántica ya exigió el hook (AST006, SEM039): si falta, es un HIR ajeno y se dice con posición.
        """
        tipo = left.type_name if isinstance(left, StructValue) else left.enum_name
        otro = getattr(right, "type_name", None) or getattr(right, "enum_name", None)
        if otro != tipo:
            raise UnsupportedNodeError(
                f"comparación de orden entre '{tipo}' y '{otro}'",
                ln=expr.ln, col=expr.col)
        bound = self.image.hooks.get(hook_key(tipo, self._cmp_kind))
        if bound is None:
            raise UnsupportedNodeError(
                f"'{tipo}' no define '__cmp__': no se puede ordenar",
                ln=expr.ln, col=expr.col)
        resultado = self.call_function(bound[0], bound[1], [left, right],
                                       ln=expr.ln, col=expr.col)
        if type(resultado) is not int:
            raise UnsupportedNodeError(
                f"el '__cmp__' de '{tipo}' devolvió "
                f"'{format_value(resultado)}' y tiene que devolver un 'int'",
                ln=expr.ln, col=expr.col)
        return resultado
