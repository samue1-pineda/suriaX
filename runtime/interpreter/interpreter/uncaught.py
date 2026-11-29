"""Las excepciones del programa que nadie atrapó: reconocerlas y describirlas."""

from __future__ import annotations

from ..errors import ExcepcionDelPrograma, UncaughtThrowError
from ..evaluator import Evaluator, Thrown
from ..values import StructValue, format_value


def _program_exception_classes() -> dict:
    """``"excepciones.<Tipo>"`` -> la clase de :mod:`errors` con su código
    (``IndiceFueraDeRango`` -> ``EXC002``)."""
    pending, classes = [ExcepcionDelPrograma], {}
    while pending:
        cls = pending.pop()
        if cls.tipo_excepcion:
            classes[f"excepciones.{cls.tipo_excepcion}"] = cls
        pending.extend(cls.__subclasses__())
    return classes


def _as_program_exception(fallo: Thrown, evaluator: Evaluator):
    """Un ``throw`` de una excepción del runtime (``excepciones.
    IndiceFueraDeRango``, la que lanza ``Vector``) como el error que es: con
    su código (``EXC002``), no como ``RT020: throw IndiceFueraDeRango{...}``.
    Es el MISMO tipo que lanza el acceso a un bloque, y sin atrapar tiene que
    decir lo mismo. ``None`` si lo lanzado es otra cosa."""
    name = fallo.tipo[1] if fallo.tipo is not None else None
    cls = _program_exception_classes().get(name or "")
    value = fallo.value
    if cls is None or not isinstance(value, StructValue):
        return None
    cell = value.fields.get("mensaje")
    message = cell.value if cell is not None else format_value(value)
    error = cls(message, ln=fallo.ln, col=fallo.col)
    if fallo.unit is not None and fallo.ln:
        error.set_file(fallo.unit, evaluator.unit_file(fallo.unit))
    return error


def _describe_uncaught(fallo, evaluator: Evaluator) -> str:
    """El mensaje de un error sin atrapar, con el archivo si no es del
    programa principal: ``error no capturado — RT020: throw 5 (ruta:3:9)``."""
    if isinstance(fallo, Thrown):
        own = _as_program_exception(fallo, evaluator)
        if own is not None:
            return f"excepción no capturada — {own}"
        error = UncaughtThrowError(f"throw {format_value(fallo.value)}",
                                   ln=fallo.ln, col=fallo.col)
        if fallo.unit is not None and fallo.ln:
            error.set_file(fallo.unit, evaluator.unit_file(fallo.unit))
        return f"error no capturado — {error}"
    if isinstance(fallo, ExcepcionDelPrograma):
        # una excepción del runtime (EXCxxx) que ningún 'catch' atrapó
        return f"excepción no capturada — {fallo}"
    return f"error de runtime — {fallo}"
