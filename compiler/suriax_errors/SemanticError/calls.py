"""Llamadas, funciones como valores y lambdas."""

from __future__ import annotations

from typing import Any
from .base import SemanticError


class CallArityError(SemanticError):
    """Una llamada pasa un número de argumentos distinto al de los
    parámetros de la función resuelta."""

    def __init__(self, message: Any = "número de argumentos incorrecto", **kwargs: Any):
        super().__init__(message, code="SEM008", **kwargs)


class NotCallableError(SemanticError):
    """Llamar a algo que no es una función: ``n(3)`` con ``n`` un ``int``,
    ``p.noexiste()`` sobre un tipo que no declara ese método, ``s.k(1)`` con
    ``k`` un campo que no es de tipo función.

    Antes se aceptaba en silencio: la llamada no tenía tipo y la Semántica
    "no rechaza lo que no sabe". Pero aquí sí se sabe —el tipo del valor, o
    los métodos del tipo—, y el programa fallaba al ejecutar (``RT011``) lejos
    de la causa, o hacía otra cosa. Lo único que se puede llamar es una
    función: la declarada por su nombre, un valor de tipo ``fn(...) -> R``
    (una variable, un parámetro, un campo, un elemento) o un método del tipo
    del receptor.

    Un ``(fn(...) -> R)?`` SÍ se puede llamar: si vale ``null`` es un error
    de ejecución, como leer un campo a través de un puntero nulo.
    """

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="SEM042", **kwargs)


class InvalidFunctionValueError(SemanticError):
    """Un nombre de función que no puede usarse como VALOR.

    Son valores las funciones del módulo, las de una librería (``lib.f``) y
    los métodos de ``@impl`` escritos ``Tipo.metodo`` (el receptor ya es
    explícito: ``Punto.distancia`` es un ``fn(Punto ptr) -> int``). No lo son:

    - un ``hook``/``dunder`` (``__free__``, ``__aplica__``): los invoca el
      lenguaje o se llaman sobre su receptor, no se pasan;
    - un PROTOTIPO (``fn f(int x) -> int;``): su cuerpo lo pone el host o un
      ``#extern``, y no hay una función del programa que entregar;
    - una función GENÉRICA, ni siquiera instanciada: el valor tendría que
      llevar sus tipos y el HIR todavía no los transporta (se envuelve en una
      función con los tipos escritos);
    - un método de un tipo genérico (``Vector.push``), por lo mismo;
    - un método cuyo receptor se recibe por VALOR y tiene destructor: llamado
      como función, el llamador le cedería un dueño que el método no destruye.
    """

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="SEM044", **kwargs)


class LambdaOutOfPlaceError(SemanticError):
    """Una ``lambda`` fuera del UNICO sitio donde vale: el argumento de una
    llamada cuyo parametro esta ESCRITO como ``fn(...) -> R``.

    Una lambda lee los locales y parametros de quien la escribe sin copiarlos
    ni moverlos (captura de solo lectura). Eso es seguro sin analizar vidas
    porque NO ESCAPA: muere antes de que termine la llamada que la recibe, y
    lo que lee sigue vivo mientras tanto. Guardarla en una variable, un campo
    o un vector, devolverla, compararla, o pasarla a un parametro que no es un
    tipo funcion escrito (un ``T``, un ``(fn(...) -> R)?``, un prototipo del
    host) la dejaria vivir mas que sus capturas. Lo que si puede escapar es
    una funcion con NOMBRE, que no captura nada.
    """

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="SEM050", **kwargs)


class FunctionParameterEscapeError(SemanticError):
    """Un parametro de tipo ``fn(...) -> R`` usado de otra forma que
    LLAMARLO o PASARLO a otro parametro de tipo funcion.

    Es la otra mitad de que una lambda no escape: la lambda llega a la
    funcion por un parametro de tipo funcion, y si la funcion pudiera
    guardarlo (en un campo, una global, un vector), devolverlo o pasarlo a un
    ``T``, la lambda viviria mas que los locales que lee. Por eso un
    parametro asi es PRESTADO, como un ``ptr``: se usa durante la llamada y
    nada mas. Quien necesite guardar una funcion que recibe declara el
    parametro ``(fn(...) -> R)?``, que no admite lambdas.
    """

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="SEM051", **kwargs)
