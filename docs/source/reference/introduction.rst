.. _ref-introduccion:

Introducción
============

Esta referencia describe el lenguaje suriaX en su versión |version|. Habla
del lenguaje, no del compilador: dice qué significa un programa, no cómo se
traduce. Lo segundo está en la parte "Dentro del compilador" del índice.

Está escrita para quien ya programa y necesita la regla exacta: qué acepta
la gramática, qué tipo tiene una expresión, cuándo se destruye un valor, qué
error da cada caso. Intenta ser precisa sin ser formal. Cuando una regla
tiene un porqué que no es evidente, se dice en una frase. Cuando hay un
diagnóstico, se nombra su código (``SEM032``, ``RT003``…); el catálogo
completo está en :doc:`../errors`.

.. _ref-normativo:

Qué es normativo
----------------

La referencia describe el **lenguaje tal como está decidido**. Las
decisiones de diseño las toma el mantenedor del proyecto, y cada una se
registra con su porqué. Lo que el compilador de hoy todavía no hace se
describe igual, porque es parte del lenguaje, pero marcado con su
**estado**, para que nadie escriba un programa contando con algo que aún no
compila.

Hay un compilador, la **V0** (en Python), y tres formas de ejecutar lo que
produce: el **intérprete**, la **VM** (en C++) y el **target web**
(WebAssembly). El intérprete es el motor de referencia, el que se pone al
día primero con cada cambio del lenguaje. La regla del proyecto es que un
motor que todavía no sabe hacer algo lo **rechaza** con su propio código
(``VM001``, ``WEB100``…) y nunca hace otra cosa en silencio. Cuando un motor
hace algo distinto de lo que dice esta referencia, es un error del motor. Se
anota en ``c_errorstfix.md``, la lista de lo que falla en la versión
publicada.

.. _ref-estados:

Cómo se marca el estado
~~~~~~~~~~~~~~~~~~~~~~~~

Lo que no lleva ninguna marca funciona en el intérprete y en la VM. Lo
demás lleva una de estas tres:

.. note::

   **Estado:** existe, con límites. Por ejemplo, "solo en el intérprete: la
   VM lo rechaza con ``VM002``". El programa compila y se ejecuta con
   ``--run interpreter``.

.. admonition:: Diseño (todavía no implementado)

   Está decidido y forma parte del lenguaje, pero el compilador todavía no
   lo acepta. El texto describe cómo será. Sus ejemplos no se ejecutan.

.. admonition:: No especificado

   Nadie lo ha decidido todavía. El texto dice qué hace hoy el intérprete,
   y ese comportamiento **no** es una garantía: puede cambiar cuando se
   decida.

El target web ejecuta un subconjunto del lenguaje. Lo que admite se
describe en :doc:`../web_target`, y esta referencia no lo repite en cada
sección.

.. _ref-notacion:

Notación
--------

La sintaxis se describe con una variante de EBNF, la misma de la
:ref:`gramática completa <ref-gramatica>`:

.. code-block:: ebnf

   regla      = otra_regla "literal" ;       (* "=" define, ";" termina *)
   opcional   = [ "a" ] ;                    (* cero o una vez *)
   repeticion = { "a" } ;                    (* cero o más veces *)
   grupo      = ( "a" | "b" ) "c" ;          (* "|" separa alternativas *)
   especial   = ?descripción en prosa? ;     (* lo que no se escribe con símbolos *)

Entre comillas va el texto exacto que aparece en el programa. Los nombres
en mayúsculas (``IDENTIFIER``, ``INT_LIT``) son **tokens**, las piezas que
entrega el análisis léxico (:ref:`ref-lexico`). Los nombres en minúsculas son
reglas de la gramática.

Los ejemplos de código son programas completos. Cada uno se compila y se
ejecuta en la prueba de la documentación (``test/docs_examples.py``), así
que lo que muestran es lo que hace el compilador. Un comentario
``// -> x`` indica lo que imprime una línea. Algunos ejemplos no se
ejecutan: los que enseñan un error, los trozos que continúan otro ejemplo y
los de algo que todavía es diseño.

.. code-block:: srcx

   #from io #import stdp

   fn main() -> int {
       stdp.println("hola");   // -> hola
       return 0;
   }

.. _ref-organizacion:

Cómo está organizada
--------------------

El orden va de lo pequeño a lo grande:

- :doc:`lexical`: cómo se parte el texto en tokens (identificadores,
  palabras reservadas, literales, comentarios).
- :doc:`datamodel`: qué valores y tipos existen, y qué se puede hacer con
  cada uno (comparar, ordenar, imprimir, convertir). Los hooks.
- :doc:`ownership`: quién es dueño de cada valor, cuándo se destruye y qué
  es un préstamo.
- :doc:`execution`: en qué orden corre un programa, los ámbitos, las
  excepciones y cómo termina.
- :doc:`expressions`: operadores, precedencia, orden de evaluación, lambdas.
- :doc:`statements`: declarar, asignar, ``if``, ``while``, ``match``,
  ``try``, ``with``.
- :doc:`declarations`: funciones, métodos, traits, genéricos y cotas,
  visibilidad, ``#extern cpp``.
- :doc:`modules`: escribir una librería e importarla.
- :doc:`testing`: ``test`` y ``expect``.
- :doc:`grammar`: la gramática entera, en un solo lugar.
