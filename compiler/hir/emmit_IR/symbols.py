"""La tabla de símbolos del módulo."""

from __future__ import annotations

from compiler.errors import HIRError
from compiler.sema.symbol_table import Symbol, SymbolKind as PySymbolKind, SymbolTable


class SymbolsEmitMixin:
    __slots__ = ()

    def _emit_symbol_table(self, table: SymbolTable, msg) -> None:
        for name, sym in table.global_scope.types.items():
            self._emit_symbol(sym, msg.types[name])
        for name, sym in table.global_scope.values.items():
            self._emit_symbol(sym, msg.values[name])
        # clave (dueño, kind, nombre); el nombre es "" en el vocabulario fijo
        for (owner, kind, name), sym in table.hooks.items():
            entry = msg.hooks.add()
            entry.owner_type = owner
            entry.kind = self._hook_kind[kind]
            if name:
                entry.hook_name = name
            # solo para diagnósticos; el despacho no la mira
            if sym.hook_module:
                entry.extension = sym.hook_module
            self._emit_symbol(sym, entry.symbol)
        # la clave (origen, destino) se deriva de la firma: no viaja
        for cast_sym in table.casts.values():
            self._emit_symbol(cast_sym, msg.casts.add())

    def _emit_symbol(self, sym: Symbol, msg) -> None:
        kind = self._symbol_kind.get(sym.kind)
        if kind is None:  # DUNDER
            self.errors.append(HIRError.HIRUnsupportedInstructionError(
                f"el simbolo '{sym.name}' es de una clase que el esquema HIR no "
                f"transporta ({sym.kind.name}). Es un fallo del compilador.",
                line=sym.ln, column=sym.col, file=self.source_file,
            ))
            return
        msg.name = sym.name
        msg.kind = kind
        msg.ln = sym.ln
        msg.col = sym.col
        msg.mutable = sym.mutable
        if sym.moved_at is not None:
            msg.moved_at = sym.moved_at
        if sym.type is not None:
            self._emit_type(sym.type, msg.type)
        if sym.param_types:
            for t in sym.param_types:
                self._emit_type(t, msg.param_types.add())
        if sym.members and sym.kind is not PySymbolKind.IMPORT:
            # un IMPORT viaja opaco: sus exports están en el .phir de su unidad
            for name, member in sym.members.items():
                self._emit_symbol(member, msg.members[name])
        if sym.hook_kind is not None:
            msg.hook_kind = self._hook_kind[sym.hook_kind]
        if sym.hook_owner is not None:
            msg.hook_owner = sym.hook_owner
        if sym.hook_name:
            msg.hook_name = sym.hook_name
