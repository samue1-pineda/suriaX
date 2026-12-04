"""El pool de tipos y las referencias a hooks."""

from __future__ import annotations

from compiler.syntax.types_ast import Type
from compiler.sema.symbol_table import Symbol
from typing import Optional


class TypesEmitMixin:
    __slots__ = ()

    def _type_id(self, t: Optional[Type]) -> int:
        """Índice de ``t`` en ``Module.types``; 0 si no hay tipo.

        Busca primero por ``id(t)`` y, la primera vez que ve un objeto, por
        valor (ver «El pool de tipos» en ``docs/source/internals/hir.md``).
        """
        if t is None:
            return 0
        clave = id(t)
        tid = self._pool_por_id.get(clave)
        if tid is not None:
            return tid
        tid = self._pool_por_valor.get(t)
        if tid is None:
            tid = len(self._types)
            self._emit_type(t, self._types.add())
            self._pool_por_valor[t] = tid
        else:
            # mantiene vivo 't': si se recolectara, su id() podría reutilizarse
            # para otro Type y _pool_por_id daría un índice equivocado
            self._anclas.append(t)
        self._pool_por_id[clave] = tid
        return tid

    def _emit_type(self, t: Type, msg) -> None:
        msg.kind = self._type_kind[t.kind]
        if t.name is not None:
            msg.name = t.name
        if t.inner is not None:
            self._emit_type(t.inner, msg.inner)
        if t.mut:
            msg.mut = True
        for arg in t.args:
            self._emit_type(arg, msg.args.add())

    def _emit_hook_ref(self, hook: Optional[Symbol], msg) -> None:
        """Anotación ``.hook`` -> ``HookRef`` (la clave; el ``Symbol`` viaja en
        ``SymbolTable.hooks``)."""
        if hook is None:
            return
        msg.owner_type = hook.hook_owner or ""
        if hook.hook_kind is not None:
            msg.kind = self._hook_kind[hook.hook_kind]
        if hook.hook_name:
            msg.hook_name = hook.hook_name
