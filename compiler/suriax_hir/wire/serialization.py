"""Serializar y deserializar un mensaje."""

from __future__ import annotations

from typing import Any
from ..schema import DEFAULTS, Field, SCALARS
from .scalars import _bytes_field, _read_map_entry, _read_scalar, _skip, _tag, _write_scalar
from .varint import _WIRE_BYTES, _WIRE_VARINT, _read_varint, _write_varint


class SerializationMixin:
    __slots__ = ()

    # -- serializacion ----------------------------------------------------- #
    def SerializeToString(self, deterministic: bool = True) -> bytes:
        """Los bytes del mensaje.

        ``deterministic`` se acepta por compatibilidad con el stub y se
        ignora: aquí la salida es determinista SIEMPRE. Los campos se
        escriben por número y las entradas de un ``map`` por clave, así que
        no hay un modo "rápido pero desordenado" del que haga falta salir.
        """
        salida = bytearray()
        # en ORDEN DE NUMERO DE CAMPO: es lo que hace el runtime de protobuf,
        # y es lo que hace que dos emisiones del mismo programa den los mismos
        # bytes (ver 'test_hir_reproducible').
        for numero in sorted(self._desc.by_number):
            desc = self._desc.by_number[numero]
            if desc.name not in self._valores:
                continue
            self._write_field(salida, desc, self._valores[desc.name])
        return bytes(salida)

    def _write_field(self, salida: bytearray, desc: Field, valor: Any) -> None:
        esq = self._esquema
        if desc.is_map:
            # un map es 'repeated Entry { key = 1; value = 2; }'. Se ordena
            # por clave: el orden de un diccionario no es parte del dato, y
            # sin fijarlo el .phir dejaria de ser reproducible.
            for clave in sorted(valor):
                entrada = bytearray()
                _bytes_field(entrada, 1, clave.encode("utf-8"))
                _bytes_field(entrada, 2, valor[clave].SerializeToString())
                _bytes_field(salida, desc.number, bytes(entrada))
            return

        clase = esq.kind_of(desc.type)
        if desc.repeated:
            if clase == "message":
                for hijo in valor:
                    _bytes_field(salida, desc.number, hijo.SerializeToString())
                return
            if clase == "enum" or SCALARS[desc.type] == "varint":
                # EMPAQUETADO: proto3 empaqueta los escalares repetidos por
                # defecto, y el lector C++ y el web esperan justo eso.
                if not valor:
                    return
                cuerpo = bytearray()
                for item in valor:
                    _write_varint(cuerpo, int(item))
                _bytes_field(salida, desc.number, bytes(cuerpo))
                return
            for item in valor:
                _write_scalar(salida, desc, item)
            return

        if clase == "message":
            _bytes_field(salida, desc.number, valor.SerializeToString())
            return
        # PRESENCIA: proto3 no serializa un escalar que valga su default...
        # salvo si es miembro de un 'oneof', que SIEMPRE tiene presencia
        # explicita. Sin esa excepcion un literal '0' se escribia como
        # "ningun campo del oneof presente", que en este esquema significa
        # 'null' — el programa cambiaba de sentido al serializarse.
        obligatorio = desc.oneof is not None
        if clase == "enum":
            if valor or obligatorio:
                _tag(salida, desc.number, _WIRE_VARINT)
                _write_varint(salida, int(valor))
            return
        if not obligatorio and valor == DEFAULTS[desc.type]:
            return
        _write_scalar(salida, desc, valor)

    # -- deserializacion --------------------------------------------------- #
    def ParseFromString(self, datos: bytes) -> None:
        self._valores.clear()
        self._presentes.clear()
        self._read_fields(datos, 0, len(datos))

    def _read_fields(self, datos: bytes, pos: int, fin: int) -> None:
        esq = self._esquema
        while pos < fin:
            etiqueta, pos = _read_varint(datos, pos)
            numero, tipo_wire = etiqueta >> 3, etiqueta & 7
            desc = self._desc.by_number.get(numero)
            if desc is None:
                pos = _skip(datos, pos, tipo_wire)
                continue
            if desc.is_map:
                largo, pos = _read_varint(datos, pos)
                entrada = _read_map_entry(datos, pos, pos + largo,
                                            desc.type, esq)
                self.__getattr__(desc.name)  # materializa el MapField
                dict.__setitem__(self._valores[desc.name], entrada[0],
                                 entrada[1])
                self._presentes.add(desc.name)
                pos += largo
                continue
            clase = esq.kind_of(desc.type)
            if clase == "message":
                largo, pos = _read_varint(datos, pos)
                hijo = Message(desc.type, esq, dueno=None)
                hijo._read_fields(datos, pos, pos + largo)
                pos += largo
                if desc.repeated:
                    self.__getattr__(desc.name).append(hijo)
                    self._presentes.add(desc.name)
                else:
                    self._valores[desc.name] = hijo
                    self._marcar_oneof(desc)
                continue
            # escalar o enum
            if desc.repeated and tipo_wire == _WIRE_BYTES \
                    and (clase == "enum" or SCALARS[desc.type] != "bytes"):
                largo, pos = _read_varint(datos, pos)      # bloque empaquetado
                limite = pos + largo
                destino = self.__getattr__(desc.name)
                while pos < limite:
                    item, pos = _read_scalar(datos, pos, desc, _WIRE_VARINT, esq)
                    destino.append(item)
                self._presentes.add(desc.name)
                continue
            valor, pos = _read_scalar(datos, pos, desc, tipo_wire, esq)
            if desc.repeated:
                self.__getattr__(desc.name).append(valor)
                self._presentes.add(desc.name)
            else:
                self._valores[desc.name] = valor
                self._marcar_oneof(desc)
