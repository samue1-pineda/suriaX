"""Índices, miembros y miembros de un módulo."""

from __future__ import annotations

from typing import Any
from ..enviroment.environment import Frame
from ..errors import IndexOutOfRangeError, NotCallableError, UnsupportedNodeError
from ..hook.dispatch import hook_key
from ..memory.pointer import Pointer
from ..values import EnumNamespace, FunctionValue, Namespace, StructValue, format_value


class AccessMixin:
    __slots__ = ()

    def _expr_index(self, expr, frame: Frame) -> Any:
        node = expr.index
        base = self.eval_expr(node.obj, frame)
        idx = self.eval_expr(node.index, frame)
        # 'v[i]' sobre un tipo NOMINAL con hook __index__: despacha al hook
        # (v.gr. un vector de librería). El indexado crudo de puntero/bloque
        # sigue por _element_cell.
        # 's[i]' sobre una CADENA: nativo, igual que 'len(s)'. Una cadena es
        # inmutable y sus elementos son code points, asi que el indice cuenta
        # CARACTERES y no bytes — es lo mismo que cuenta 'len', y contar dos
        # cosas distintas con la misma cadena habria sido la trampa.
        if isinstance(base, str):
            if not isinstance(idx, int) or isinstance(idx, bool):
                raise IndexOutOfRangeError(
                    f"el indice de una cadena es un entero, no "
                    f"{format_value(idx)}", ln=expr.ln, col=expr.col)
            if idx < 0 or idx >= len(base):
                raise IndexOutOfRangeError(
                    f"indice {idx} fuera de la cadena (longitud {len(base)})",
                    ln=expr.ln, col=expr.col)
            return base[idx]
        despacho = self._index_hook(base, self._index_kind,
                                          ln=expr.ln, col=expr.col)
        if despacho is not None:
            bound, receptor = despacho
            return self.call_function(bound[0], bound[1], [receptor, idx],
                                      ln=expr.ln, col=expr.col)
        return self._element_cell(base, idx, ln=expr.ln, col=expr.col).read(
            ln=expr.ln, col=expr.col)

    def _index_hook(self, base: Any, kind: int, *, ln: int, col: int):
        """``(hook, receptor)`` si ``base[i]`` despacha a ``__index__`` /
        ``__index_set__``; ``None`` si es indexado crudo.

        Vale para el valor Y para un PUNTERO a una celda que lo contiene: la
        Semántica ya tipaba ``v[i]`` con ``v: Vector<T> ptr`` a través del
        hook (igual que ``v.len()`` se desreferencia solo), y el intérprete lo
        indexaba como memoria cruda — ``RT013: solo [0] es válido``. Con el
        puntero, el receptor que recibe el hook es el PROPIO puntero, así que
        ``__index_set__`` escribe en el original y no en una copia. Un puntero
        a un BLOQUE (``mem.reserve``) sigue siendo indexado crudo.
        """
        objetivo = base
        if isinstance(base, Pointer):
            objetivo = base.deref(ln=ln, col=col)
        if not isinstance(objetivo, StructValue):
            return None
        bound = self.image.hooks.get(hook_key(objetivo.type_name, kind))
        if bound is None:
            return None
        return bound, base

    def _expr_member(self, expr, frame: Frame) -> Any:
        node = expr.member
        if self._is_method_value(expr):
            return self._method_value(expr)
        base = self.eval_expr(node.obj, frame)
        if isinstance(base, Namespace):
            return self._namespace_member(base, node.member,
                                          ln=expr.ln, col=expr.col)
        if isinstance(base, EnumNamespace):
            value = base.items.get(node.member)
            if value is None:
                raise UnsupportedNodeError(
                    f"'{base.name}' no define '{node.member}'",
                    ln=expr.ln, col=expr.col,
                )
            return value
        return self._field_cell(base, node.member,
                                ln=expr.ln, col=expr.col).read(
                                    ln=expr.ln, col=expr.col)

    # ------------------------------------------------------------------ #
    # helpers
    # ------------------------------------------------------------------ #
    def _namespace_member(self, ns: Namespace, member: str, *,
                          ln: int, col: int) -> Any:
        unit = self.image.units.get(ns.alias)
        if unit is None:
            raise NotCallableError(
                f"la unidad '{ns.alias}' no está ligada en la imagen",
                ln=ln, col=col,
            )
        decl = unit.functions.get(member)
        if decl is not None:
            return FunctionValue(unit.alias, decl)
        cell = unit.globals_frame.try_lookup(member) if unit.globals_frame else None
        if cell is not None:
            return cell.read(ln=ln, col=col)
        # ...y si la unidad es el PADRE de un paquete, el miembro puede ser un
        # submódulo: son unidades hermanas calificadas ('IO' + 'IO.stdp'), no
        # declaraciones del padre. Una sola búsqueda en dict, sin listar nada.
        sub = self.image.units.get(f"{ns.alias}.{member}")
        if sub is not None:
            return Namespace(sub.alias)
        raise NotCallableError(
            f"'{ns.alias}' no expone '{member}' en runtime", ln=ln, col=col,
        )
