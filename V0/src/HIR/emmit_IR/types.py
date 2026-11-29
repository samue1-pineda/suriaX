"""El pool de tipos y las referencias a hooks."""

from __future__ import annotations

from include.types_ast import Type
from src.frontend.semantic.symbol_table import Symbol
from typing import Optional


class TypesEmitMixin:
    __slots__ = ()

    # ------------------------------------------------------------------ #
    # tipos y hooks
    # ------------------------------------------------------------------ #
    def _type_id(self, t: Optional[Type]) -> int:
        """Indice de ``t`` en ``Module.types``; 0 si no hay tipo.

        INDICE DOBLE, y el porque importa. La clave natural seria el VALOR
        (``Type`` es frozen, hashea recursivo), pero medido cuesta 472 ns por
        aparicion frente a 115 ns de ``id()`` — y el frontend REUTILIZA sus
        objetos ``Type``: 19 666 apariciones sobre 805 instancias que colapsan
        a 43 formas. Asi que la ruta caliente va por identidad y solo el
        primer encuentro de cada objeto paga el hash estructural, que es lo
        que garantiza el dedupe por valor (dos ``int`` construidos por
        separado comparten entrada).

        ``_anclas`` mantiene VIVOS los objetos que llegaron por la ruta de
        valor. Sin eso, uno podria recolectarse, su ``id()`` reutilizarse para
        un ``Type`` nuevo de otra forma, y ``_pool_por_id`` devolveria el
        indice equivocado: un artefacto con un tipo mentido y ningun error.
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
        """Anotación ``.hook`` de la Semántica -> referencia (owner, kind, name).

        El ``Symbol`` completo ya viaja en ``SymbolTable.hooks``; aquí solo
        la CLAVE para el lookup O(1) del lector (PROTOBUF_BRIDGE.md secc. 1).
        El ``hook_name`` es lo que distingue a dos hooks de usuario del mismo
        tipo: sin él serían la misma referencia.
        """
        if hook is None:
            return
        msg.owner_type = hook.hook_owner or ""
        if hook.hook_kind is not None:
            msg.kind = self._hook_kind[hook.hook_kind]
        if hook.hook_name:
            msg.hook_name = hook.hook_name
