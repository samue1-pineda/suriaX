"""Instancias de un genérico: parámetros, sustitución y registro de lo que copia u ordena."""

from __future__ import annotations

import os
from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional
from ... import type_service
from ...symbol_table import Symbol, SymbolKind
from ..node_utils import _text_of
from ..type_utils import _core, _map_by_receiver


class InstancesMixin:
    __slots__ = ()

    def _generic_params(self) -> frozenset:
        """Los parametros de tipo que ve el cuerpo en curso: los suyos, los de
        su ``@impl`` y los del RECEPTOR generico (``hook fn __index__(Vector<T>
        ptr self, ...)`` nombra ``T`` sin declararlo: es el de ``Vector``)."""
        return self._generics_of(self.ctx.current_fn)

    def _generics_of(self, fn) -> frozenset:
        """:meth:`_generic_params` de una funcion cualquiera (no solo la que se
        esta resolviendo): la firma se enlaza antes que el cuerpo."""
        if fn is None:
            return frozenset()
        nombres = set(fn.type_params or ()) | \
            set(getattr(fn, "impl_type_params", None) or ())
        receptor = _core(fn.params[0].restype) if fn.params else None
        if receptor is not None and receptor.kind is TypeKind.NOMINAL:
            for arg in receptor.args:
                if arg.kind is TypeKind.NOMINAL and not arg.args and arg.name:
                    # un parametro de tipo se declara como un tipo OPACO del
                    # archivo (collect._declare_type_params)
                    simbolo = self.ctx.scope.resolve_type(arg.name)
                    if simbolo is not None and simbolo.kind is SymbolKind.TYPE:
                        nombres.add(arg.name)
        return frozenset(nombres)

    # ------------------------------------------------------------------ #
    # copias en un generico (SEM038)
    # ------------------------------------------------------------------ #
    def _record_copy(self, tipo: Optional[Type], valor) -> None:
        """El cuerpo en curso COPIA un valor de ``tipo`` (que nombra un
        parametro de tipo). Si eso esta mal lo decide cada instancia."""
        fn = self.ctx.current_fn
        if fn is None or tipo is None:
            return
        archivo = os.path.basename(self.ctx.source_path or "") or "?"
        donde = (f"{archivo}:{getattr(valor, 'ln', 0)}: se copia "
                 f"'{_text_of(valor)}'")
        self.ctx.copias.setdefault(id(fn), []).append((tipo, donde))

    def _record_ordering(self, tipo: Type, node) -> None:
        """El cuerpo en curso ORDENA valores de ``tipo`` (un parametro de
        tipo). Si se puede lo decide cada instancia (SEM039)."""
        fn = self.ctx.current_fn
        if fn is None:
            return
        archivo = os.path.basename(self.ctx.source_path or "") or "?"
        donde = (f"{archivo}:{getattr(node, 'ln', 0)}: "
                 f"'{_text_of(node.left)} {node.operator} "
                 f"{_text_of(node.right)}'")
        self.ctx.ordenes.setdefault(id(fn), []).append((tipo, donde))

    def _record_instance(self, llamado: Optional[Symbol], mapa: dict, node) -> None:
        """Una llamada a un GENERICO con estos tipos. Se decide al cerrar el
        modulo (``check_copies``): el llamado puede estar mas abajo."""
        if llamado is None or not mapa:
            return
        fn = self.ctx.current_fn
        llamador = self.ctx.fn_symbols.get(id(fn)) if fn is not None else None
        self.ctx.instancias.append(
            (llamador, self._generic_params(), llamado, dict(mapa),
             llamado.name, getattr(node, "ln", 0), getattr(node, "col", 0)))

    def _type_map_of(self, miembro: Symbol, obj_type: Optional[Type]) -> dict:
        """El mapa de sustitucion para un METODO o HOOK sobre ``obj_type``.

        Dos vias, y la segunda existe por las librerias: :meth:`_substitution`
        saca los nombres del SIMBOLO del tipo, y eso funciona mientras el tipo
        se resuelva por su nombre. Desde el consumidor de una libreria no se
        resuelve —el tipo llega canonicalizado (``Vector``) y en ese scope lo
        unico visible es el cualificado (``vec.Vector``)—, asi que se leen del
        RECEPTOR que el propio miembro declara, que los nombra igual.
        """
        return self._substitution(obj_type) or _map_by_receiver(
            miembro, _core(self._canonical(obj_type)))

    def _substitution(self, obj_type: Optional[Type]) -> dict:
        """Mapa ``parametro -> argumento`` del tipo de un receptor.

        Un metodo o un hook de ``Vector<T>`` se declaro hablando de ``T``;
        llamado sobre un ``Vector<int>`` devuelve ``int``. El mapa se saca del
        tipo del receptor y sale VACIO —camino rapido— para todo tipo no
        generico, que es la inmensa mayoria.
        """
        core = _core(self._canonical(obj_type)) if obj_type is not None else None
        if core is None or not core.args or core.name is None:
            return {}
        symbol = type_service.lookup_type_path(core.name, self.ctx.scope).symbol
        return type_service.bindings(symbol, core) if symbol is not None else {}
