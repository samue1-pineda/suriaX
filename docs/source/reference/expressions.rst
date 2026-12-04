.. _ref-expresiones:

Expresiones
===========

Una expresión calcula un valor. Este capítulo dice qué formas hay, cómo se
agrupan y qué valor da cada una. Las reglas de los tipos que intervienen
(igualdad, orden, conversiones) están en :ref:`ref-datos`.

.. _ref-precedencia:

Precedencia y asociatividad
---------------------------

De menor a mayor precedencia. Lo que está más abajo agrupa primero:
``a + b * c`` es ``a + (b * c)``.

.. table::
   :widths: auto

   ===============================================  ===========================  ==============
   Operadores                                       Qué son                      Asociatividad
   ===============================================  ===========================  ==============
   ``=`` ``+=`` ``-=`` ``*=`` ``/=`` ``%=``          asignación                   derecha
   ``&=`` ``|=`` ``^=`` ``<<=`` ``>>=``
   ``??``                                           desenvolver un ``T?``        derecha
   ``or``                                           "o" lógico                   izquierda
   ``and``                                          "y" lógico                   izquierda
   ``==`` ``!=``                                    igualdad                     izquierda
   ``<`` ``<=`` ``>`` ``>=``                        orden                        izquierda
   ``|``                                            "o" de bits                  izquierda
   ``^``                                            "o exclusivo" de bits        izquierda
   ``&``                                            "y" de bits                  izquierda
   ``<<`` ``>>``                                    desplazamientos              izquierda
   ``+`` ``-``                                      suma y resta                 izquierda
   ``*`` ``/`` ``%``                                producto, cociente, resto    izquierda
   ``not`` ``-`` ``~`` ``&`` (prefijos)             unarios                      —
   ``.x`` ``f(...)`` ``a[i]`` (sufijos)             acceso, llamada, índice      izquierda
   ===============================================  ===========================  ==============

Los operadores de bits están **por encima** de las comparaciones, como en
Python y en Rust (no como en C): ``x & 1 == 0`` es ``(x & 1) == 0``.

Las comparaciones **no se encadenan**: ``1 < 2 < 3`` compara un ``bool`` con
un ``int`` y es ``AST006``. Se escribe ``1 < 2 and 2 < 3``.

No hay operador ternario (``c ? a : b``). Un valor que depende de una
condición se calcula con un ``if`` o un ``match``.

.. _ref-orden-evaluacion:

Orden de evaluación
-------------------

Los operandos se evalúan **de izquierda a derecha**, y los argumentos de una
llamada también, en el orden en que están escritos. ``and``, ``or`` y ``??``
pueden no evaluar su lado derecho (ver abajo).

.. code-block:: srcx

   #from io #import stdp

   fn trace(str s, int v) -> int {
       stdp.print(s);
       return v;
   }

   fn main() -> int {
       var int x = trace("a", 1) + trace("b", 2) * trace("c", 3);
       stdp.println(f" {x}");    // -> abc 7
       return 0;
   }

.. admonition:: No especificado

   En una asignación a un índice, ``v[i] = f(...)``, no está decidido si se
   evalúa antes el índice o el valor. Hoy el intérprete evalúa primero el
   valor y la VM primero el índice, así que ``v[i] = inc(&i)`` da resultados
   distintos (``c_errorstfix.md``, 3c).

.. _ref-primarias:

Primarias
---------

.. code-block:: ebnf

   primary = name | literal | "(" expression ")" | "." name
           | "sizeof" "(" type ")" | "cast" "<" type ">" "(" expression ")"
           | "move" unary | lambda ;

- Un **nombre** se busca como dice :ref:`ref-nombres`.
- Un **literal** tiene su tipo natural (ver :ref:`ref-literales`).
- ``( e )`` agrupa, sin cambiar nada más.
- ``.campo`` es un campo del receptor de un ``with`` (ver :ref:`ref-with`).
- ``sizeof(T)`` vale lo que devuelve el ``__sizeof__`` de ``T``. Un tipo
  sin ese hook, y un primitivo, no tienen tamaño en el lenguaje
  (``SEM001``/``SEM006``): su representación es cosa de cada motor.
- ``cast<T>(e)`` convierte (ver :ref:`ref-conversiones`).
- ``move e`` transfiere la propiedad de ``e`` (ver :ref:`ref-move`).
- Una ``lambda`` es una función sin nombre (ver :ref:`ref-lambdas`).

.. _ref-accesos:

Acceso, llamada e índice
------------------------

**Campo: ``x.f``.** Lee el campo ``f`` de un struct. A través de un puntero
el acceso es el mismo (``p.f`` con ``p`` un ``T ptr``): el ``.`` sigue el
puntero solo. Escribir en un campo a través de un ``ptr`` de lectura es
``SEM015``. Sobre un módulo, ``m.f`` nombra lo que publica (ver
:ref:`ref-modulos`).

**Llamada: ``f(a, b)``.** Llama a una función, a un valor de tipo función o
a un método. Se comprueba el número de argumentos (``SEM008``), el tipo de
cada uno, sin conversiones (``AST006``), y su propiedad: pasar algo con
destructor a un parámetro por valor exige ``move`` (``SEM032``). Llamar a algo
que no es una función es ``SEM042``. Llamar a una función opcional que vale
``null`` es ``RT004``.

``x.m(a)`` llama al método ``m`` del tipo de ``x``, y el receptor se pasa
prestado: no hace falta escribir ``&x``. Si el método modifica su receptor
(``ptr mutable``), ``x`` tiene que poder modificarse.

Una llamada a una función genérica escribe sus argumentos de tipo
(``largest<int>(3, 9)``) o deja que se deduzcan (``largest(3, 9)``). O se
escriben todos o ninguno (ver :ref:`ref-deduccion`).

**Índice: ``a[i]``.** Sobre un ``str`` el índice es un ``int`` y da el
carácter ``i`` (un ``char``). Sobre un bloque de memoria (``T ptr`` de
``mem.reserve``) es un ``int`` y da la celda ``i``. Sobre un tipo con
``__index__`` llama a ese hook, y ``a[i] = v`` llama a ``__index_set__``: el
índice es del tipo que declara el hook (un ``int``, un ``str``…). Un índice fuera de rango
es ``EXC002``.

.. _ref-aritmetica:

Aritmética
----------

``+``, ``-``, ``*``, ``/`` y ``%`` operan entre dos valores **del mismo
tipo** numérico: ``1 + 2.0`` es ``AST006`` (se escribe
``cast<float>(1) + 2.0``). ``-x`` es el opuesto.

**Enteros.** La aritmética de ``int`` es de 64 bits y **envuelve** al
desbordar, en complemento a dos: ``9223372036854775807 + 1`` es el mínimo, y
``-min`` y ``min / -1`` también valen el mínimo. El cociente y el resto
**truncan hacia cero**, como en C: ``-7 / 2`` es ``-3`` y ``-7 % 2`` es
``-1``. Las dos reglas juntas cumplen ``(a / b) * b + a % b == a``.

Dividir o sacar el resto por un **cero escrito** (``x / 0``) es ``SEM035``.
Por un divisor que vale cero al ejecutar, es la excepción
``DivisionPorCero`` (``EXC001``), que se puede atrapar.

**Flotantes.** Siguen IEEE-754: ``1.0 / 0.0`` es ``inf`` y ``0.0 / 0.0`` es
``nan``, sin error. ``%`` entre flotantes también trunca hacia cero
(``-7.5 % 2.0`` es ``-1.5``).

**Cadenas.** ``+`` entre dos ``str`` las concatena. No hay otra aritmética
sobre cadenas: ``"ab" * 2`` es ``AST006`` (para repetir, ``text.repeat``).

.. code-block:: srcx

   #from io #import stdp

   fn main() -> int {
       var int big = 9223372036854775807;
       stdp.println(f"{-7 / 2} {-7 % 2} {7 % -2} {big + 1}");
       // -> -3 -1 1 -9223372036854775808
       stdp.println(f"{7.0 / 2.0} {-7.5 % 2.0} {"su" + "riaX"}");
       // -> 3.5 -1.5 suriaX
       return 0;
   }

.. _ref-bits:

Operadores de bits
------------------

``&``, ``|``, ``^``, ``~``, ``<<`` y ``>>`` operan sobre ``int``. Sobre
``byte`` valen ``&``, ``|``, ``^`` y ``~`` (los desplazamientos se hacen en
``int``). ``>>`` es **aritmético**: conserva el signo (``-8 >> 1`` es
``-4``). Un desplazamiento fuera de 0..63 (``1 << 64``, ``x >> -1``) es la
excepción ``DesplazamientoInvalido`` (``EXC005``).

.. code-block:: srcx

   #from io #import stdp

   fn main() -> int {
       stdp.println(f"{5 & 3} {5 | 3} {5 ^ 3} {~5} {-8 >> 1} {1 << 4}");
       // -> 1 7 6 -6 -4 16
       return 0;
   }

.. _ref-comparaciones:

Comparaciones
-------------

``==`` y ``!=`` comparan dos valores **del mismo tipo** (``AST006`` si no lo
son); ``<``, ``<=``, ``>`` y ``>=``, dos valores del mismo tipo ordenable. Las
dos dan un ``bool``. Qué es igual y qué se ordena para cada tipo está en
:ref:`ref-igualdad`.

.. _ref-logicos:

Operadores lógicos
------------------

``and``, ``or`` y ``not`` operan sobre ``bool`` y dan ``bool``. ``and`` y
``or`` **cortocircuitan**: si el lado izquierdo ya decide el resultado, el
derecho no se evalúa.

.. code-block:: srcx

   #from io #import stdp

   fn trace(str s, bool v) -> bool {
       stdp.print(s);
       return v;
   }

   fn main() -> int {
       var bool a = trace("a", false) and trace("b", true);   // no evalúa "b"
       var bool c = trace("c", true) or trace("d", true);     // no evalúa "d"
       stdp.println(f" {a} {c} {not a}");                     // -> ac false true true
       return 0;
   }

.. _ref-coalesce:

Desenvolver un opcional: ``??``
-------------------------------

``x ?? d`` vale el contenido de ``x`` si no es ``null``, y si lo es, ``d``.
``d`` **solo se evalúa si hace falta**.

- ``x`` tiene que ser un ``T?`` (si no lo es, el ``??`` no serviría para
  nada: ``AST006``) y ``d`` **exactamente** un ``T``, sin conversiones. El
  resultado es un ``T``.
- Asocia a la derecha: ``a ?? b ?? 0`` es ``a ?? (b ?? 0)``. Es la forma de
  usar otro opcional como respaldo.
- El resultado es una **copia** del contenido. Si ``T`` tiene destructor,
  eso es ``SEM032``: un opcional así se abre con ``match`` (ver
  :ref:`ref-match`).

.. code-block:: srcx

   #from io #import stdp

   fn find(int key) -> int? {
       if (key > 0) { return key * 10; }
       return null;
   }

   fn main() -> int {
       var int a = find(-1) ?? 0;
       var int b = find(-1) ?? find(2) ?? 0;
       stdp.println(f"{a} {b}");    // -> 0 20
       return 0;
   }

.. note::

   **Estado:** solo en el intérprete. La VM lo rechaza con ``VM002``.

.. _ref-construccion:

Construir structs y variantes
-----------------------------

.. code-block:: ebnf

   struct_literal = qualified_name [ type_args ]
                    "{" [ name ":" expression { "," name ":" expression } [ "," ] ] "}" ;

Un **literal de struct** nombra el tipo y da un valor a **cada** campo, en
cualquier orden (``SEM028`` si falta uno). Un tipo genérico lleva sus
argumentos (``Box<int>{ value: 1 }``), y uno de una librería se escribe
cualificado (``geo.Point{ x: 1, y: 2 }``).

Una **variante con datos** se construye llamándola: ``Shape.Circle(2)``,
``Result<int, str>.Ok(5)``. Una variante sin datos se nombra:
``Shape.Empty``. Llamar con argumentos a una variante sin datos es un error.

.. _ref-fstring-formato:

El formato de una f-string
--------------------------

Cada interpolación de una f-string (ver :ref:`ref-fstrings`) se convierte en
texto con estas reglas:

- ``{x}`` da el texto del valor (ver :ref:`ref-texto-de-un-valor`), y
  ``{x!r}`` su representación.
- Un **ancho** (``{x:8}``) rellena hasta ese número de caracteres. Un número
  se alinea a la derecha; lo demás, a la izquierda. Con un ``0`` delante
  (``{n:05d}``) un número se rellena con ceros, después del signo.
- ``d``, ``x``, ``X``, ``b`` y ``o`` valen para ``int`` y ``byte``: decimal,
  hexadecimal en minúsculas y en mayúsculas, binario y octal. Un negativo
  lleva el signo delante (``{-5:b}`` es ``-101``).
- ``f`` y la precisión (``{x:.3f}``) valen para ``float``: tantos decimales.
- Un formato que no corresponde al tipo del valor es ``AST006`` al compilar
  (``{2.5:d}``).

.. code-block:: srcx

   #from io #import stdp

   fn main() -> int {
       stdp.println(f"[{7:5}] [{"ab":5}] [{true:6}] [{2.5:8.3f}] [{-42:06d}]");
       // -> [    7] [ab   ] [true  ] [   2.500] [-00042]
       return 0;
   }

.. _ref-lambdas:

Lambdas
-------

.. code-block:: ebnf

   lambda       = "lambda" "(" [ param { "," param } ] ")" "->" type
                  ( ":" expression | lambda_block ) ;
   lambda_block = "{" { statement } "}" ;

Una **lambda** es una función sin nombre escrita donde se usa. Lleva **todos**
sus tipos escritos, el retorno incluido (``-> void`` si no devuelve nada).
Tiene dos formas: la **corta**, ``: expresión``, que es lo mismo que
``{ return expresión; }``, y la **de bloque**, con sentencias.

.. code-block:: srcx

   #from io #import stdp
   #import array.vector as vec

   struct { str name; int age; } Person;

   fn main() -> int {
       var vec.Vector<Person> people = vec.dynamic<Person>(3);
       people.push(Person{ name: "ana", age: 30 });
       people.push(Person{ name: "bea", age: 20 });
       people.push(Person{ name: "cris", age: 25 });
       people.sort_by(lambda (Person ptr a, Person ptr b) -> int: a.age - b.age);
       var int limit = 22;
       var int older = people.count_if(lambda (Person ptr p) -> bool { return p.age > limit; });
       stdp.println(f"{people.at(0).name} {older}");   // -> bea 2
       return 0;
   }

**Solo como argumento.** Una lambda solo puede ser el argumento de una
llamada cuyo parámetro está escrito como tipo función, ``fn(...) -> R``. En
cualquier otro sitio es ``SEM050``: no se guarda en una variable ni en un
campo, no se devuelve, no se compara ni se escribe. Para eso se usa una
función con nombre.

**El cuerpo es el de una función.** ``return`` sale de la lambda, no de la
función que la contiene. ``break`` y ``continue`` no la cruzan, y ``expect``
no vale dentro. En la forma corta, la expresión llega tan lejos como puede:
dentro de una f-string la lambda va entre paréntesis, porque el ``:`` sería
el del formato.

**Lee el entorno prestado.** Puede leer los locales y los parámetros de quien
la escribe, vivos, en su sitio, pero no modificarlos. Las reglas, y por qué
son seguras, están en :ref:`ref-capturas`. Una global no es una captura: la
lambda la ve como cualquier función.

.. note::

   **Estado:** solo en el intérprete. La VM las rechaza con ``VM004``.

.. _ref-asignacion-expresion:

La asignación
-------------

``x = e`` guarda el valor de ``e`` en ``x``, que tiene que ser algo
asignable: una variable ``var``, un campo, un elemento (``SEM003`` si es una
``const``). Las formas compuestas (``x += e``) son ``x = x + e``, con ``x``
evaluado una vez. Sus reglas como sentencia están en :ref:`ref-sentencia-asignacion`.

.. admonition:: No especificado

   La gramática trata la asignación como una expresión de la menor
   precedencia, y hoy vale como tal: ``x = y = 3`` asigna las dos, y
   ``print(x = 3)`` imprime 3. El diseño descarta "todo es expresión"; falta
   decidir si una asignación dentro de otra expresión debe ser un error.
