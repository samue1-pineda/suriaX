"""Ligar cada prototipo a su función de C++."""

from __future__ import annotations

import ctypes
import os
from dataclasses import dataclass, field
from typing import Any, List, Optional, Tuple
from .abi import _PTR_BYTE, _ctypes_type
from .buffers import _to_buffer
from .build import _build
from .sources import _blocks, _fuente, _prototypes, _requirements
from .toolchain import _banderas, _compilador


@dataclass
class Report:
    """Lo que pasó al intentar ligar. Nunca lanza: se informa y se decide."""

    #: prototipos ligados a un símbolo del ``.so``
    ligados: List[str] = field(default_factory=list)
    #: prototipos que el programa declara y que este puente no pudo ligar,
    #: con el motivo. No es un fallo por sí mismo: puede que los cumpla el
    #: host en Python.
    omitidos: List[Tuple[str, str]] = field(default_factory=list)
    #: por qué no se pudo construir nada (sin compilador, error de C++...)
    error: Optional[str] = None
    #: ruta de la biblioteca construida
    biblioteca: Optional[str] = None

    @property
    def hubo_bloques(self) -> bool:
        return self.biblioteca is not None or self.error is not None


def _wrap(fn_c: Any, params: List[Any], resultado: Any):
    """La función de ctypes, con el marshalling de la frontera.

    Dos marshallings, y los dos existen porque el intérprete no guarda sus
    valores como los guarda C:

    * ``str`` es texto Unicode aquí y ``const char*`` allí: se codifica a
      UTF-8 al entrar. La vuelta (un ``str`` de RETORNO) no se liga: quién
      libera ese buffer es una pregunta de propiedad sin contestar.
    * un PUNTERO a memoria reservada es una lista de celdas aquí y un bloque
      contiguo allí: se copia a un buffer, se pasa, y se copia de vuelta
      (ver :func:`_to_buffer`).
    """
    from ..interpreter.errors import ExternBoundaryError
    from ..interpreter.memory.block import Block

    def llamada(*args: Any) -> Any:
        preparados: List[Any] = []
        devolver: List[Tuple[Any, Any]] = []   # (buffer, bloque) por copiar
        for valor, tipo in zip(args, params):
            if tipo is ctypes.c_char_p and isinstance(valor, str):
                preparados.append(valor.encode("utf-8"))
            elif tipo is ctypes.c_uint32 and isinstance(valor, str):
                preparados.append(ord(valor))   # char -> code point
            elif tipo is _PTR_BYTE and isinstance(valor, Block):
                celdas = [c.value if c.value is not None else 0 for c in valor.cells]
                buffer = (ctypes.c_uint8 * len(celdas))(*[v & 0xFF for v in celdas])
                preparados.append(ctypes.cast(buffer, _PTR_BYTE))
                devolver.append((buffer, valor))
            elif tipo is ctypes.c_void_p and isinstance(valor, Block):
                buffer, _elemento, motivo = _to_buffer(valor)
                if motivo is not None:
                    raise ExternBoundaryError(
                        f"este bloque de memoria no puede cruzar a '#extern "
                        f"cpp': {motivo}")
                preparados.append(ctypes.cast(buffer, ctypes.c_void_p))
                devolver.append((buffer, valor))
            else:
                preparados.append(valor)
        salida = fn_c(*preparados)
        # De vuelta: lo que C++ escribio en el buffer vuelve a las celdas, y
        # por 'write' — no asignando '.value'—, porque escribir en una celda
        # es una operacion del modelo de memoria (comprueba el estado) y hay
        # una implementacion nativa donde '.value' es solo lectura.
        for buffer, bloque in devolver:
            for i, celda in enumerate(bloque.cells):
                celda.write(buffer[i])
        if resultado is ctypes.c_uint32:
            return chr(salida)
        return salida
    return llamada


def bind(image, *, dumps_dir: str, config: Optional[dict] = None) -> Report:
    """Compila los ``#extern cpp`` de ``image`` y liga sus prototipos.

    Devuelve el reporte; no lanza y no registra nada si no hay bloques. Los
    prototipos que no se puedan ligar quedan como estaban — puede que los
    cumpla el host en Python (``__write__`` lo hace), y decidir eso no es de
    este módulo.
    """
    from ..interpreter import intrinsics

    bloques = _blocks(image)
    if not bloques:
        return Report()

    # 'toolchain' es donde el esquema del yaml pone lo que el backend C++
    # necesita para compilar y enlazar (ver docs/source/getting_started.md): las banderas de
    # este puente son eso mismo, no una seccion nueva.
    flags = _requirements(image) + _banderas(config, "cpp")
    compilador = _compilador(config, "cpp")
    prototipos = _prototypes(image)
    report = _build(_fuente(bloques, flags, compilador),
                        os.path.join(dumps_dir, "extern"), flags, compilador,
                        [fn.name for _unidad, fn in prototipos])
    if report.biblioteca is None:
        return report

    try:
        lib = ctypes.CDLL(report.biblioteca)
    except OSError as exc:
        report.error = f"no se pudo cargar '{report.biblioteca}': {exc}"
        return report

    for unidad, fn in prototipos:
        try:
            simbolo = getattr(lib, fn.name)
        except AttributeError:
            # el .so no lo exporta: puede ser un prototipo del host en Python
            # (asi se declara '__write__'), asi que no es un error de nadie.
            continue
        params: List[Any] = []
        motivo: Optional[str] = None
        for p in fn.params:
            tipo, fallo = _ctypes_type(unidad, p.type_id)
            if fallo is not None:
                motivo = f"el parametro '{p.name}' es {fallo}"
                break
            params.append(tipo)
        if motivo is None:
            resultado, fallo = _ctypes_type(unidad, fn.return_type_id)
            if fallo is not None:
                motivo = f"el retorno es {fallo}"
            elif resultado is ctypes.c_char_p:
                motivo = ("devuelve 'str': quien libera ese buffer es una "
                          "pregunta de propiedad todavia sin decidir")
            elif resultado is ctypes.c_void_p:
                # antes se ligaba y suriaX recibia la direccion como un entero:
                # un 'ptr' que no apunta a nada que el programa pueda usar
                motivo = ("devuelve un puntero de C++: de quien es esa memoria "
                          "todavia no esta decidido")
        if motivo is not None:
            report.omitidos.append((fn.name, motivo))
            continue
        simbolo.argtypes = params
        simbolo.restype = resultado
        intrinsics.register(fn.name, _wrap(simbolo, params, resultado))
        report.ligados.append(fn.name)
    return report


# Nombres que archivos anteriores de este paquete usan al ejecutar y que
# no podían importar al cargar sin formar un ciclo: se los da este archivo.
from . import build as _build_module  # noqa: E402
_build_module.Report = Report
