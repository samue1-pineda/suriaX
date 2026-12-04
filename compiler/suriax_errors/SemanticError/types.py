"""Tipos y valores: cast, void, tamaño infinito, aridad, literales, índices."""

from __future__ import annotations

from typing import Any
from ..error import Severity
from .base import SemanticError


class InvalidCastError(SemanticError):
    """``cast<T>(x)`` sin conversión definida: par de primitivos no
    permitido, o tipo nominal destino sin hook ``__cast__`` declarado."""

    def __init__(self, message: Any = "conversión 'cast' inválida", **kwargs: Any):
        super().__init__(message, code="SEM016", **kwargs)


class InvalidValueTypeError(SemanticError):
    """``void`` usado como tipo de un VALOR (variable, parámetro o campo).

    ``void`` significa "no hay valor": solo tiene sentido como tipo de
    retorno. Se comprueba en el único punto por el que pasan las tres
    posiciones de valor (``TypeBinder.bind``), no en cada una — así no puede
    quedar una sin cubrir, que es como ``struct { void v; }`` llegó a
    compilar.

    También un ARGUMENTO DE TIPO ``void`` (``Vector<void>``, ``make<void>``):
    el parámetro de tipo nombra el tipo de unos valores.
    """

    severity = Severity.PANIC

    def __init__(self, message: Any = "'void' no puede ser el tipo de un valor",
                 **kwargs: Any):
        super().__init__(message, code="SEM025", **kwargs)


class InfiniteSizeTypeError(SemanticError):
    """Un ``struct`` que se contiene a sí mismo POR VALOR.

    ``struct { S s; } S;`` no tiene tamaño finito: cada ``S`` contendría otro
    ``S``. La recursión legítima se escribe con un puntero
    (``struct { S ptr sig; } S;``), que sí tiene tamaño conocido — y es la
    misma distinción que gobierna la propiedad: un puntero no contiene, se
    refiere.
    """

    severity = Severity.PANIC

    def __init__(self, message: Any = "tipo de tamaño infinito", **kwargs: Any):
        super().__init__(message, code="SEM026", **kwargs)


class TypeArityError(SemanticError):
    """Un tipo generico usado con un numero de argumentos que no es el suyo.

    ``Vector<int, str>`` sobre un ``Vector<T>``, o ``Vector`` a secas cuando
    declara un parametro. Es la razon de que los parametros se escriban en la
    declaracion: sin ellos escritos, la aridad no seria comprobable.
    """

    severity = Severity.PANIC

    def __init__(self, message: Any = "numero de argumentos de tipo incorrecto",
                 **kwargs: Any):
        super().__init__(message, code="SEM027", **kwargs)


class IncompleteStructLiteralError(SemanticError):
    """Un literal de struct que deja campos sin valor.

    ``P{ a: 1 }`` sobre un ``struct { int a; int b; } P;`` construia un valor
    al que le FALTA ``b``: el programa compilaba y reventaba al leer ``p.b``,
    en runtime y lejos de la causa. No hay valor por defecto en suriaX —un
    campo sin escribir no tiene nada que leer—, asi que el literal es el unico
    sitio donde la ausencia se puede ver, y aqui se ve.
    """

    severity = Severity.PANIC

    def __init__(self, message: Any = "literal de struct incompleto",
                 **kwargs: Any):
        super().__init__(message, code="SEM028", **kwargs)


class NotIndexableError(SemanticError):
    """``x[i]`` sobre un tipo que nunca puede indexarse.

    Se escribia, compilaba, y reventaba en EJECUCION con ``RT014`` — un
    programa que el sistema de tipos podia haber rechazado al leerlo. El caso
    que lo destapo es el mas natural que hay: recorrer una cadena
    (``texto[i]``) despues de medirla con ``len``.

    Solo se rechaza lo que se SABE: los primitivos, que no tienen ni pueden
    tener ``__index__``. Un tipo nominal sin el hook se deja pasar — puede
    declararlo una libreria que esta pasada aun no vio, y el contrato de cero
    falsos positivos manda.

    Tambien ESCRIBIR por indice en un ``str`` (``s[0] = 'x'``): una cadena se
    lee por indice (nativo, da un ``char``) pero es inmutable. Era ``RT014``
    al ejecutar.
    """

    def __init__(self, message: Any = "el tipo no es indexable", **kwargs: Any):
        super().__init__(message, code="SEM031", **kwargs)


class ContainerOverflowError(SemanticError):
    """Se reservaron N espacios y hay mas de N ``push`` seguidos sobre ellos.

    ``int vec.Vector v[2];`` reserva DOS. El tercer ``push`` no cabe, y eso se
    puede ver sin ejecutar el programa cuando la capacidad es un literal y los
    ``push`` estan uno detras de otro en el mismo bloque: no hay condicion ni
    bucle que pueda cambiar la cuenta.

    Solo se reporta ese caso. Un ``push`` dentro de un ``if`` o de un ``while``
    depende de la ejecucion, y afirmar ahi que "no cabe" rechazaria programas
    correctos; esos siguen fallando en ejecucion, donde el vector lanza. La
    regla es la de siempre en este compilador: avisar de lo que se puede
    demostrar, callar donde habria falsos positivos, y no dejarlo pasar en
    silencio en ninguno de los dos casos.

    Que hacer: reserva mas espacio en la declaracion, o quita los ``push`` que
    sobran.
    """

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="SEM033", **kwargs)


class LiteralDivisionByZeroError(SemanticError):
    """``x / 0`` o ``x % 0`` con un cero ENTERO escrito en el fuente.

    Es la parte de la división por cero que se ve sin ejecutar: el texto ya
    dice que la operación no tiene resultado, y ningún ``try`` lo arregla.
    Cuando el divisor solo vale cero al ejecutar, es una excepción del
    programa (``EXC001``) que se puede atrapar como
    ``excepciones.DivisionPorCero``.
    """

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="SEM035", **kwargs)


class UninitializedVariableError(SemanticError):
    """``var T x;`` sin valor: toda variable nace con un valor de su tipo.

    Antes se aceptaba y ``x`` valía ``null`` aunque su tipo no lo admitiera:
    ``x + 1`` con ``var int x;`` era un fallo interno del intérprete y un
    ``bool`` sin valor tomaba la rama falsa de un ``if`` en silencio. El tipo
    prometía un ``int`` y entregaba otra cosa.

    Se rechaza en vez de dar un valor por defecto (``0``, ``false``, ``""``)
    porque un valor inventado esconde el olvido: el programa corre, con un
    dato que nadie escribió. Escribirlo cuesta tres caracteres y deja claro
    con qué empieza: ``var int x = 0;``. Si "todavía no hay valor" es un
    estado legítimo, se dice en el tipo: ``var int? x = null;``.

    No afecta a ``const type T;`` (eso declara un TIPO, no una variable) ni a
    los nombres que liga el lenguaje (``catch (e)``, ``case A(x)``, ``with``),
    que siempre nacen con un valor.
    """

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="SEM040", **kwargs)


class NarrowerTypeInSignatureWarning(SemanticError):
    """**Aviso**: una función de una librería se ve más que un tipo de su
    firma (``fn f() -> P`` con ``private struct P``, o un ``internal``).

    Quien puede llamar a ``f`` no puede NOMBRAR ``P``: como suriaX no tiene
    inferencia, ni siquiera puede guardar el resultado en una variable; solo
    usarlo de paso (``lib.f().n``). Es un aviso y no un error, como el lint
    ``private_interfaces`` de Rust (fue el error E0446 hasta que se vio que
    rechazaba programas correctos): el programa es válido, pero la API casi
    nunca es la que se quería. Solo en librerías; un hook no cuenta (se
    despacha por su tipo, no se llama por nombre).
    """

    severity = Severity.WARNING

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="SEM049", **kwargs)
