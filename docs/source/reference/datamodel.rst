.. _ref-datos:

Modelo de datos
===============

Este capítulo dice qué valores existen, de qué tipo es cada uno y qué se
puede hacer con él: copiarlo, compararlo, ordenarlo, imprimirlo. Cuándo
nace y cuándo muere un valor, y quién es su dueño, está en
:ref:`ref-propiedad`.

.. _ref-tipos-reglas:

Las tres reglas del sistema de tipos
------------------------------------

**Estático.** Toda variable, parámetro, retorno y campo lleva su tipo
escrito, y el tipo de cada expresión se conoce al compilar. No hay
inferencia: el compilador no adivina el tipo de una variable a partir de su
valor. Lo único que se **deduce** son los argumentos de tipo de una llamada
genérica, y se leen de tipos que ya están escritos (ver
:ref:`ref-deduccion`).

**Fuerte.** No hay conversiones implícitas. Un ``int`` no se convierte en
``float`` porque el contexto lo pida, y no hay valores "verdaderos" ni
"falsos": la condición de un ``if`` es un ``bool`` y nada más (``if (n)``
con ``n`` un ``int`` es un error). Convertir se escribe, con ``cast<T>(x)``
(ver :ref:`ref-conversiones`). La única excepción es un **literal** numérico
cuyo rango se puede comprobar (ver :ref:`literales con rango comprobado <ref-rango-literal>`).

**Nominal.** Dos tipos son el mismo solo si tienen el mismo nombre. Dos
structs con los mismos campos y distinto nombre son tipos distintos. El
nombre incluye la unidad que lo declara: si dos librerías ``a`` y ``b``
declaran cada una un ``Node``, ``a.Node`` y ``b.Node`` son tipos distintos,
aunque dentro de cada librería se escriba ``Node`` a secas. Lo que se
asocia a un tipo (sus hooks, sus conversiones, el filtro de un ``catch``)
sigue esa misma identidad.

.. _ref-primitivos:

Tipos primitivos
----------------

.. table::
   :widths: auto

   =========  ======================================================================
   Tipo       Valores
   =========  ======================================================================
   ``int``    Enteros con signo de 64 bits, de −2\ :sup:`63` a 2\ :sup:`63` − 1. Al
              desbordar **envuelven** (complemento a dos).
   ``float``  Coma flotante de 64 bits (IEEE-754), incluidos ``inf``, ``-inf``,
              ``nan`` y ``-0.0``.
   ``bool``   ``true`` y ``false``.
   ``char``   Un punto de código Unicode: de 0 a 0x10FFFF, sin los sustitutos
              0xD800–0xDFFF.
   ``str``    Una secuencia de caracteres Unicode. Es **inmutable**.
   ``byte``   Un entero sin signo de 8 bits, de 0 a 255.
   ``void``   Ningún valor. Solo es el retorno de una función que no devuelve nada.
   =========  ======================================================================

Notas sobre algunos de ellos:

- **``str``** se indexa por carácter, no por byte: ``s[1]`` es el segundo
  carácter (un ``char``) y ``len(s)`` cuenta caracteres (``len("ñú")`` es 2).
  Un índice fuera de la cadena es ``EXC002``. Una cadena no se modifica:
  ``s[0] = 'x'`` es ``SEM031``. Para cambiarla se construye otra (con ``+``
  o con las funciones de :doc:`../library/text`).
- **``byte``** se compara y se combina con los operadores de bits (``&``,
  ``|``, ``^``, ``~``). No admite aritmética ni desplazamientos: para
  calcular con él se convierte a ``int`` (``cast<int>(b) + 1``).
  ``cast<byte>(n)`` se queda con los 8 bits bajos.
- **``void``** no puede ser el tipo de una variable, un parámetro ni un
  campo (``SEM025``).

Las reglas de cada operación (división, desbordamiento, comparación) están
en :ref:`ref-expresiones`.

.. _ref-texto-de-un-valor:

El texto de un valor
~~~~~~~~~~~~~~~~~~~~

Cuando un valor se escribe en una f-string (o con ``print``), cada tipo da
este texto:

.. table::
   :widths: auto

   ==============================  =====================  ==========================
   Valor                           ``{x}``                ``{x!r}``
   ==============================  =====================  ==========================
   ``int``                         ``42``                 ``42``
   ``float``                       ``0.1``, ``1e+20``,    igual
                                   ``2.0``, ``nan``
   ``bool``                        ``true``               ``true``
   ``char``                        ``a``                  ``'a'``
   ``str``                         ``hola``               ``"hola"``
   enum sin datos                  ``GREEN``              ``Color.GREEN``
   enum con datos                  ``Circle(2.5)``        ``Shape.Circle(2.5)``
   struct                          ``P{x: 1, y: 2}``      igual
   ``T?`` que vale ``null``        ``null``               ``null``
   función                         ``<fn name>``          igual
   ==============================  =====================  ==========================

Un ``float`` se escribe con la representación más corta que, leída de
vuelta, da el mismo número (la de Python): ``0.1 + 0.2`` es
``0.30000000000000004`` y ``1e20`` es ``1e+20``. Un struct que contiene un
puntero no se puede escribir así, porque su texto podría no terminar.

.. _ref-structs:

Structs
-------

.. code-block:: ebnf

   struct_decl = "struct" "{" { type name ";" } "}" name [ type_params ] ";" ;

Un struct agrupa campos con nombre. El nombre del tipo va **después** de
las llaves, como en el ``typedef`` de C. Se construye con un **literal**
que nombra **todos** los campos (omitir uno es ``SEM028``: no hay valores por
defecto), y sus campos se leen y se escriben con ``.``:

.. code-block:: srcx

   #from io #import stdp

   struct {
       int x;
       int y;
   } Point;

   fn main() -> int {
       var Point a = Point{ x: 1, y: 2 };
       var Point b = a;          // una copia
       b.x = 9;
       stdp.println(f"{a.x} {b.x} {a}");   // -> 1 9 Point{x: 1, y: 2}
       return 0;
   }

Un struct es un **valor**: asignarlo, pasarlo por valor o devolverlo lo
**copia**, campo a campo. Cambiar la copia no cambia el original. Si el
struct guarda un bloque de memoria de ``mem`` en un campo, ese bloque es
suyo y se copia con él (como el buffer de un ``std::vector`` de C++).
Copiar algo que tiene destructor tiene reglas propias, en
:ref:`ref-propiedad`.

Un struct tiene que tener tamaño finito, así que no puede contenerse a sí
mismo por valor, ni directamente ni a través de otro tipo (``SEM026``). Una
estructura recursiva (una lista, un árbol) se enlaza con **punteros**, que
apuntan en vez de contener:

.. code-block:: srcx

   #from io #import stdp

   struct { Node ptr? next; int value; } Node;

   fn main() -> int {
       var Node last = Node{ next: null, value: 2 };
       var Node first = Node{ next: &last, value: 1 };
       match (first.next) {
           case null { stdp.println("fin"); }
           case n    { stdp.println(f"{n.value}"); }   // -> 2
       };
       return 0;
   }

Un puntero no es dueño de lo que apunta, así que los nodos tienen que vivir
en otro sitio: en variables, en un bloque de ``mem`` o en un ``Vector``
cuyos elementos se enlazan por índice. No hay un tipo que **posea** a sus
hijos a través de un puntero (lo que en Rust es ``Box<T>``).

.. _ref-enums:

Enums
-----

.. code-block:: ebnf

   enum_decl = "enum" name [ type_params ] "{" enum_item { "," enum_item } [ "," ] "}" ";" ;
   enum_item = name ( "(" type { "," type } ")" | [ "=" expression ] ) ;

Un enum es un tipo con un número fijo de **variantes**. Hay dos clases.

**Sin datos.** Cada variante es un entero con nombre. Se numeran desde 0, y
un valor explícito reanuda la cuenta desde él:

.. code-block:: srcx

   #from io #import stdp

   enum Color { RED, GREEN = 5, BLUE };

   fn main() -> int {
       var Color c = Color.GREEN;
       var int n = Color.BLUE;            // un enum sin datos se asigna a 'int'
       stdp.println(f"{c} {c!r} {n} {Color.RED < Color.BLUE}");
       // -> GREEN Color.GREEN 6 true
       return 0;
   }

Las variantes se escriben cualificadas (``Color.GREEN``) o, si no hay
ambigüedad, solas (``GREEN``). Un enum sin datos se compara y se ordena por
el valor de su variante. No puede declarar ``__eq__``, ``__cmp__`` ni
``__hash__`` (``SEM006``), porque al ejecutar es un entero y esos hooks
nunca se llamarían.

.. _ref-enum-suma:

**Con datos.** Si al menos una variante lleva valores, el enum es un **tipo
suma**: cada valor es *una* de las variantes, con *sus* datos. Se construye
llamando a la variante y se abre con un ``match`` cuyo patrón tiene la misma
forma:

.. code-block:: srcx

   #from io #import stdp

   enum Shape {
       Circle(int),
       Rect(int, int),
       Empty,
   };

   fn area(Shape s) -> int {
       match (s) {
           case Shape.Circle(r)  { return 3 * r * r; }
           case Shape.Rect(w, h) { return w * h; }
           case Shape.Empty      { return 0; }
       };
       return 0;
   }

   fn main() -> int {
       stdp.println(f"{area(Shape.Rect(2, 3))} {Shape.Circle(1)}");   // -> 6 Circle(1)
       return 0;
   }

Un payload puede ser de cualquier tipo salvo ``void`` (``SEM025``) y salvo
el propio enum por valor (``SEM026``). Puede poseer recursos: se destruye con
el enum. Qué liga un patrón y con qué propiedad se explica en
:ref:`ref-match`.

.. _ref-genericos:

Tipos genéricos
---------------

Un struct, un enum o un tipo opaco pueden tener **parámetros de tipo**,
escritos entre ángulos después del nombre. Cada combinación de argumentos
es un tipo distinto: ``Box<int>`` y ``Box<str>`` no se mezclan, ni con
``Box`` a secas.

.. code-block:: srcx

   #from io #import stdp

   struct { T value; int count; } Box<T>;

   enum Result<T, E> { Ok(T), Err(E) };

   fn main() -> int {
       var Box<str> b = Box<str>{ value: "hola", count: 1 };
       var Result<int, str> r = Result<int, str>.Err("vacío");
       stdp.println(f"{b.value} {r}");   // -> hola Err(vacío)
       return 0;
   }

Los argumentos se escriben **siempre** en el tipo, en el literal y en cada
variante de un enum genérico (``Result<int, str>.Ok(5)``). Escribir un
número de argumentos que no es el suyo, o pasárselos a un tipo que no es
genérico, es ``SEM027``. Un parámetro puede llevar **cotas**, que dicen qué
tiene que cumplir el argumento (ver :ref:`ref-cotas`).

.. note::

   **Estado:** los enums genéricos solo existen en el intérprete. La VM
   rechaza el programa que los declara (``VM002``), aunque no los use.

.. _ref-opcionales:

Opcionales: ``T?``
------------------

``T?`` es "un ``T``, o ``null``". Es el único tipo que admite ``null``:
asignar ``null`` a un ``int`` es ``AST006``. Por eso toda variable se
declara con un valor (``var int x;`` es ``SEM040``). Si "todavía no hay
valor" es un estado legítimo, se dice en el tipo: ``var int? x = null;``.

Un ``T?`` no es un ``T``: no se suma ni se pasa donde se espera un ``T``.
Hay dos formas de llegar al ``T``, y ninguna más:

- un ``match`` con ``case null`` y ``case v``, donde ``v`` es el contenido
  (ver :ref:`ref-match`);
- ``x ?? d``, que vale el contenido de ``x`` o, si es ``null``, ``d`` (ver
  :ref:`ref-coalesce`).

Después de ``if (x != null)``, ``x`` sigue siendo un ``T?``: el compilador
no cambia el tipo de una variable según el camino que tomó el programa.

Los sufijos se leen de izquierda a derecha: ``int ptr?`` es un puntero que
puede ser nulo, e ``int? ptr`` es un puntero a un ``int?``.

.. note::

   **Estado:** solo en el intérprete. La VM rechaza ``case v`` y ``??``
   con ``VM002``, y no representa un escalar opcional.

.. _ref-punteros:

Punteros
--------

``T ptr`` es un **préstamo** de lectura de un ``T``: permite leerlo sin
copiarlo y sin ser su dueño. ``T ptr mutable`` es un préstamo que además
permite escribirlo. Son tipos distintos. Un ``ptr mutable`` se puede usar
donde se espera un ``ptr`` (se suelta la mutabilidad), pero nunca al revés.
Escribir a través de un ``ptr`` es ``SEM015``.

Un préstamo se obtiene con ``&``. Sobre una variable ``var`` da un
``ptr mutable``, y sobre una ``const``, un ``ptr``. ``mem.reserve<T>(n)``
devuelve un ``T ptr mutable`` que es un **bloque** de ``n`` celdas, y
``p[i]`` lee la celda ``i``.

Un puntero se compara con ``==`` por su **dirección**: dos préstamos de la
misma variable son iguales; dos préstamos de variables distintas no lo son,
aunque valgan lo mismo.

Las reglas de los préstamos (cuánto viven, qué invalida uno) están en
:ref:`ref-propiedad`.

.. _ref-tipos-funcion:

Tipos función
-------------

.. code-block:: ebnf

   function_type = "fn" "(" [ type { "," type } ] ")" [ "->" type ] ;

``fn(int, str) -> bool`` es el tipo de una función que recibe un ``int`` y
un ``str`` y devuelve un ``bool``. Sin flecha, el retorno es ``void``. Lo que
sigue a la flecha es un tipo completo: ``fn(int) -> int?`` devuelve un
``int?``, y ``(fn(int) -> int)?`` es una función opcional.

Una función con nombre es un **valor** de ese tipo: se guarda, se pasa y se
llama. Son valores las funciones del programa, las de una librería y los
métodos escritos ``Tipo.metodo``. No lo son los hooks, los prototipos sin
cuerpo, las funciones genéricas ni los métodos de un tipo genérico
(``SEM044``). Una función como valor no lleva nada de donde se nombró, así que
se copia libremente.

Dos funciones se comparan con ``==`` por identidad. No tienen orden ni hash.
Una **lambda** también tiene tipo función, pero con reglas propias: solo
puede ser el argumento de una llamada (ver :ref:`ref-lambdas`).

.. note::

   **Estado:** las funciones como valores y las lambdas solo existen en el
   intérprete. La VM las rechaza con ``VM001`` y ``VM004``.

.. _ref-tipo-error:

El tipo ``error``
-----------------

``error T`` es "un ``T``, o un error". En el camino de éxito se usa como un
``T``, porque el error no viaja en el valor sino por ``throw`` y ``catch``
(ver :ref:`ref-excepciones`). ``error`` a secas es el tipo de lo que liga un
``catch (e)`` sin filtro: un valor cuyo tipo no se conoce al compilar.

Ese ``error`` es **opaco**. Se puede relanzar (``throw e;``) o pasar a algo
de tipo ``error``, y nada más: ligarlo a otro tipo (``var str t = e;``),
pasarlo donde se espera otro tipo, operar con él, compararlo, convertirlo
con ``cast``, escribirlo (``print(e)``, ``f"{e}"``), medirlo, leer un campo
o llamar un método es ``AST006`` al compilar. Para usar el valor, se atrapa
con su tipo: ``catch (str e)``, ``catch (Fallo e)``. Así el tipo de lo que
se usa siempre se conoce al compilar, como en un ``catch`` de Java, y no
como en Python, donde el fallo llega en el primer uso.

.. _ref-tipos-opacos:

Tipos opacos y el metatipo ``type``
-----------------------------------

``const type int8;`` declara un tipo **opaco**: tiene nombre pero no tiene
representación escrita en suriaX. Lo que se puede hacer con él lo deciden
sus hooks: ``__cast__`` para construirlo y convertirlo, ``__sizeof__`` para
su tamaño, ``__min__`` y ``__max__`` para su rango. Así publica una librería
tipos que el lenguaje no trae (ver :doc:`../library/d_types`). Con ``const``
el nombre queda fijo; sin él, se puede volver a declarar.

.. _ref-rango-literal:

**Literales con rango comprobado.** Un tipo opaco que declara ``__min__`` y
``__max__`` admite literales enteros sin ``cast``, si caben en su rango. Es
la única conversión implícita del lenguaje, y existe porque se puede
comprobar al compilar. El compilador no ejecuta esos hooks: lee el literal
de su ``return``, así que su cuerpo tiene que ser exactamente
``{ return <entero>; }``.

.. code-block:: srcx

   #from io #import stdp

   const type int8;
   hook fn __cast__(int n) -> int8;
   hook fn __cast__(int8 n) -> int;
   hook fn __min__(int8 ptr x) -> int { return -128; }
   hook fn __max__(int8 ptr x) -> int { return 127; }

   fn main() -> int {
       const int8 small = 10;               // cabe: se inserta la conversión
       stdp.println(f"{cast<int>(small)}");
       return 0;
   }

``const int8 big = 300;`` sería ``AST006``, con el rango en el mensaje. Un
``cast`` explícito, en cambio, **trunca** y no comprueba. La asimetría es a
propósito: lo implícito tiene que caber; lo explícito es responsabilidad de
quien lo escribe.

.. admonition:: No especificado

   Un ``__min__`` mayor que su ``__max__`` hoy se acepta sin aviso.

``type`` es también un tipo: el de los tipos. Una función puede devolver un
``type`` y una variable puede guardar uno.

.. admonition:: No especificado

   La documentación anterior decía que ``const type X = f(...);`` liga ``X``
   al tipo que calcula ``f``. Hoy no es así: declara un tipo opaco **nuevo**,
   sin relación con el que devuelve ``f``, y un valor de tipo ``type`` solo
   existe al ejecutar. Falta decidir si un tipo se puede calcular al
   compilar.

.. _ref-igualdad:

Igualdad, orden, hash e impresión
---------------------------------

Cuatro operaciones del lenguaje dependen del tipo: ``==``, ``<``, ``hash(x)``
y ``print(x)``. Cada tipo las tiene o no, con estas reglas.

**Igualdad (``==``, ``!=``).** Todo tipo la tiene. Sin un hook, compara
**valores**: los números y los textos por su valor; un struct, campo a campo
(cada campo con su propia igualdad); un enum con datos, por variante y
payload; un puntero, por dirección; una función, por identidad. Un tipo que
declara ``__eq__`` decide él, también cuando es el campo de otro tipo.
``a != b`` es siempre ``not (a == b)``.

**Orden (``<``, ``<=``, ``>``, ``>=``).** Se ordenan solos los números,
``char`` y ``str`` (por puntos de código: ``"Z" < "a"``), ``byte`` y los
enums sin datos. Un tipo propio se ordena declarando **un** hook,
``__cmp__``, que devuelve un entero negativo, cero o positivo. Los cuatro
operadores salen de ese único entero, así que no pueden contradecirse.
Ordenar un ``bool``, un struct sin ``__cmp__`` o una función es ``AST006``.

**Hash (``hash(x)``).** Lo tienen ``int``, ``bool``, ``char``, ``str``,
``byte``, los enums sin datos y los tipos con ``__hash__``. Un ``float`` no
tiene hash, porque ``nan`` no es igual a sí mismo (``AST006``). La regla
de un ``__hash__``: dos valores iguales según ``==`` tienen que dar el mismo
hash.

**Impresión (``print(x)``).** La tienen los primitivos y los tipos con
``__print__``. Un enum sin datos no la tiene: al ejecutar es un entero y su
``__print__`` no se llamaría. (En una f-string, en cambio, todo valor tiene
texto; ver :ref:`ref-texto-de-un-valor`.)

Estas cuatro capacidades son también los **conceptos** que puede pedir un
genérico: ``Eq``, ``Ord``, ``Hash`` y ``Print`` (ver :ref:`ref-cotas`).

.. note::

   **Estado:** la VM todavía compara por identidad cuando no hay ``__eq__``
   y no despacha ``__cmp__``. Está en ``c_errorstfix.md``.

.. _ref-hooks:

Métodos especiales: los hooks
-----------------------------

Un **hook** conecta un tipo con una operación del lenguaje. Se declara como
una función con la palabra ``hook`` delante y un nombre del vocabulario
fijo. El compilador lo llama cuando esa operación se aplica a un valor del
tipo, y nadie lo llama por su nombre. El tipo **dueño** del hook es el del
primer parámetro (salvo en ``__cast__``, ver la tabla).

.. table::
   :widths: auto

   ==================  ==================================================  =================================
   Hook                Firma                                               Lo dispara
   ==================  ==================================================  =================================
   ``__print__``       ``hook fn __print__(T ptr x) -> void``              ``print(x)``
   ``__len__``         ``hook fn __len__(T ptr x) -> int``                 ``len(x)``
   ``__sizeof__``      ``hook fn __sizeof__(T ptr x) -> int``              ``sizeof(T)``
   ``__free__``        ``hook fn __free__(T ptr x) -> void``               el final de la vida del valor
                                                                           (y ``free``)
   ``__cast__``        ``hook fn __cast__(X x) -> T``                      ``cast<T>(x)``; el dueño es el
                                                                           lado nominal (origen o destino)
   ``__index__``       ``hook fn __index__(T ptr x, K i) -> E``            leer ``x[i]``
   ``__index_set__``   ``hook fn __index_set__(T ptr mutable x, K i,       escribir ``x[i] = v``
                       E v) -> void``
   ``__eq__``          ``hook fn __eq__(T ptr a, T ptr b) -> bool``        ``a == b``, ``a != b``
   ``__cmp__``         ``hook fn __cmp__(T ptr a, T ptr b) -> int``        ``<``, ``<=``, ``>``, ``>=``
   ``__hash__``        ``hook fn __hash__(T ptr x) -> int``                ``hash(x)``
   ``__min__``         ``hook fn __min__(T ptr x) -> int``                 un literal donde se espera ``T``
   ``__max__``         ``hook fn __max__(T ptr x) -> int``                 un literal donde se espera ``T``
   ==================  ==================================================  =================================

Un ``hook fn`` con un nombre que no está en la tabla es ``SEM018``, y uno con
otra firma que la de la tabla es ``SEM006``. Un archivo puede declarar el
mismo hook para varios tipos: se distinguen por su dueño. Un ``__free__`` no
puede lanzar una excepción (``SEM034``).

.. code-block:: srcx

   #from io #import stdp

   struct { int key; str name; } Item;

   hook fn __eq__(Item ptr a, Item ptr b) -> bool { return a.key == b.key; }
   hook fn __cmp__(Item ptr a, Item ptr b) -> int { return a.key - b.key; }
   hook fn __print__(Item ptr i) -> void { stdp.print(f"#{i.key} {i.name}"); }

   fn main() -> int {
       var Item a = Item{ key: 1, name: "uno" };
       var Item b = Item{ key: 1, name: "otro" };
       print(a);                              // -> #1 uno
       stdp.println(f" {a == b} {a < b}");    // -> true false
       return 0;
   }

Además de los hooks hay **dunders**: métodos que el programa inventa con
nombre ``__x__`` y la palabra ``dunder`` delante, y que se llaman por su
nombre (``c.__next__()``). Un proyecto también puede ampliar el vocabulario
de hooks con HTIMS (ver :doc:`../repo/htims`). Las dos cosas se describen en
:ref:`ref-declaraciones`.

.. _ref-conversiones:

Conversiones
------------

``cast<T>(x)`` es la única forma de cambiar el tipo de un valor. Entre
primitivos es nativa:

.. table::
   :widths: auto

   =========================  =============================================================
   Conversión                 Qué hace
   =========================  =============================================================
   ``int`` → ``float``        el valor más cercano
   ``float`` → ``int``        trunca hacia cero (``cast<int>(-3.9)`` es ``-3``)
   ``int`` → ``char``         el carácter con ese punto de código; fuera de rango, ``EXC004``
   ``char`` → ``int``         su punto de código
   ``bool`` → ``int``         ``1`` o ``0``
   ``int`` → ``byte``         los 8 bits bajos
   ``byte`` → ``int``         su valor
   primitivo → ``str``        su texto, el mismo de una f-string
   =========================  =============================================================

No hay ``int`` → ``bool`` ni ``str`` → ``int``: la primera se escribe
``n != 0`` y la segunda puede fallar, así que es una función de librería
(``text.parse_int``). Una conversión que no existe es ``SEM016``. Con un tipo
nominal de por medio, la conversión la aporta su hook ``__cast__``.

.. admonition:: No especificado

   ``cast<int>(f)`` de un ``float`` que no cabe en 64 bits (``1e30``,
   ``inf``, ``nan``) no tiene resultado decidido. Hoy el intérprete da un
   entero fuera de rango o un error interno, y la VM satura. Ver
   ``c_errorstfix.md`` (UB-3).

.. admonition:: No especificado

   ``cast<E>(n)`` de un entero que no es ninguna variante de ``E`` se acepta
   sin comprobar, y un ``match`` exhaustivo sobre ese valor no entra en
   ninguna rama (lanza ``EXC006``).
