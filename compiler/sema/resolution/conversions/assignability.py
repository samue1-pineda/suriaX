"""Asignabilidad y cómo se escribe un tipo en un mensaje."""

from __future__ import annotations

from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional
from ... import type_service
from ...symbol_table import SymbolKind
from ..constants import _INT, _NATIVE_CASTS


class AssignabilityMixin:
    __slots__ = ()

    def _canonical(self, t: Optional[Type]) -> Optional[Type]:
        """Nominal CUALIFICADO (``dt.int8``) -> nominal canónico (``int8``).

        Las anotaciones ESCRITAS ya las canonicaliza ``TypeBinder``; esto es
        para los tipos que llegan de la TABLA DE SÍMBOLOS —el retorno de una
        función, el tipo de un campo— que se guardaron tal como se
        escribieron. Sin esto, ``cast<int>(g())`` sobre un ``fn g() -> dt.int8``
        no encontraba el par ``int8 -> int`` que la librería sí declara.

        Atraviesa los envoltorios (``dt.int8 ptr``) y delega la regla del
        nombre en ``type_service``, que es donde vive la identidad de tipos.
        """
        return type_service.canonical(t, self.ctx.scope)

    def _suggestion(self, target: Optional[Type],
                    value_type: Optional[Type]) -> str:
        """Coletilla accionable cuando SÍ existe una conversión entre los dos.

        Un "no se puede asignar X a Y" es un callejón sin salida si el
        programa tiene la conversión declarada a un paso: lo que falta es
        escribirla.
        """
        if target is None or value_type is None:
            return ""
        canonico = self._canonical(target)
        if (value_type.kind, target.kind) in _NATIVE_CASTS \
                or self.ctx.table.lookup_cast(self._canonical(value_type),
                                              canonico) is not None:
            return (f"; existe la conversión '{value_type!r} -> {target!r}': "
                    f"envuelve el valor en "
                    f"'cast<{self._how_to_write(canonico)}>(...)'")
        return ""

    def _how_to_write(self, t: Optional[Type]) -> str:
        """El tipo tal como se puede NOMBRAR desde el scope actual.

        Un tipo de librería tiene dos nombres: el CANÓNICO, que lo identifica
        sin ambigüedad en todo el programa (``dt_variables.float32``), y el
        que se puede ESCRIBIR desde aquí, que depende de cómo se importara
        (``dt.float32``). Los diagnósticos internos usan el primero, pero una
        sugerencia necesita el segundo — decirle a alguien que escriba
        ``cast<dt_variables.float32>(...)`` cuando en su archivo ese nombre no
        existe es mandarlo a un segundo error.

        Se busca el import que publica el tipo, y se COMPRUEBA que el alias
        encontrado lleve de vuelta al mismo tipo: desde que dos librerías
        pueden declarar un ``Node``, encontrar un miembro con ese nombre no
        basta para saber que es este. Si no aparece ninguno se devuelve el
        canónico, que es lo mejor que se sabe.
        """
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
        """¿Un valor de tipo ``value`` cabe en un destino de tipo ``target``?

        Delega en ``type_service.is_assignable`` y añade la única regla que
        esta pasada necesita y que ``is_assignable`` no puede ver sin la tabla
        de símbolos: un valor de ENUM es asignable a ``int`` (los items de un
        enum son enteros, estilo C — ver ``test_enum_y_match``).

        Lo usan las CUATRO posiciones de escritura —init, asignación, campo y
        argumento— porque son la misma pregunta: que cada una tuviera su
        propia respuesta era la razón de que un enum se pudiera pasar a un
        ``int`` como argumento y no inicializar uno.
        """
        if type_service.is_assignable(target, value):
            return True
        return target == _INT and self._is_enum_type(value)
