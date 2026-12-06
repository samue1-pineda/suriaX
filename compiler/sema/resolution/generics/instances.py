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
        """Los parámetros de tipo que ve el cuerpo en curso: los suyos, los de
        su ``@impl`` y los de un receptor genérico."""
        return self._generics_of(self.ctx.current_fn)

    def _generics_of(self, fn) -> frozenset:
        """:meth:`_generic_params` de cualquier función ``fn``."""
        if fn is None:
            return frozenset()
        nombres = set(fn.type_params or ()) | \
            set(getattr(fn, "impl_type_params", None) or ())
        receptor = _core(fn.params[0].restype) if fn.params else None
        if receptor is not None and receptor.kind is TypeKind.NOMINAL:
            for arg in receptor.args:
                if arg.kind is TypeKind.NOMINAL and not arg.args and arg.name:
                    # un parámetro de tipo es un tipo opaco del archivo
                    simbolo = self.ctx.scope.resolve_type(arg.name)
                    if simbolo is not None and simbolo.kind is SymbolKind.TYPE:
                        nombres.add(arg.name)
        return frozenset(nombres)

    def _record_copy(self, tipo: Optional[Type], valor) -> None:
        """Anota que el cuerpo en curso copia un valor de ``tipo`` (un
        parámetro de tipo); cada instancia decide (SEM038)."""
        fn = self.ctx.current_fn
        if fn is None or tipo is None:
            return
        archivo = os.path.basename(self.ctx.source_path or "") or "?"
        donde = (f"{archivo}:{getattr(valor, 'ln', 0)}: se copia "
                 f"'{_text_of(valor)}'")
        self.ctx.copias.setdefault(id(fn), []).append((tipo, donde))

    def _record_ordering(self, tipo: Type, node) -> None:
        """Anota que el cuerpo en curso ordena valores de ``tipo``; cada
        instancia decide (SEM039)."""
        fn = self.ctx.current_fn
        if fn is None:
            return
        archivo = os.path.basename(self.ctx.source_path or "") or "?"
        donde = (f"{archivo}:{getattr(node, 'ln', 0)}: "
                 f"'{_text_of(node.left)} {node.operator} "
                 f"{_text_of(node.right)}'")
        self.ctx.ordenes.setdefault(id(fn), []).append((tipo, donde))

    def _record_instance(self, llamado: Optional[Symbol], mapa: dict, node) -> None:
        """Anota una llamada a un genérico con ``mapa``; ``check_copies`` la
        decide al final, cuando se conocen todos los cuerpos."""
        if llamado is None or not mapa:
            return
        fn = self.ctx.current_fn
        llamador = self.ctx.fn_symbols.get(id(fn)) if fn is not None else None
        self.ctx.instancias.append(
            (llamador, self._generic_params(), llamado, dict(mapa),
             llamado.name, getattr(node, "ln", 0), getattr(node, "col", 0)))

    def _type_map_of(self, miembro: Symbol, obj_type: Optional[Type]) -> dict:
        """El mapa de sustitución para un método o hook sobre ``obj_type``:
        del símbolo del tipo o, si no resuelve, del receptor declarado."""
        return self._substitution(obj_type) or _map_by_receiver(
            miembro, _core(self._canonical(obj_type)))

    def _substitution(self, obj_type: Optional[Type]) -> dict:
        """Mapa ``parámetro -> argumento`` del tipo de un receptor (vacío si
        no es genérico)."""
        core = _core(self._canonical(obj_type)) if obj_type is not None else None
        if core is None or not core.args or core.name is None:
            return {}
        symbol = type_service.lookup_type_path(core.name, self.ctx.scope).symbol
        return type_service.bindings(symbol, core) if symbol is not None else {}
