.. _ref-declaraciones:

Declaraciones
=============

Este capítulo dice cómo se declaran funciones, métodos, traits, genéricos y
lo que el programa le pide al entorno. Cómo se declaran los tipos (structs,
enums, tipos opacos) está en :ref:`ref-datos`; las variables, en
:ref:`ref-declaracion-variables`.

.. _ref-funciones:

Funciones
---------

.. code-block:: ebnf

   function_decl = "fn" name [ type_params ] "(" [ param { "," param } ] ")"
                   [ "->" type ] ( block | ";" ) ;
   param         = type name ;

Una función declara sus parámetros, cada uno con su tipo, y su tipo de
retorno tras ``->``. Sin ``->`` el retorno es ``void``. No hay valores por
defecto para los parámetros, ni sobrecarga: dos funciones con el mismo
nombre en el mismo archivo son ``SEM002``.

Cómo se pasa cada argumento lo decide el tipo del parámetro (ver
:ref:`ref-pasar-y-devolver`): por valor, el parámetro es dueño de una copia o
de lo que se movió; ``T ptr`` y ``T ptr mutable`` son préstamos.

Una función se puede llamar antes de su declaración en el archivo. Las
funciones del nivel superior son también valores (ver
:ref:`ref-tipos-funcion`).

.. _ref-prototipos:

Prototipos: lo que pone el host
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Una función declarada **sin cuerpo**, terminada en ``;``, es un
**prototipo**: su implementación la pone el entorno de ejecución (el
*host*). Así se escriben las primitivas de la librería estándar, como
escribir en la salida o reservar memoria, con un nombre ``__x__``
(``fn __write__(str s) -> void;``). Un ``__cast__`` también puede ser un
prototipo, y entonces la conversión la ejecuta el host.

Cada motor liga el prototipo por su nombre a su propia implementación. La
lista de primitivas que tiene cada motor está en
``stdlib/LLAMADAS_AL_HOST.md``. Un prototipo es algo de la librería estándar,
no del programa del usuario: para llamar a código propio en C++ está
``#extern cpp`` (ver abajo).

.. admonition:: No especificado

   Hoy cualquier archivo puede declarar un prototipo, y nada comprueba su
   firma contra la primitiva real. Un prototipo sin primitiva compila y es
   ``RT008`` al ejecutar. Uno con el nombre de una primitiva y otra firma
   compila, y hace fallar al intérprete (``ICE000``) o a la VM, que llega a
   terminar con un fallo de segmentación (``c_errorstfix.md``, 3c y UB-7).
   Falta decidir si los prototipos se reservan a ``lib/`` y si su firma se
   comprueba al compilar.

.. _ref-visibilidad:

Visibilidad
-----------

.. code-block:: ebnf

   visibility = "public" | "private" | "internal" ;

Una declaración del nivel superior de una librería puede llevar delante una
de tres palabras, que dicen desde dónde se puede usar:

.. table::
   :widths: auto

   ==============  ===========================================
   Palabra         Se ve desde
   ==============  ===========================================
   ``public``      cualquier archivo que importe la librería
   ``private``     los archivos de su mismo paquete
   ``internal``    solo su propio archivo
   ==============  ===========================================

Sin ninguna, la declaración es ``public``. Usar desde afuera algo
``internal`` es ``SEM011``, y el mensaje dice que existe pero es interno.
Para que un tipo y sus métodos o dunders crucen la frontera de la librería,
los dos tienen que ser visibles.

.. admonition:: No especificado

   Hoy una función ``private`` de una librería que está en la misma carpeta
   que el programa se puede llamar desde el programa. Falta precisar qué
   cuenta como "el mismo paquete" para un programa suelto.

.. admonition:: Diseño (todavía no implementado)

   La visibilidad de los **campos** de un struct llegará junto con el bucle
   ``for``. Hoy todo campo de un tipo visible se puede leer y escribir.

.. _ref-metodos:

Métodos: ``@impl``
------------------

.. code-block:: ebnf

   impl_block = "@impl" IDENTIFIER [ type_params ] "{" { method } "}" [ ";" ] ;
   method     = "fn" IDENTIFIER [ type_params ] "(" param { "," param } ")" [ "->" type ] block ;

Un bloque ``@impl Tipo { ... }`` declara **métodos** de ``Tipo``. El primer
parámetro de cada método es el **receptor**, y su tipo dice qué puede hacer
el método con él: ``Tipo ptr`` para leerlo, ``Tipo ptr mutable`` para
modificarlo. El nombre del receptor es libre (``self`` es la costumbre).

``x.metodo(a)`` llama al método con ``x`` prestado como receptor.
``Tipo.metodo`` es la función misma, con el receptor como primer argumento:
es un valor de tipo ``fn(Tipo ptr, ...) -> R`` y se llama
``Tipo.metodo(&x, a)``.

.. code-block:: srcx

   #from io #import stdp

   struct { int value; } Counter;

   @impl Counter {
       fn get(Counter ptr self) -> int { return self.value; }
       fn bump(Counter ptr mutable self) -> void { self.value++; }
   }

   fn main() -> int {
       var Counter c = Counter{ value: 1 };
       c.bump();
       var fn(Counter ptr) -> int read = Counter.get;
       stdp.println(f"{c.get()} {read(&c)}");    // -> 2 2
       return 0;
   }

Un tipo genérico declara sus métodos en un ``@impl`` con sus parámetros
(``@impl Box<T> { ... }``). Un bloque puede ponerles **cotas**
(``@impl Vector<T: Ord> { fn sort(...) }``): esos métodos solo existen para
las instancias que las cumplen (``SEM039`` si no). Un método también puede
tener **sus propios** parámetros de tipo (``fn map<U>(...)``), que no repiten
los del bloque (``SEM002``).

.. _ref-especificadores:

Hooks y dunders
---------------

Una función cuyo nombre tiene la forma ``__x__`` puede llevar delante una de
dos palabras, y la palabra dice qué es:

``hook fn __x__``
   Un **hook**: la conexión de un tipo con una operación del lenguaje. El
   nombre tiene que ser del vocabulario fijo (``SEM018`` si no) y la firma la
   de su hook (``SEM006``). Nadie lo llama por su nombre: lo llama la
   operación. Ver :ref:`ref-hooks`.

``dunder fn __x__``
   Un **dunder**: un método que el programa inventa. Su primer parámetro es
   el receptor, y se llama por su nombre sobre un valor
   (``counter.__next__()``). Dos tipos pueden tener cada uno su propio
   ``__next__``.

Sin ninguna de las dos, ``fn __x__`` es una función corriente que se llama
así.

Un proyecto puede añadir hooks propios al vocabulario, declarándolos en
Python con HTIMS (ver :doc:`../repo/htims`). Esos se llaman por su nombre,
porque el lenguaje no tiene una operación que los dispare.

.. _ref-traits:

Traits
------

.. code-block:: ebnf

   trait_decl   = "@trait" [ visibility ]
                  ( "struct" "{" { trait_method } "}" IDENTIFIER ";" | trait_method ) ;
   trait_method = [ specifier ] "fn" name "(" [ trait_param { "," trait_param } ] ")"
                  [ "->" type ] ";" ;

Un **trait** es un contrato con nombre: los métodos que un tipo tiene que
tener para cumplirlo. En el trait, ``self`` es "el tipo que lo cumpla". Un
tipo **declara** que lo cumple con ``@impl(Contrato)`` delante de su
declaración, y el compilador lo comprueba: si falta un método o su firma no
coincide, es ``SEM021``. Un trait puede pedir métodos de un ``@impl`` y
dunders.

.. code-block:: srcx

   #from io #import stdp

   @trait struct {
       fn area(self ptr s) -> int;
   } Shape;

   @impl(Shape) struct { int r; } Circle;
   @impl Circle { fn area(Circle ptr self) -> int { return 3 * self.r * self.r; } }

   @impl(Shape) struct { int side; } Square;
   @impl Square { fn area(Square ptr self) -> int { return self.side * self.side; } }

   fn twice<T: Shape>(T ptr s) -> int { return 2 * s.area(); }

   fn main() -> int {
       var Circle c = Circle{ r: 1 };
       var Square q = Square{ side: 3 };
       stdp.println(f"{twice(&c)} {twice(&q)}");   // -> 6 18
       return 0;
   }

Un trait no tiene código: no hay métodos por defecto ni herencia entre
traits. Se usa como **cota** de un genérico (abajo).

.. note::

   **Estado:** llamar a un método a través de una cota (``s.area()`` con
   ``T: Shape``) solo funciona en el intérprete; la VM lo rechaza con
   ``VM003``. Un trait de otra librería todavía no puede ser cota
   (``SEM021``).

.. _ref-funciones-genericas:

Genéricos
---------

.. code-block:: ebnf

   type_params = "<" type_param { "," type_param } ">" ;
   type_param  = IDENTIFIER [ ":" bound { "+" bound } ] ;
   bound       = qualified_name ;

Una función, un struct, un enum, un tipo opaco o un bloque ``@impl`` pueden
tener **parámetros de tipo**. El cuerpo de un genérico se comprueba **una
vez**, sin saber con qué se instanciará. Por eso, sobre un valor de tipo
``T`` sin cota, el cuerpo **no** puede llamar a un método, leer un campo ni
indexar (``SEM043``): ``T`` no promete nada.

Lo que el **lenguaje** hace por su cuenta sí vale sobre un ``T``, y se
comprueba en cada instancia con el tipo concreto: compararlo con ``==``,
ordenarlo con ``<`` (``SEM039`` si la instancia no se ordena), ``hash``,
copiarlo (``SEM038`` si tiene destructor), destruirlo y escribirlo en una
f-string.

.. _ref-cotas:

Cotas
~~~~~

Una **cota** dice qué cumple un parámetro de tipo: ``<T: Ord>``,
``<T: Shape + Print>``. Dentro del cuerpo, ``T`` ofrece lo que sus cotas
prometen, y eso se comprueba en la **definición**. En cada llamada, el tipo
concreto tiene que cumplirlas, y si no, el error sale en la llamada,
diciendo qué cota falta y, si el tipo se dedujo, desde qué argumento.

Una cota nombra un trait del archivo o uno de los cuatro **conceptos**
nativos, que se cumplen solos:

.. table::
   :widths: auto

   =========  ===================================================================
   Concepto   Lo cumplen
   =========  ===================================================================
   ``Eq``     todos los tipos
   ``Ord``    los números, ``char``, ``str``, ``byte``, los enums sin datos y los
              tipos con ``__cmp__``
   ``Hash``   ``int``, ``bool``, ``char``, ``str``, ``byte``, los enums sin datos y
              los tipos con ``__hash__``
   ``Print``  los primitivos y los tipos con ``__print__``
   =========  ===================================================================

Los nombres de los conceptos no son palabras reservadas ni hay que
importarlos: solo existen en la posición de una cota, y un trait del archivo
con el mismo nombre manda sobre el concepto.

Una cota en un **tipo** (``struct { K key; V value; } Entry<K: Ord, V>;``)
la tiene que cumplir todo uso del tipo: una anotación, un literal.

.. _ref-deduccion:

Deducción de los argumentos de tipo
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Al llamar a una función genérica, sus argumentos de tipo se escriben
(``largest<int>(3, 9)``) o se **deducen** de los argumentos. No es inferencia:
el tipo ya está escrito en el argumento, y solo se lee de ahí. Las reglas son
un subconjunto de las de los templates de C++:

- Se deduce de cada argumento contra su parámetro, solo en las formas ``T``,
  ``T ptr``, ``T?``, ``Nombre<..T..>`` (también anidado) y
  ``fn(..T..) -> R``.
- **Sin conversiones**: el argumento tiene que tener la forma del parámetro.
  Un ``int`` no liga el ``T`` de un ``T?``. Un ``int ptr mutable`` sí liga el
  de un ``T ptr``, porque la mutabilidad es del puntero.
- Dos argumentos que dan tipos distintos para el mismo ``T`` son ``AST007``:
  no se elige uno.
- Un parámetro que solo aparece en el retorno, o del que solo llega un
  ``null``, no se deduce: se escribe.
- Un literal entero liga ``int``.
- O se escriben **todos** los argumentos de tipo, o **ninguno**
  (``SEM027``).
- Las cotas se comprueban **después** de deducir.

.. code-block:: srcx

   #from io #import stdp

   fn largest<T: Ord>(T a, T b) -> T {
       if (a < b) { return b; }
       return a;
   }

   fn main() -> int {
       stdp.println(f"{largest(3, 9)} {largest("pera", "manzana")} {largest<int>(-1, -2)}");
       // -> 9 pera -1
       return 0;
   }

Del diseño de los templates de C++ quedaron fuera, a propósito, la
especialización, SFINAE, las plantillas variádicas y la metaprogramación.

.. admonition:: Diseño (todavía no implementado)

   Los parámetros que no son tipos (``<int N>``) y los argumentos de tipo
   por defecto están aplazados, junto con el recorrido y el ``for``.

.. _ref-decoradores:

Decoradores
-----------

Un **decorador** es un ``@nombre`` delante de una declaración. El lenguaje
define dos: ``@impl`` (métodos, y ``@impl(Contrato)`` para declarar que un
tipo cumple un trait) y ``@trait``. La gramática admite la forma general
``@nombre(a, b)`` delante de una función, un struct o un enum.

.. admonition:: No especificado

   Un decorador que el lenguaje no define se acepta hoy sin aviso y no hace
   nada. Falta decidir si es un error o si queda reservado para extensiones.

.. _ref-extern:

Código C++: ``#extern cpp``
---------------------------

.. code-block:: ebnf

   extern_block = "#extern" "cpp" [ "requires" "(" STRING_LIT { "," STRING_LIT } ")" ] RAW_BLOCK ;

Un bloque ``#extern cpp { ... }`` contiene código C++ que se compila con el
programa. Las funciones que expone, declaradas ``extern "C"``, se llaman
desde suriaX a través de un **prototipo** con el mismo nombre. ``requires``
añade banderas para el compilador de C++ (librerías, rutas).

.. code-block:: srcx
   :class: fragmento

   #from io #import stdp

   #extern cpp {
       #include <cstdint>
       extern "C" int64_t twice(int64_t x) { return x * 2; }
   }

   fn twice(int x) -> int;

   fn main() -> int {
       stdp.println(f"{twice(21)}");   // -> 42
       return 0;
   }

El contrato es ``extern "C"``: los tipos de la frontera son enteros de 64
bits y ``double``. Una excepción de C++ no puede cruzar la frontera. Hace
falta un compilador de C++ en la máquina.

.. admonition:: No especificado

   Nada compara hoy el prototipo con la firma de C++: con un argumento de
   menos, la función lee un registro sin valor. Y si el código C++ no
   compila, el error sale al **ejecutar** (``RT008``), no al compilar.
