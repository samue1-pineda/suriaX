"""La tabla de símbolos del módulo."""

from __future__ import annotations

from error_handler import HIRError
from src.frontend.semantic.symbol_table import Symbol, SymbolKind as PySymbolKind, SymbolTable


class SymbolsEmitMixin:
    __slots__ = ()

    # ------------------------------------------------------------------ #
    # tabla de simbolos
    # ------------------------------------------------------------------ #
    def _emit_symbol_table(self, table: SymbolTable, msg) -> None:
        for name, sym in table.global_scope.types.items():
            self._emit_symbol(sym, msg.types[name])
        for name, sym in table.global_scope.values.items():
            self._emit_symbol(sym, msg.values[name])
        # la clave es la TERNA (dueno, kind, nombre): los hooks del
        # vocabulario fijo la cierran con "" porque el 'kind' ya los
        # distingue; los declarados por el proyecto (EXTENDED) necesitan el
        # nombre — sin el, dos hooks de usuario del mismo tipo colisionarian.
        for (owner, kind, name), sym in table.hooks.items():
            entry = msg.hooks.add()
            entry.owner_type = owner
            entry.kind = self._hook_kind[kind]
            if name:
                entry.hook_name = name
            # procedencia: de que extension salio este vocabulario. Solo sirve
            # para que un diagnostico lo diga; el despacho no la mira.
            if sym.hook_module:
                entry.extension = sym.hook_module
            self._emit_symbol(sym, entry.symbol)
        # tabla de conversiones: la clave (origen, destino) es derivable de
        # la firma de cada Symbol (param_types[0] -> type), no se duplica.
        for cast_sym in table.casts.values():
            self._emit_symbol(cast_sym, msg.casts.add())

    def _emit_symbol(self, sym: Symbol, msg) -> None:
        kind = self._symbol_kind.get(sym.kind)
        if kind is None:  # DUNDER: no llega aqui, se emite por otra via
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
            # un IMPORT viaja OPACO: sus exports viven en el .phir de su
            # propia unidad (Module.libraries) — no se re-embeben aqui.
            for name, member in sym.members.items():
                self._emit_symbol(member, msg.members[name])
        if sym.hook_kind is not None:
            msg.hook_kind = self._hook_kind[sym.hook_kind]
        if sym.hook_owner is not None:
            msg.hook_owner = sym.hook_owner
        if sym.hook_name:
            msg.hook_name = sym.hook_name
