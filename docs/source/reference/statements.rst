.. _ref-sentencias:

Sentencias
==========

Una sentencia hace algo: declara, asigna, decide, repite, sale. Toda
sentencia simple termina en ``;``. Las compuestas (``if``, ``while``,
``match``, ``try``, ``with``) llevan bloques entre llaves, y el ``;`` después
de la llave que las cierra es opcional.

.. code-block:: ebnf

   block     = "{" { statement } "}" [ ";" ] ;
   statement = var_decl | type_decl | import_binding | with_stmt | if_stmt
             | while_stmt | match_stmt | return_stmt | break_stmt | continue_stmt
             | move_stmt | free_stmt | throw_stmt | try_stmt | expect_stmt
             | expr_stmt ;

Las sentencias pueden aparecer en el cuerpo de una función y también en el
nivel superior del archivo (ver :ref:`ref-orden-ejecucion`).

.. _ref-sentencia-expresion:

Sentencias de expresión
-----------------------

Una expresión seguida de ``;`` se evalúa y su valor se descarta: una
llamada (``f();``), una asignación (``x = 1;``). Una sentencia que no puede
tener ningún efecto es un error, porque casi siempre es una equivocación
(``SEM047``): nombrar una función sin llamarla (``f;``) o comparar y tirar el
resultado (``a == b;``, que suele ser un ``=`` mal escrito).

.. _ref-declaracion-variables:

Declarar variables
------------------

.. code-block:: ebnf

   var_decl  = [ qualifier ] type [ qualified_name ] name [ "[" expression "]" ]
               [ "=" expression ] ";" ;
   qualifier = "const" | "var" ;

``var T x = e;`` declara una variable que se puede reasignar. ``const T x =
e;`` declara una que no (asignarla después es ``SEM003``). Sin ``var`` ni
``const`` la declaración es un ``var``, como en C. El tipo se escribe
siempre, y el valor inicial también: ``var int x;`` es ``SEM040`` (ver
:ref:`ref-opcionales`).

El valor inicial tiene que ser exactamente del tipo declarado, sin
conversiones (``AST006``), salvo un literal numérico con rango comprobado (ver
:ref:`literales con rango comprobado <ref-rango-literal>`). Si tiene destructor y viene de otra variable, hace
falta ``move`` (ver :ref:`ref-move`).

``const`` impide reasignar la **variable**, no modificar lo que tiene: un
``&x`` de una ``const`` da un ``ptr`` de solo lectura, así que tampoco se
modifica a través de un préstamo.

Hay una forma corta para un contenedor con capacidad fija:
``int vec.Vector v[5];`` declara un ``vec.Vector<int>`` vacío con capacidad
para 5 elementos (el tipo del elemento va primero y el del contenedor
después del nombre del tipo).

Dentro de una función también se pueden declarar tipos opacos
(``const type T;``, ver :ref:`ref-tipos-opacos`) y ligar un módulo
(``const io = #import IO;``, ver :ref:`ref-modulos`).

.. _ref-sentencia-asignacion:

Asignar
-------

``x = e;`` guarda ``e`` en ``x``. Se puede asignar a una variable ``var``, a
un campo (``p.x = 1;``), a través de un ``ptr mutable`` y a un elemento
(``v[i] = e;``, que llama a ``__index_set__`` si el tipo lo declara). Si el
destino tenía un valor con destructor, ese valor se **destruye** al
asignar.

Asignar a algo que cuelga de una **copia** temporal no tendría efecto y es
``SEM041``: ``v[0].n = 5`` cambiaría la copia que devuelve ``v[0]``. Se
escribe ``v.at_mut(0).n = 5`` (ver :ref:`ref-contenedores`).

Las asignaciones compuestas ``+=``, ``-=``, ``*=``, ``/=``, ``%=``, ``&=``,
``|=``, ``^=``, ``<<=`` y ``>>=`` aplican el operador y asignan. ``x++;`` y
``x--;`` suman y restan 1, y **solo son sentencias**: ``var int y = x++;``
no es válido.

.. _ref-if:

``if``
------

.. code-block:: ebnf

   if_stmt = "if" "(" expression ")" block [ "else" ( if_stmt | block ) ] ;

La condición va entre paréntesis, es un ``bool`` y nada más, y el cuerpo va
siempre entre llaves (``if (c) f();`` es ``PAR003``). ``else if`` encadena.

.. code-block:: srcx

   #from io #import stdp

   fn sign(int n) -> str {
       if (n > 0) {
           return "positivo";
       } else if (n < 0) {
           return "negativo";
       } else {
           return "cero";
       }
   }

   fn main() -> int {
       stdp.println(f"{sign(5)} {sign(-2)} {sign(0)}");   // -> positivo negativo cero
       return 0;
   }

.. _ref-while:

``while``, ``break`` y ``continue``
-----------------------------------

.. code-block:: ebnf

   while_stmt = "while" "(" expression ")" block ;

``while`` repite su bloque mientras la condición (un ``bool``) sea verdadera,
y la comprueba antes de cada vuelta. ``break`` sale del bucle más interior y
``continue`` salta a la siguiente comprobación. Fuera de un bucle, los dos
son ``PAR013``. No cruzan una lambda: dentro de una lambda no hay un bucle de
afuera.

.. code-block:: srcx

   #from io #import stdp

   fn main() -> int {
       var int i = 0;
       while (true) {
           i++;
           if (i == 2) { continue; }
           if (i > 3) { break; }
           stdp.print(f"{i}");
       }
       stdp.println("");    // -> 13
       return 0;
   }

.. admonition:: Diseño (todavía no implementado)

   No hay bucle ``for``. Llegará junto con un concepto de **recorrido**
   (iterador o rango), que decidirá sobre qué se puede iterar. Hasta
   entonces todo bucle es un ``while``.

.. _ref-match:

``match``
---------

.. code-block:: ebnf

   match_stmt = "match" "(" expression ")" "{" { case_arm } "}" [ ";" ] ;
   case_arm   = "case" expression ( [ ":" ] block | ":" statement ) ;

``match`` compara un valor, el **sujeto**, con una lista de patrones, y
ejecuta la **primera** rama que encaja. No hay paso de una rama a la
siguiente. Si ninguna encaja, no se ejecuta ninguna. Cada rama se escribe
``case P { ... }``, ``case P: { ... }`` o ``case P: sentencia;``.

Un patrón puede ser:

- **Un valor**: un literal (``case 7``, ``case "b"``), una variante sin
  datos (``case Color.RED``) o el nombre de una variable que ya existe, que
  se compara con el sujeto.
- **Una variante con datos** (``case Shape.Rect(w, h)``): encaja si el
  sujeto es esa variante, y **liga** sus datos a los nombres escritos, que
  viven solo en esa rama. Cada nombre liga un **préstamo** del dato (ver
  :ref:`ref-prestamo-patron`).
- ``case null`` y ``case v`` sobre un sujeto ``T?``: el primero encaja con
  ``null``; el segundo, con cualquier otro valor, y liga ``v`` al contenido
  (un ``T``). ``v`` tiene que ser un nombre **nuevo**: si ya existe es
  ``SEM002``, porque sobre otro sujeto ese mismo ``case v`` compararía.

El sujeto puede ser un valor o un puntero a él: un ``match`` sobre un
``Shape ptr`` abre el ``Shape`` al que apunta.

.. code-block:: srcx

   #from io #import stdp

   enum Token { Number(int), Word(str), End };

   fn describe(Token ptr t) -> str {
       match (t) {
           case Token.Number(n) { return f"número {n}"; }
           case Token.Word(w)   { return f"palabra {w}"; }
           case Token.End       { return "fin"; }
       };
       return "?";
   }

   fn label(int? x) -> str {
       match (x) {
           case null { return "nada"; }
           case v    { return f"vale {v}"; }
       };
       return "?";
   }

   fn main() -> int {
       var Token a = Token.Number(3);
       var Token b = Token.Word("hola");
       stdp.println(f"{describe(&a)}, {describe(&b)}");   // -> número 3, palabra hola
       stdp.println(f"{label(null)}, {label(4)}");        // -> nada, vale 4
       return 0;
   }

**Lo que comprueba el compilador.**

- Un ``match`` sobre un enum que no nombra todas sus variantes, o sobre un
  ``T?`` sin ``case null``, es un **aviso** (``SEM030``): el programa
  compila. Si no hay nada que hacer con un caso, se dice con una rama vacía.
- Si al ejecutar ninguna rama de un ``match`` sobre un enum o un ``T?``
  encaja con el valor, se lanza ``excepciones.MatchFailure`` (``EXC006``),
  como el ``Match_failure`` de OCaml: el valor que nadie esperaba no pasa en
  silencio. Son los ``match`` que ``SEM030`` puede avisar.

.. admonition:: Decidido, sin implementar

   Sobre un ``int``, un ``char`` o un ``str``, un ``match`` sin rama que
   encaje todavía no hace nada: no hay rama comodín para "cualquier otro
   valor" (``case v`` solo liga sobre un ``T?``). Cuando un nombre en un
   patrón ligue siempre (F10b), ``case v { }`` será ese comodín y
   ``EXC006`` valdrá para todo ``match`` (``c_errorstfix.md``, DEC-3).
- Una rama que repite otra, o que está detrás de un ``case v`` que ya encaja
  con todo, nunca se ejecuta y es un error (``SEM046``).
- Un patrón que liga el mismo nombre dos veces es un error.

.. note::

   **Estado:** ``case v`` sobre un ``T?``, y las variantes de un enum
   genérico, solo funcionan en el intérprete (la VM: ``VM002``). ``EXC006``
   solo lo lanza el intérprete: la VM y el target web siguen sin hacer nada
   (``c_errorstfix.md``, VM-24 y WEB-14).

.. _ref-return:

``return``
----------

``return e;`` termina la función y devuelve ``e``, que tiene que ser del tipo
de retorno (``AST012``). En una función ``void`` se escribe ``return;``.
Devolver un local lo **entrega** sin copiarlo (ver
:ref:`ref-pasar-y-devolver`). Lo que se escribe después de un ``return`` en
el mismo bloque nunca se ejecuta, y es un **aviso** (``SEM048``).

.. admonition:: Diseño (todavía no implementado)

   Que una función con retorno no ``void`` pueda terminar sin un ``return``
   se detectará al compilar, con el análisis de flujo. Hoy se detecta al
   ejecutar: llegar al final así es ``RT017``.

.. _ref-throw:

``throw``
---------

``throw e;`` lanza ``e`` como excepción (ver :ref:`ref-excepciones`). Cede la
propiedad de ``e`` sin escribir ``move``.

.. _ref-try:

``try``, ``catch`` y ``finally``
--------------------------------

.. code-block:: ebnf

   try_stmt     = "try" block ( catch_clause { catch_clause } [ "finally" block ]
                              | "finally" block ) [ ";" ] ;
   catch_clause = "catch" "(" [ type ] IDENTIFIER ")" block ;

``try`` ejecuta su bloque. Si de él sale una excepción, se prueban las
ramas ``catch`` en orden, y la primera que encaja la atrapa (ver
:ref:`ref-excepciones`). Un ``try`` lleva al menos un ``catch`` o un
``finally``.

``finally`` corre **siempre** que el control sale del ``try`` o de un
``catch``: al terminar normalmente, con un ``return``, un ``break`` o un
``continue`` que lo atraviesa, y con una excepción que nadie atrapó, que
después del ``finally`` sigue su camino. Sus reglas:

- El valor de un ``return`` se calcula **antes** del ``finally``: cambiar la
  variable dentro de él no cambia lo devuelto.
- Lo declarado dentro del ``try`` se destruye antes del ``finally``. Un
  ``finally`` anidado corre antes que el de afuera.
- Del ``finally`` no se sale con ``return``, ni con un ``break`` o
  ``continue`` que salga de él (``PAR027``): reemplazaría la salida que ya
  estaba en curso y, si viajaba una excepción, la haría desaparecer. Un bucle
  **dentro** del ``finally`` sí puede usarlos.
- Si el ``finally`` lanza mientras ya viaja otra excepción, es ``RT022``.

Para liberar un recurso no hace falta ``finally``: su destructor ya corre en
toda salida del ámbito. ``finally`` es para lo que no pertenece a un valor
(un mensaje, restaurar un estado).

.. code-block:: srcx

   #from io #import stdp
   #import excepciones as exc

   fn parse(int n) -> int {
       try {
           if (n < 0) { throw exc.ValorInvalido{ mensaje: "negativo" }; }
           return n * 2;
       } catch (exc.ValorInvalido e) {
           stdp.println(e.mensaje);
           return 0;
       } finally {
           stdp.println("fin");
       };
   }

   fn main() -> int {
       stdp.println(f"{parse(4)}");    // -> fin
                                       // -> 8
       stdp.println(f"{parse(-1)}");   // -> negativo
                                       // -> fin
                                       // -> 0
       return 0;
   }

.. _ref-with:

``with``
--------

.. code-block:: ebnf

   with_stmt = "with" "(" with_item { "," with_item } ")" block
             | "with" qualified_name "(" qualifier type name { "," expression } ")" block ;
   with_item = qualifier type name "=" expression | expression ;

``with`` abre un bloque con uno o varios valores que viven exactamente lo que
dura ese bloque. No hay un protocolo nuevo: al salir, por cualquier camino,
corre el ``__free__`` de cada valor, en orden inverso. Tiene tres usos:

- **Un recurso con nombre**: ``with (var T x = e, var U y = f) { ... }``.
- **La declaración dentro de la llamada**: ``with open(var T x, a, b)``
  es lo mismo que ``with (var T x = open(a, b))``, con cualquier función.
- **Un guardián o un receptor sin nombre**: ``with (e) { ... }``. Si ``e`` es
  un temporal (``with (guard("x"))``), vive hasta el final del bloque. Si es
  un lugar (``with (w)``), es el **receptor** del bloque: no se copia ni se
  destruye, y dentro del bloque ``.campo`` y ``.metodo()`` se refieren a él.

``.campo`` exige un ``with`` de un solo valor alrededor (``PAR028``). El punto
delante evita la ambigüedad del ``with`` de Pascal, donde un campo y una
variable con el mismo nombre se confundían.

.. code-block:: srcx

   #from io #import stdp

   struct { str name; } Res;
   hook fn __free__(Res ptr r) -> void { stdp.println(f"close {r.name}"); }

   struct { int width; int height; } Window;
   @impl Window { fn area(Window ptr self) -> int { return self.width * self.height; } }

   fn open(str name, int n) -> Res { return Res{ name: f"{name}{n}" }; }

   fn main() -> int {
       with (var Res a = open("a", 1), var Res b = open("b", 2)) {
           stdp.println(f"using {a.name} {b.name}");   // -> using a1 b2
       };                                              // -> close b2
                                                       // -> close a1
       with open(var Res c, "c", 3) {
           stdp.println(f"using {c.name}");            // -> using c3
       };                                              // -> close c3
       var Window w = Window{ width: 1, height: 1 };
       with (w) {
           .width = 4;
           .height = 3;
           stdp.println(f"area {.area()}");            // -> area 12
       };
       stdp.println(f"{w.width}");                     // -> 4
       return 0;
   }

.. _ref-sentencias-memoria:

``move`` y ``free``
-------------------

``free p;`` destruye el valor al que apunta ``p`` (ver :ref:`ref-free`).

``move x;`` como sentencia suelta transfiere ``x`` a nadie: ``x`` queda
movida.

.. admonition:: No especificado

   Qué pasa con el valor de un ``move x;`` suelto no está decidido. Hoy su
   destructor **no corre nunca**: ni en ese momento ni al cerrar el ámbito,
   así que el recurso se pierde. Lo esperable sería destruirlo ahí, como un
   temporal que nadie recibe (``c_errorstfix.md``, 3c).

``expect`` es una sentencia de las pruebas y solo vale dentro de un
``test`` (ver :ref:`ref-pruebas`).
