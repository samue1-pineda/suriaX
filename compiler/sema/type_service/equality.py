"""Cuándo dos tipos son el mismo, y el tipo desconocido."""

from __future__ import annotations

from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional, Tuple
from .lookup import _TYPE_KINDS


def _type_names(members) -> Tuple[str, ...]:
    """Los miembros que nombran un tipo, para el '(disponibles: ...)' del error."""
    return tuple(sorted(
        n for n, s in members.items() if s.kind in _TYPE_KINDS
    ))


def _leaf(name: Optional[str]) -> Optional[str]:
    """El último componente de un nombre nominal (``point.Point`` -> ``Point``)."""
    return name.rsplit(".", 1)[-1] if name else name


def _same_nominal(a: Optional[Type], b: Optional[Type]) -> bool:
    """¿``a`` y ``b`` son el MISMO tipo nominal?

    Por nombre COMPLETO, y ahí está la identidad: un tipo declarado en una
    librería se llama ``a.Node`` en todo el pipeline —dentro de su propia
    unidad también— porque ``SemanticContext.qualify`` lo califica al
    declararlo. Los dos lados llegan ya canónicos, así que no hay
    calificación que perdonar.

    Antes se comparaba el nombre-HOJA, porque la librería declaraba ``Node``
    y el consumidor escribía ``a.Node``: eso resolvía la asimetría, pero
    unificaba también los ``Node`` de DOS librerías distintas — y como los
    hooks, las conversiones y los dunders se indexan por ese nombre, el
    ``__free__`` que corría dependía del orden de carga, en silencio.

    Los ARGUMENTOS de un genérico entran en la comparación y lo hacen
    INVARIANTE: ``Vector<int>`` y ``Vector<str>`` comparten nombre y aun
    así son tipos distintos. Sin esta parte el genérico sería decorativo —
    ``Vector<T>`` daría una garantía que el checker no comprueba.
    """
    return (a is not None and b is not None
            and a.kind is TypeKind.NOMINAL and b.kind is TypeKind.NOMINAL
            and a.name == b.name
            and len(a.args) == len(b.args)
            and all(_same_type_impl(x, y) for x, y in zip(a.args, b.args)))


def same_type(a: Optional[Type], b: Optional[Type]) -> bool:
    """¿``a`` y ``b`` son EXACTAMENTE el mismo tipo (módulo calificación)?

    La pregunta de las posiciones que no admiten ninguna conversión, ni
    siquiera soltar mutabilidad: el defecto de ``x ?? d`` tiene que ser el
    ``T`` de ``x: T?``, no algo asignable a él."""
    return _same_type_impl(a, b)


def _same_type_impl(a: Optional[Type], b: Optional[Type]) -> bool:
    """Igualdad de tipos módulo calificación de los nominales.

    Un argumento de tipo se compara así y NO con :func:`is_assignable`: los
    argumentos son INVARIANTES. ``Vector<ptr mutable int>`` no es un
    ``Vector<ptr int>`` aunque el puntero suelto sí se pueda degradar —
    leerlo como el segundo permitiría escribir por el primero.
    """
    if a is None or b is None:
        return a is b
    if a == b:
        return True
    if a.kind is not b.kind:
        return False
    if a.kind is TypeKind.NOMINAL:
        return _same_nominal(a, b)
    if a.kind is TypeKind.FUNCTION:
        # INVARIANTE en todo: parametros y retorno tienen que ser los mismos
        # tipos. Sin varianza no hay reglas que explicar (un 'fn(ptr int)'
        # no acepta un 'fn(ptr mutable int)' aunque el puntero suelto si)
        return len(a.args) == len(b.args) \
            and all(_same_type_impl(x, y) for x, y in zip(a.args, b.args)) \
            and _same_type_impl(a.inner, b.inner)
    return a.mut == b.mut and _same_type_impl(a.inner, b.inner)


def es_desconocido(t: Optional[Type]) -> bool:
    """¿El tipo ``t`` no dice nada sobre el valor?

    Dos formas significan lo mismo y tienen que tratarse igual:

    * ``None`` — esta fase todavía no infiere ese tipo;
    * ``error`` SIN envolver — el binding de un ``catch (e)`` y el retorno de
      un ``fn f() -> error``. ``throw`` acepta cualquier valor, así que lo
      único que se sabe de ``e`` es que llegó por la vía del error; su tipo
      es literalmente desconocido. Tratarlo como un tipo CONCRETO que no
      unifica con nada dejaba el valor capturado inservible: no se podía
      ligar, ni pasar, ni operar con él — solo interpolarlo. ``error T`` (con
      inner) sí dice algo y no entra aquí.
    """
    return t is None or (t.kind is TypeKind.ERROR and t.inner is None)


# Nombres que archivos anteriores de este paquete usan al ejecutar y que
# no podían importar al cargar sin formar un ciclo: se los da este archivo.
from . import lookup as _lookup_module  # noqa: E402
_lookup_module._type_names = _type_names
