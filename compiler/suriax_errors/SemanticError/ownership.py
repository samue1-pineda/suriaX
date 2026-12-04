"""Propiedad y memoria: move, free, préstamos, copias de dueños, destructores."""

from __future__ import annotations

from typing import Any
from ..error import Severity
from .base import SemanticError


class UseAfterMoveError(SemanticError):
    """Se usa un valor después de haberlo movido (``move x;``).

    Chequeo intra-función, conservador y de una sola pasada (ver
    ``semantic/ARQUITECTURA.md`` secc. 4); puede tener falsos negativos a
    propósito — el MIR (C++) hace la verificación definitiva.
    """

    severity = Severity.PANIC

    def __init__(self, message: Any = "uso de un valor tras 'move'", **kwargs: Any):
        super().__init__(message, code="SEM004", **kwargs)


class DoubleMoveError(SemanticError):
    """Se mueve (``move x;``) un valor que ya había sido movido."""

    severity = Severity.PANIC

    def __init__(self, message: Any = "'move' duplicado sobre el mismo valor", **kwargs: Any):
        super().__init__(message, code="SEM005", **kwargs)


class UseAfterFreeError(SemanticError):
    """Uso de un valor destruido con ``free``.

    Hermano de :class:`UseAfterMoveError`: en los dos casos el dueño ya soltó
    el valor, y lo único que cambia es POR QUÉ — ``move`` lo transfirió,
    ``free`` lo destruyó. Lo detecta la misma pasada lineal
    (``semantic/memory_check/``), así que hereda sus garantías: cero falsos
    positivos, y los caminos que el análisis conservador no ve los cubre el
    intérprete en ejecución (``RT003``).
    """

    severity = Severity.PANIC

    def __init__(self, message: Any = "uso después de 'free'", **kwargs: Any):
        super().__init__(message, code="SEM023", **kwargs)


class DoubleFreeError(SemanticError):
    """``free`` sobre un valor que ya fue destruido.

    Hermano de :class:`DoubleMoveError`. Antes solo lo veía el intérprete
    (``RT005``); ahora el camino lineal lo rechaza al compilar.
    """

    severity = Severity.PANIC

    def __init__(self, message: Any = "'free' de un valor ya destruido", **kwargs: Any):
        super().__init__(message, code="SEM024", **kwargs)


class InvalidAddressOfError(SemanticError):
    """``&expr`` sobre algo que no es un lvalue (identificador, campo o
    índice): un temporal no tiene dirección estable que tomar."""

    severity = Severity.PANIC

    def __init__(self, message: Any = "'&' requiere un lvalue", **kwargs: Any):
        super().__init__(message, code="SEM013", **kwargs)


class InvalidFreeTargetError(SemanticError):
    """``free x;`` sobre un valor cuyo tipo NO es puntero (``ptr T``):
    solo la memoria referenciada por un puntero puede liberarse."""

    severity = Severity.PANIC

    def __init__(self, message: Any = "'free' requiere un puntero", **kwargs: Any):
        super().__init__(message, code="SEM014", **kwargs)


class ReadOnlyPointerWriteError(SemanticError):
    """Escritura a través de un ``ptr T`` de solo lectura. Para mutar el
    apuntado, el puntero debe declararse ``ptr mutable T``."""

    severity = Severity.PANIC

    def __init__(self, message: Any = "escritura a través de un puntero de solo lectura", **kwargs: Any):
        super().__init__(message, code="SEM015", **kwargs)


class ImplicitOwnershipCopyError(SemanticError):
    """Ligar a un nombre nuevo un valor que POSEE recursos, sin ``move``.

    ``var R b = a;`` dejaba a los dos nombres con el mismo recurso y el
    destructor corría DOS veces sobre él — justo la doble liberación que el
    modelo promete que no ocurre. Un ``struct`` es un valor y ligarlo lo
    copia; pero copiar algo que tiene una obligación de destrucción no
    duplica el recurso, duplica al dueño.

    La transferencia se escribe: ``var R b = move a;``. Es la forma que la
    documentación del modelo de memoria usa desde el principio.

    Solo se rechaza cuando el valor ligado NOMBRA a otro dueño (una variable,
    un campo): un literal o el retorno de una función no tienen un segundo
    dueño del que hablar.

    ``return g;`` con ``g`` una variable GLOBAL es la misma copia: devolver
    por valor entrega una copia al llamador, y la global sigue siendo dueña
    del original hasta que el programa termina. Antes compilaba y el recurso
    se destruía dos veces (una por cada copia). Devolver un LOCAL no copia,
    lo mueve: el local muere al salir y no queda un segundo dueño. Para
    entregar la global, ``return move g;`` (la global queda movida); para
    dejarla leer, que la función devuelva un puntero (``R ptr``) y ``&g``.
    """

    def __init__(self, message: Any = "copia implícita de un valor con dueño",
                 **kwargs: Any):
        super().__init__(message, code="SEM032", **kwargs)


class ThrowInDestructorError(SemanticError):
    """Un ``throw`` dentro de un ``__free__``: un destructor no puede fallar.

    Un ``__free__`` corre cuando un valor muere, y un valor también muere
    mientras un ``throw`` sube por las llamadas (el desenrollado). Si ahí el
    destructor lanzara otro, habría dos excepciones a la vez y una se
    perdería. Por eso la regla es la de C++: un destructor nunca lanza. Si
    liberar puede fallar, el fallo se registra (se imprime, se cuenta) y el
    destructor termina normalmente.

    La Semántica ve el ``throw`` escrito; si el ``__free__`` llama a algo que
    lanza, lo detecta la ejecución (``RT021``).
    """

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="SEM034", **kwargs)


class MoveOutOfBorrowError(SemanticError):
    """Ceder (``move``, ``return``, ``throw``) algo con destructor a lo que se
    llega a través de un puntero.

    Un puntero es un PRÉSTAMO: lo que hay detrás es de otro, que lo destruirá
    cuando le toque. Cederlo dejaría dos dueños y el valor se destruiría dos
    veces. Para leerlo se usa el puntero (``&c.dentro``); para quitárselo a su
    dueño, lo cede el dueño.
    """

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="SEM036", **kwargs)


class DanglingAddressError(SemanticError):
    """``return &x`` con ``x`` una variable (o un parámetro por valor) de la
    función que devuelve, o un campo de una.

    ``x`` muere al salir: el llamador recibiría una dirección a algo que ya no
    existe. El intérprete lo toleraba (sus celdas las recoge Python) y la VM
    lo detecta al usarlo (RT003); el error es del texto, y se dice aquí. Para
    devolver algo que sobreviva, se devuelve el VALOR, o se reserva con
    ``mem``, o se guarda en una arena y se devuelve su índice.
    """

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="SEM037", **kwargs)


class TemporaryMutationError(SemanticError):
    """Escribir en una COPIA temporal: el cambio se perdería al terminar la
    sentencia.

    ``v[i]`` sobre un tipo con ``__index__`` (un ``Vector``) y la llamada a una
    función que devuelve por valor entregan una COPIA, como al ligarla a una
    variable. Escribir en ella (``v[i].n = 5``, ``dame().n = 5``) o llamar
    sobre ``v[i]`` a un método que modifica su receptor (``v[i].push(x)``, que
    declara ``ptr mutable self``) cambiaría la copia, y la copia muere al
    terminar la sentencia: el programa compilaría y no haría nada.

    Antes funcionaba por accidente: el valor devuelto quedaba enlazado al
    original y la escritura llegaba al elemento guardado. Desde que devolver
    por valor copia, la única forma de modificar un elemento es pedirlo
    PRESTADO y mutable, de forma explícita: ``v.at_mut(i).n = 5`` o
    ``v.at_mut(i).push(x)`` (un ``T ptr mutable``). Un ``Dictionary`` tiene lo
    mismo por clave (``d.at_mut(k)``).

    Llamar a un método que modifica sobre el RESULTADO de una llamada
    (``abrir(...).write(...)``) sí se acepta: ese valor es nuevo y no es copia
    de nada guardado, y el método puede hacer algo más que cambiarlo (escribir
    un archivo).
    """

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="SEM041", **kwargs)
