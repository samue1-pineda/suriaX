.. _lib-intro:

Cómo leer esta referencia
=========================

Cada página es un **paquete** de ``lib/``. Empieza con la forma de
importarlo y sigue con lo que publica: sus tipos, sus funciones y sus
métodos, cada uno con su firma escrita como en suriaX.

.. code-block:: text

   fn split(str s, str sep) -> vec.Vector<str>

En la firma de un método, el primer parámetro es el **receptor**
(``Vector<T> ptr self``), que en la llamada va delante del punto:
``v.push(x)``. Si es ``ptr mutable``, el método modifica el valor.

**Los alias de los ejemplos.** Un paquete se puede importar con cualquier
alias (ver :ref:`ref-importar`). Esta referencia usa siempre los mismos:

.. table::
   :widths: auto

   =========================================  ========
   Import                                     Alias
   =========================================  ========
   ``#from io #import stdp``                  ``stdp``
   ``#import text``                           ``text``
   ``#import array.vector as vec``            ``vec``
   ``#import collections.dictionary as dic``  ``dic``
   ``#import collections.pair as pr``         ``pr``
   ``#import func``                           ``func``
   ``#import result as res``                  ``res``
   ``#import excepciones as exc``             ``exc``
   ``#import mem``                            ``mem``
   ``#import sistema.archivos as arch``       ``arch``
   =========================================  ========

**Errores.** Una función que no puede hacer lo que se le pide **lanza** una
de las excepciones de :doc:`excepciones` (``IndiceFueraDeRango``,
``ErrorDeArchivo``, ``ConversionInvalida``, ``ValorInvalido``,
``NoEncontrado``…). Cada función dice cuáles. La posición que llevan es la de
la llamada en el programa, no una línea de dentro de la librería.

**Copias y préstamos.** Lo que devuelve un valor guardado en un contenedor
(``get``, ``v[i]``, ``values``) es una **copia**. Con un elemento que tiene
destructor, copiar no se puede (``SEM038``), y para eso están las
operaciones que **prestan** (``at``, ``at_mut``) o que **sacan** (``take``,
``pop``). Ver :ref:`ref-contenedores`.

**Estado.** Lo que no lleva marca funciona en el intérprete y en la VM. Hay
dos razones por las que algo solo funciona en el intérprete:

- usa algo del lenguaje que la VM todavía no ejecuta: funciones como valores
  (``VM001``), enums genéricos (``VM002``), lambdas (``VM004``);
- es una **llamada al host** que la VM todavía no tiene. En la VM es
  ``RT008`` al ejecutarla, que la nombra. La lista de qué llamada tiene cada
  motor está en ``stdlib/LLAMADAS_AL_HOST.md``.

Las de la segunda clase se marcan en cada función con **(solo intérprete)**.
El target web no tiene ninguna llamada al host salvo escribir en la salida:
rechaza ``sistema`` entero al compilar.
