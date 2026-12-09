"""Asignabilidad y cómo se escribe un tipo en un mensaje."""

from __future__ import annotations

from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional
from ... import type_service
from ...symbol_table import SymbolKind
from ..constants import _INT, _NATIVE_CASTS
from ..type_utils import OPAQUE_ERROR_HINT


class AssignabilityMixin:
    __slots__ = ()

    def _canonical(self, t: Optional[Type]) -> Optional[Type]:
        """``t`` con su nombre canónico, para tipos que llegan de la tabla de
        símbolos tal como se escribieron (retornos, campos)."""
        return type_service.canonical(t, self.ctx.scope)

    def _suggestion(self, target: Optional[Type],
                    value_type: Optional[Type]) -> str:
        """La sugerencia ``cast<T>(...)`` para un error de tipos, si existe
        esa conversión; si no, ``""``."""
        if target is None or value_type is None:
            return ""
        if type_service.is_bare_error(value_type):
            return f"; el 'error' es el de un 'catch (e)'{OPAQUE_ERROR_HINT}"
        canonico = self._canonical(target)
        if (value_type.kind, target.kind) in _NATIVE_CASTS \
                or self.ctx.table.lookup_cast(self._canonical(value_type),
                                              canonico) is not None:
            return (f"; existe la conversión '{value_type!r} -> {target!r}': "
                    f"envuelve el valor en "
                    f"'cast<{self._how_to_write(canonico)}>(...)'")
        return ""

    def _how_to_write(self, t: Optional[Type]) -> str:
        """El tipo tal como se puede escribir desde el scope actual
        (``dt.float32``, no ``dt_variables.float32``); si no hay import que lo
        publique, el canónico."""
        if t is None or t.kind is not TypeKind.NOMINAL:
            return repr(t)
        if type_service.lookup_type_path(t.name, self.ctx.scope).status \
                is type_service.TypeLookup.OK:
            return repr(t)
        hoja = (t.name or "").rsplit(".", 1)[-1]
        scope = self.ctx.scope
        while scope is not None:
            for alias, symbol in scope.values.items():
                if symbol.kind is not SymbolKind.IMPORT or not symbol.members:
                    continue
                miembro = symbol.members.get(hoja)
                if miembro is None:
                    continue
                if type_service.canonical_name(miembro, hoja) == t.name:
                    return f"{alias}.{hoja}"
            scope = scope.parent
        return repr(t)

    def _assignable(self, target: Optional[Type],
                   value: Optional[Type]) -> bool:
        """¿Un valor de tipo ``value`` cabe en ``target``? ``is_assignable``
        más enum -> ``int``. Lo usan init, asignación, campo y argumento."""
        if type_service.is_assignable(target, value):
            return True
        return target == _INT and self._is_enum_type(value)
