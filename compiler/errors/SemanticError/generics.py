"""Genéricos: copias de un dueño, orden por instancia, miembros sin cota."""

from __future__ import annotations

from .base import SemanticError


class GenericOwnerCopyError(SemanticError):
    """Un GENÉRICO que copia su ``T``, instanciado con un tipo con destructor.

    ``Vector<T>.get`` devuelve una COPIA del elemento. Con ``T = int`` es lo
    correcto; con ``T = R`` (``R`` con ``__free__``) la copia y el elemento
    serían dos dueños del mismo recurso, y su destructor correría dos veces.
    El cuerpo del genérico no está mal —no sabe con qué se instanciará—: lo
    que está mal es ESTA instancia, y por eso el error sale en la llamada y
    dice dónde copia el genérico.

    La salida es una operación que PRESTE (un puntero: ``v.at(i)``) o que
    SAQUE el valor (``v.take(i)``, ``move``). Es la regla de C++ (un
    ``std::vector<std::unique_ptr<T>>`` no se copia) y la de Rust (``T:
    Clone``), dicha en el sitio de la instancia.
    """

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="SEM038", **kwargs)


class GenericNotOrderableError(SemanticError):
    """Un GENÉRICO que ORDENA su ``T`` (``a < b``), instanciado con un tipo
    que no se ordena.

    Dentro de ``fn menor<T>(T a, T b)`` o de ``Vector.sort``, ``a < b`` no se
    puede decidir: depende de con qué se instancie. Con ``T = int`` o ``T =
    str`` el orden es el nativo; con un tipo propio, el que da su ``__cmp__``.
    Un tipo sin orden —un ``struct`` sin ``__cmp__``, un ``T?``, un ``bool``—
    hace imposible ESTA instancia, y por eso el error sale en la llamada (no
    en el cuerpo del genérico, que no está mal) y dice dónde ordena.

    Se arregla declarando el orden del tipo, ``hook fn __cmp__(P ptr a, P ptr
    b) -> int``: negativo si ``a`` va antes, cero si empatan, positivo si va
    después. Es la regla de Rust (``T: Ord``) dicha en el sitio de la
    instancia, como ``SEM038``.
    """

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="SEM039", **kwargs)


class UnboundedGenericMemberError(SemanticError):
    """Un método, un campo o ``[]`` sobre un valor de un parámetro de tipo
    SIN cota: ``x.aplica(1)``, ``x.campo``, ``x[i]`` con ``x: T``.

    El cuerpo de un genérico se comprueba UNA vez, sin saber con qué se
    instanciará, y un ``T`` sin cota no promete nada: ningún método, ningún
    campo, ningún ``__index__``. Antes se dejaba pasar y cada instancia
    fallaba a su manera: ``RT011`` al ejecutar con un tipo que no lo tenía, o
    —peor— el tipo equivocado pasaba en silencio (``map<str>(&v, "hola")``
    metía los caracteres de la cadena en un ``Vector<int>``).

    Lo que el LENGUAJE hace por su cuenta sobre un ``T`` sigue valiendo, porque
    cada instancia lo comprueba con su tipo concreto: ``==`` (``__eq__``),
    ``<`` (``__cmp__``, ``SEM039``), ``hash`` (``__hash__``), copiar
    (``SEM038``), destruir (``__free__``) y escribirlo en un f-string. Lo que
    se rechaza es pedirle a ``T`` algo por su NOMBRE. Cuando el lenguaje tenga
    cotas (``fn f<T: trait>``), una cota dirá qué métodos tiene ``T``; hasta
    entonces, para pasar comportamiento a un genérico se pasa una función
    (``fn(T) -> R``). El indexado crudo de un bloque (``T ptr``) no entra
    aquí: ``self.datos[i]`` es memoria, no un método de ``T``.
    """

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="SEM043", **kwargs)
