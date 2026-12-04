.. _lib-builtins:

Funciones integradas
====================

Cuatro nombres están disponibles en todo programa sin importar nada. No son
palabras reservadas: una función del programa con el mismo nombre manda
sobre ellas.

``print(x, ...)``
   Escribe cada argumento en la salida estándar, separados por **un
   espacio** y **sin** salto de línea al final. Cada argumento tiene que
   cumplir ``Print``: un primitivo se escribe como en una f-string, y un tipo
   con ``__print__`` se escribe con ese hook. Los argumentos se evalúan y se
   escriben en orden. Solo vale como sentencia, con al menos un argumento
   (``SEM008``). Un enum sin datos no se imprime con ``print`` (al ejecutar
   es un entero): se escribe en una f-string.

``len(x)``
   El largo de ``x``: los caracteres de un ``str`` o lo que diga el
   ``__len__`` de su tipo. Exactamente un argumento.

``hash(x)``
   Un ``int`` que resume ``x``, para guardarlo en un diccionario. Lo tienen
   los primitivos salvo ``float``, los enums sin datos y los tipos con
   ``__hash__``. Dos valores iguales dan el mismo hash.

``sizeof(T)``
   El tamaño que declara el ``__sizeof__`` de ``T``. Recibe un **tipo**, no
   un valor. Un primitivo no tiene tamaño en el lenguaje.

.. code-block:: srcx

   #from io #import stdp

   fn main() -> int {
       var int n = 42;
       print("total:", n, 1.5, true);              // -> total: 42 1.5 true
       stdp.println("");
       stdp.println(f"{len("suriaX")} {hash(7) == hash(7)}");   // -> 6 true
       return 0;
   }

Los **conceptos** ``Eq``, ``Ord``, ``Hash`` y ``Print``, que un genérico
pide como cota, tampoco se importan (ver :ref:`ref-cotas`).
