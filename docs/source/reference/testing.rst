.. _ref-pruebas:

Pruebas
=======

Las pruebas son parte del lenguaje: se escriben en el mismo archivo que el
código que prueban, con ``test`` y ``expect``, y se corren con ``--test``.

.. code-block:: ebnf

   test_decl   = "test" STRING_LIT block
                 [ "errfinally" block ] [ "finally" block ] [ ";" ] ;
   expect_stmt = "expect" "(" expression ")" ( block [ ";" ] | ";" ) ;

.. _ref-test:

``test``
--------

``test "nombre" { ... }`` declara una prueba en el nivel superior del
archivo. No es una función: no tiene firma ni se llama. Una compilación
normal la valida y la lleva en el HIR, pero no la ejecuta: ``--run`` corre
``main`` (o el script) e ignora las pruebas. ``--test`` hace lo contrario:
corre las pruebas, en el orden en que están escritas, y no corre ``main``.

.. code-block:: console

   $ python compiler/main.py programa.srcx --test
     PASS  twice doubles
     FAIL  fails with details  (expect falló: got == 5  (izquierda: 4, derecha: 5)  [12:5])

   tests: 1 pasaron, 1 fallaron

Cada prueba corre **aislada**: sus globales (y las de sus librerías) se
inician antes de ella y se destruyen al terminarla, así que el resultado no
depende del orden. El código de salida de ``--test`` es 1 si alguna prueba
falla.

Una prueba **falla** si un ``expect`` no se cumple, si sale de ella una
excepción que nadie atrapa o si ocurre un error de ejecución. Una prueba sin
ningún ``expect`` es ``PAR029``: pasaría siempre sin haber comprobado nada.

.. _ref-expect:

``expect``
----------

``expect (condición);`` comprueba algo. La condición es un ``bool``. Si se
cumple, la prueba sigue. Si no, la prueba **termina ahí** como fallida, y el
informe cita la condición tal como se escribió y, si es una comparación, el
valor de cada lado.

- Puede llevar un bloque, que corre **solo si se cumplió**:
  ``expect (r == 42) { ... }``.
- Solo vale dentro del cuerpo de un ``test`` (``PAR013`` fuera de uno, y
  también dentro de una lambda o de un ``errfinally``/``finally``).
- Un ``expect`` que falla **no es una excepción**: ningún ``catch`` lo
  atrapa, así que una prueba no puede rescatarse de su propia comprobación.
  Los ``finally`` de los ``try`` que atraviesa sí corren, y los valores con
  destructor que estaban vivos se destruyen.
- No es una aserción del programa: no existe fuera de las pruebas.

.. _ref-errfinally:

``errfinally`` y ``finally``
----------------------------

Después del cuerpo, una prueba puede llevar dos cláusulas, las dos
opcionales y en este orden:

- ``errfinally { ... }`` corre **solo si la prueba falló**. Existe solo en
  una prueba: en un ``try`` lo mismo lo dice un ``catch`` que relanza, pero
  un ``expect`` fallido no pasa por ningún ``catch``.
- ``finally { ... }`` corre **siempre**, después del ``errfinally``.

Cada cláusula tiene su propio ámbito, así que no ve los locales del cuerpo,
que ya murieron. No se sale de ella con ``return`` ni ``break``
(``PAR027``).

.. code-block:: srcx
   :class: fragmento

   #from io #import stdp

   var int counter = 0;
   fn twice(int x) -> int { return 2 * x; }

   test "twice doubles" {
       counter++;
       expect (twice(21) == 42);
       expect (counter == 1);        // las globales empiezan de cero en cada prueba
   }

   test "fails with details" {
       counter++;
       var int got = twice(2);
       expect (got == 5);            // falla: la prueba termina aquí
       stdp.println("never");
   } errfinally {
       stdp.println("errfinally");   // solo porque falló
   } finally {
       stdp.println("finally");      // siempre
   }

.. note::

   **Estado:** las pruebas corren en el intérprete. ``--test`` lo usa
   siempre, aunque la VM esté construida.

.. _ref-test-fase:

La directiva ``#test``
----------------------

``#test <fase>`` no tiene que ver con las pruebas: es una herramienta para
**ver** el compilador. Si un archivo empieza con ``#test lexer`` (o
``parser``, ``ast``, ``sem``, ``hir``), el compilador vuelca lo que esa fase
produce y termina. Tiene que ser lo primero del archivo (``PAR020``). Sin
tocar el archivo, ``--emit-stage <fase>`` hace lo mismo.
