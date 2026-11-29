"""Campos repetidos y mapas."""

from __future__ import annotations

from ..schema import Schema


# --------------------------------------------------------------------------- #
# colecciones
# --------------------------------------------------------------------------- #

class _Repeated(list):
    """Base de las colecciones: cualquier mutación MATERIALIZA a su dueño.

    Hace falta porque la presencia es perezosa (ver :class:`Message`): pedir
    ``msg.sub.lista`` no marca ``sub`` como presente, así que si además no lo
    marcara el ``append``, lo que se guardara en la lista no se serializaría
    nunca. Es la trampa de este modelo y por eso vive en la clase base, no
    repartida por cada método.
    """

    __slots__ = ("_dueno",)

    def _tocar(self) -> None:
        self._dueno._marcar()

    def append(self, item) -> None:            # type: ignore[override]
        self._tocar()
        list.append(self, item)

    def extend(self, otros) -> None:           # type: ignore[override]
        self._tocar()
        list.extend(self, otros)

    def insert(self, indice, item) -> None:    # type: ignore[override]
        self._tocar()
        list.insert(self, indice, item)

    def __setitem__(self, indice, item) -> None:  # type: ignore[override]
        self._tocar()
        list.__setitem__(self, indice, item)


class RepeatedScalar(_Repeated):
    """``repeated`` de escalares."""

    __slots__ = ()

    def __init__(self, dueno: "Message") -> None:
        super().__init__()
        self._dueno = dueno


class RepeatedMessage(_Repeated):
    """``repeated`` de mensajes, con el ``add()`` del stub generado."""

    __slots__ = ("_tipo", "_esquema")

    def __init__(self, tipo: str, esquema: Schema, dueno: "Message") -> None:
        super().__init__()
        self._tipo = tipo
        self._esquema = esquema
        self._dueno = dueno

    def add(self) -> "Message":
        hijo = Message(self._tipo, self._esquema, dueno=None)
        self.append(hijo)
        return hijo

    def extend(self, otros) -> None:           # type: ignore[override]
        for otro in otros:
            self.add().CopyFrom(otro)


class MapField(dict):
    """``map<string, M>``: al pedir una clave que no existe, la crea vacía.

    Es lo que hace el stub (``msg.members[name].kind = ...`` funciona sin
    haber insertado nada antes) y de lo que depende el emisor.
    """

    __slots__ = ("_tipo", "_esquema", "_dueno")

    def __init__(self, tipo: str, esquema: Schema, dueno: "Message") -> None:
        super().__init__()
        self._tipo = tipo
        self._esquema = esquema
        self._dueno = dueno

    def __getitem__(self, clave: str) -> "Message":
        if clave not in self:
            self._dueno._marcar()
            super().__setitem__(clave, Message(self._tipo, self._esquema,
                                               dueno=None))
        return super().__getitem__(clave)
