"""Un mensaje: la API de protobuf que usa el compilador."""

from __future__ import annotations

from typing import Any, Dict, Optional
from ..schema import DEFAULTS, Field, Schema
from .containers import MapField, RepeatedMessage, RepeatedScalar
from .serialization import SerializationMixin


# --------------------------------------------------------------------------- #
# el mensaje
# --------------------------------------------------------------------------- #

class Message(SerializationMixin):
    """Un mensaje del esquema, con la API que usa el proyecto."""
    __slots__ = ("_nombre", "_esquema", "_desc", "_valores", "_presentes",
                 "_dueno", "_campo_en_dueno")

    def __init__(self, nombre: str, esquema: Schema, *,
                 dueno: Optional[tuple] = None) -> None:
        self._nombre = nombre
        self._esquema = esquema
        self._desc = esquema.messages[nombre]
        self._valores: Dict[str, Any] = {}
        self._presentes: set = set()
        # (mensaje padre, nombre del campo) mientras este submensaje no se
        # haya materializado; None cuando ya es suyo.
        self._dueno = dueno

    # -- presencia perezosa ------------------------------------------------ #
    def _marcar(self) -> None:
        """Materializa este mensaje en su padre (y al padre en el suyo)."""
        if self._dueno is None:
            return
        padre, campo = self._dueno
        self._dueno = None
        padre._valores[campo] = self
        padre._presentes.add(campo)
        desc = padre._desc.fields[campo]
        if desc.oneof is not None:
            for hermano in padre._desc.oneofs[desc.oneof]:
                if hermano != campo:
                    padre._presentes.discard(hermano)
                    padre._valores.pop(hermano, None)
        padre._marcar()

    def SetInParent(self) -> None:
        """Marca presente un mensaje que no escribe ningún campo.

        Hace falta porque en proto3 un mensaje vacío y uno ausente se
        codifican igual salvo por su etiqueta: ``return;`` y un bloque ``{}``
        existen aunque no lleven nada dentro.
        """
        self._marcar()

    # -- acceso por atributo ----------------------------------------------- #
    def __getattr__(self, nombre: str) -> Any:
        if nombre == "DESCRIPTOR":
            # lo consultan las pruebas que preguntan QUE campos tiene un
            # mensaje; se construye aqui para no cargarlo en cada instancia.
            from ..stubs import _Descriptor
            return _Descriptor(self._desc)
        desc = self._desc.fields.get(nombre)
        if desc is None:
            raise AttributeError(
                f"'{self._nombre}' no tiene el campo '{nombre}'")
        if nombre in self._valores:
            return self._valores[nombre]
        valor = self._nuevo(desc)
        if desc.repeated or desc.is_map:
            # las colecciones se guardan al vuelo: mutarlas es lo normal, y
            # el 'add'/'__getitem__' se encarga de marcar al padre
            self._valores[nombre] = valor
        return valor

    def __setattr__(self, nombre: str, valor: Any) -> None:
        if nombre in Message.__slots__:
            object.__setattr__(self, nombre, valor)
            return
        desc = self._desc.fields.get(nombre)
        if desc is None:
            raise AttributeError(
                f"'{self._nombre}' no tiene el campo '{nombre}'")
        if desc.repeated or desc.is_map:
            raise AttributeError(
                f"'{nombre}' es repetido: usa 'add'/'extend', no asignacion")
        self._valores[nombre] = valor
        self._presentes.add(nombre)
        if desc.oneof is not None:
            for hermano in self._desc.oneofs[desc.oneof]:
                if hermano != nombre:
                    self._presentes.discard(hermano)
                    self._valores.pop(hermano, None)
        self._marcar()

    def _nuevo(self, desc: Field) -> Any:
        if desc.is_map:
            return MapField(desc.type, self._esquema, self)
        if desc.repeated:
            clase = self._esquema.kind_of(desc.type)
            if clase == "message":
                return RepeatedMessage(desc.type, self._esquema, self)
            return RepeatedScalar(self)
        clase = self._esquema.kind_of(desc.type)
        if clase == "message":
            return Message(desc.type, self._esquema, dueno=(self, desc.name))
        if clase == "enum":
            return 0
        return DEFAULTS[desc.type]

    # -- consultas del stub ------------------------------------------------ #
    def HasField(self, nombre: str) -> bool:
        desc = self._desc.fields.get(nombre)
        if desc is None:
            raise ValueError(f"'{self._nombre}' no tiene el campo '{nombre}'")
        return nombre in self._presentes

    def WhichOneof(self, oneof: str) -> Optional[str]:
        for nombre in self._desc.oneofs.get(oneof, ()):
            if nombre in self._presentes:
                return nombre
        return None

    def ClearField(self, nombre: str) -> None:
        """Deja el campo AUSENTE (el ``ClearField`` del stub de protobuf).

        Lo usa la normalización del esquema 1 (``schema_v1.py``), que
        reescribe un tipo inline como índice del pool y tiene que quitar el
        inline: si quedara, el mensaje llevaría el mismo dato dos veces.
        """
        if nombre not in self._desc.fields:
            raise ValueError(f"'{self._nombre}' no tiene el campo '{nombre}'")
        self._valores.pop(nombre, None)
        self._presentes.discard(nombre)

    def CopyFrom(self, otro: "Message") -> None:
        self._valores = dict(otro._valores)
        self._presentes = set(otro._presentes)
        self._marcar()

    def __bool__(self) -> bool:  # 'if msg.sub:' -> ¿tiene algo?
        return bool(self._presentes)

    def __repr__(self) -> str:  # pragma: no cover - depuracion
        return f"<{self._nombre} {sorted(self._presentes)}>"

    def _marcar_oneof(self, desc: Field) -> None:
        self._presentes.add(desc.name)
        if desc.oneof is not None:
            for hermano in self._desc.oneofs[desc.oneof]:
                if hermano != desc.name:
                    self._presentes.discard(hermano)
                    self._valores.pop(hermano, None)


# Nombres que archivos anteriores de este paquete usan al ejecutar y que
# no podían importar al cargar sin formar un ciclo: se los da este archivo.
from . import containers as _containers_module  # noqa: E402
_containers_module.Message = Message
from . import scalars as _scalars_module  # noqa: E402
_scalars_module.Message = Message
from . import serialization as _serialization_module  # noqa: E402
_serialization_module.Message = Message
