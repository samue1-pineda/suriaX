.. _ref-propiedad:

Propiedad y memoria
===================

suriaX no tiene recolector de basura ni recuento de referencias. Cada valor
que posee recursos tiene **un dueño**, y se destruye en un punto que se puede
señalar en el código: la llave que cierra el ámbito de su dueño. Este
capítulo da las reglas. Por qué se eligió este modelo y no otro está en
:doc:`../memory_decision`.

Las tres reglas:

**Un dueño.** Todo valor con recursos pertenece a una sola variable (o a un
campo, o a un contenedor) en cada momento.

**Transferencia explícita.** La propiedad no se duplica por accidente. Se
transfiere con ``move``, y el origen deja de poder usarse.

**Destrucción determinista.** Cuando el dueño deja de existir, el valor se
destruye: se llama al destructor de su tipo, su hook ``__free__``.

.. _ref-destructor:

Qué tipos tienen destructor
---------------------------

Un ``int`` se descarta sin más. El compilador decide qué tipos hay que
destruir mirando solo el tipo, con tres reglas:

**Lo declara.** Un tipo que declara ``hook fn __free__`` tiene destructor.
Vale también para un tipo opaco de una librería: su ``__free__`` es todo su
contrato de destrucción.

**Lo contiene.** Un struct que tiene un campo **por valor** con destructor
también lo tiene, aunque no declare nada. Lo mismo un enum con una variante
cuyo payload lo tiene, y un genérico cuyo argumento lo tiene
(``Result<R, int>`` destruye su ``R``; ``Result<int, int>`` no tiene nada que
destruir).

**Un puntero no.** ``T ptr`` es un préstamo: no es dueño de lo que apunta, y
destruirlo destruiría el valor de otro.

``T?`` y ``error T`` tienen destructor si ``T`` lo tiene; cuando valen
``null`` no hay nada que destruir. Una función como valor nunca tiene
destructor.

Si un tipo declara ``__free__``, ese destructor se encarga de todo lo suyo y
el compilador no toca sus campos. Si no lo declara, el compilador destruye
sus campos que tienen destructor, del último al primero.

.. _ref-move:

Mover
-----

Copiar un valor con destructor no copia el recurso: crearía un segundo
dueño, y el destructor correría dos veces. Por eso ligarlo a otro nombre
**sin** ``move`` es ``SEM032``:

.. code-block:: srcx
   :class: fragmento

   var Res b = a;          // SEM032: dos dueños del mismo recurso
   var Res b = move a;     // vale: ahora el dueño es 'b'

Después de ``move a``, usar ``a`` es ``SEM004`` y volver a moverlo es
``SEM005``. Asignarle un valor nuevo lo **revive**: vuelve a tener dueño.

``move`` se escribe solo donde la variable podría seguir usándose. Donde no
puede, el compilador lo pone por su cuenta:

- ``return x;`` con ``x`` un local lo **entrega** al llamador, sin copiarlo;
- ``throw x;`` **cede** ``x`` a quien lo atrape;
- un **temporal** (el resultado de una llamada, un literal) no es de nadie,
  y se puede pasar o ligar sin ``move``.

El compilador muestra lo que inserta: ``--hir-pretty`` escribe
``⟨transfiere⟩`` y ``throw move x``.

.. _ref-pasar-y-devolver:

Pasar y devolver
----------------

Un parámetro **por valor** es el **dueño** de lo que recibe. Si al terminar
la función no lo entregó a otro (``return``, ``move``), lo destruye. Por eso
pasar por nombre algo con destructor exige ``move`` en la llamada
(``SEM032``). Para leer sin quedárselo, el parámetro se declara ``T ptr`` y
se pasa ``&x``. Para modificarlo, ``T ptr mutable``.

.. code-block:: srcx

   #from io #import stdp

   struct { str name; } Res;
   hook fn __free__(Res ptr r) -> void { stdp.println(f"free {r.name}"); }

   fn make(str n) -> Res { return Res{ name: n }; }
   fn consume(Res r) -> void { stdp.println(f"consume {r.name}"); }
   fn peek(Res ptr r) -> str { return r.name; }

   fn main() -> int {
       var Res a = make("a");
       var Res b = make("b");
       stdp.println(peek(&a));    // -> a
       consume(move a);           // -> consume a
                                  // -> free a
       a = make("a2");            // 'a' vuelve a tener dueño
       consume(make("tmp"));      // un temporal no necesita 'move'
                                  // -> consume tmp
                                  // -> free tmp
       make("discard");           // nadie lo recibe: muere al terminar la sentencia
                                  // -> free discard
       stdp.println("end");       // -> end
       return 0;
   }                              // -> free b
                                  // -> free a2

Tres casos no siguen la regla del parámetro dueño, porque ahí nadie puede
escribir ``move``: los **hooks** que llama el compilador (``__cast__``,
``__index_set__``), el **receptor** de un método (``x.metodo()``) y un
parámetro de tipo ``T`` en una función genérica. En los tres, el parámetro
recibe el valor prestado y **no** lo destruye.

**Devolver por valor entrega una copia**, igual que asignar. Devolver un
local no copia nada (el local muere, así que se mueve). Devolver una
**global** sí: la global sigue viva y sigue siendo dueña. Con un tipo con
destructor, ``return g;`` es ``SEM032``. Se escribe ``return move g;`` para
entregarla (y la global ya no se destruye al terminar), o se devuelve un
préstamo (``-> Res ptr`` y ``return &g;``).

.. _ref-destruccion:

Cuándo se destruye un valor
---------------------------

**Al cerrarse el ámbito de su dueño**, en orden **inverso** al de
declaración: lo último que nació muere primero, para que un valor pueda
depender de uno anterior. El ámbito se cierra igual por el final del bloque,
un ``return``, un ``break``, un ``continue`` o una excepción que lo
atraviesa.

**Al terminar la sentencia que lo creó**, si es un temporal que nadie
recibe (``make("discard");``). Un literal dentro de otro literal no es un
temporal: su dueño es el valor que lo contiene.

**Solo si todavía es suyo.** Qué *puede* destruirse lo decide el tipo, al
compilar. *Si* hace falta lo decide el estado del valor, al ejecutar: un
valor que se movió en una rama no se destruye al cerrar el ámbito.

.. code-block:: srcx

   #from io #import stdp

   struct { str name; } Res;
   hook fn __free__(Res ptr r) -> void { stdp.println(f"free {r.name}"); }
   struct { Res inner; int n; } Holder;     // tiene destructor: lo contiene

   fn pick(bool c) -> void {
       var Res r = Res{ name: "r" };
       if (c) {
           var Res s = move r;
           stdp.println("moved");
       }                          // muere 's'
       stdp.println("after if");
   }                              // muere 'r' solo si no se movió

   fn main() -> int {
       var Holder h = Holder{ inner: Res{ name: "inner" }, n: 1 };
       pick(true);    // -> moved
                      // -> free r
                      // -> after if
       pick(false);   // -> after if
                      // -> free r
       return 0;
   }                  // -> free inner

.. _ref-globales-destruccion:

Las globales
~~~~~~~~~~~~

Una variable global es dueña de su valor como un local, y su ámbito se
cierra al **terminar el programa**: cuando ``main`` vuelve (después de sus
locales) o cuando termina un programa sin ``main``. Mueren en orden inverso
al de declaración, y las de las librerías después que las del programa.

Las destruye toda terminación salvo ``sistema.proceso.salir``: la normal, y
la de un error que nadie atrapa, sea una excepción o un error de ejecución
``RT`` (ver :ref:`ref-terminacion`). ``salir`` termina en el acto, sin
destruir nada, como ``os._exit``.

.. code-block:: srcx

   #from io #import stdp

   struct { str name; } Res;
   hook fn __free__(Res ptr r) -> void { stdp.println(f"free {r.name}"); }

   var Res first = Res{ name: "first" };
   var Res second = Res{ name: "second" };

   fn early(int n) -> int {
       var Res x = Res{ name: "x" };
       if (n > 0) { return n; }      // sale antes: 'x' muere igual
       var Res y = Res{ name: "y" };
       return 0;
   }

   fn main() -> int {
       var int k = early(1);         // -> free x
       stdp.println("main end");     // -> main end
       return 0;
   }                                 // -> free second
                                     // -> free first

.. note::

   **Estado:** la VM todavía no destruye las globales. Está en
   ``c_errorstfix.md``.

.. _ref-free:

Liberar antes de tiempo: ``free``
---------------------------------

``free p;`` destruye **ya** el valor al que apunta ``p``, sin esperar al
cierre del ámbito. Después, el valor no se puede usar, igual que tras un
``move``, y no se vuelve a destruir al cerrar el ámbito. ``free`` exige un
puntero (``SEM014``).

.. code-block:: srcx

   #from io #import stdp

   struct { str name; } Res;
   hook fn __free__(Res ptr r) -> void { stdp.println(f"free {r.name}"); }

   fn main() -> int {
       var Res a = Res{ name: "a" };
       var Res ptr p = &a;
       free p;                      // -> free a
       stdp.println("after free");  // -> after free
       return 0;
   }                                // 'a' ya no se destruye otra vez

``move`` y ``free`` terminan una propiedad: el primero la transfiere y el
segundo la destruye. El diagnóstico depende de por qué terminó:

.. table::
   :widths: auto

   ===============  ======================  ======================
   Operación        sobre algo movido       sobre algo liberado
   ===============  ======================  ======================
   leerlo           ``SEM004``              ``SEM023``
   ``move``         ``SEM005``              ``SEM023``
   ``free``         ``SEM004``              ``SEM024``
   ===============  ======================  ======================

Un bloque de memoria cruda de ``mem`` no se libera con ``free`` sino con
``mem.release`` (ver :doc:`../library/mem`).

.. admonition:: No especificado

   Si ``free`` puede aplicarse a un préstamo de **lectura** (``T ptr``)
   recibido como parámetro no está decidido. Hoy compila, y destruye el
   valor del llamador.

.. _ref-prestamos:

Préstamos
---------

``&x`` presta ``x`` sin transferir nada. ``&`` necesita algo con dirección
(un nombre, un campo, un elemento): sobre un temporal es ``SEM013``. Sobre
un ``var`` da un ``T ptr mutable``, y sobre un ``const``, un ``T ptr``.

Un préstamo **no puede usarse cuando lo prestado ya no está**: después de
que el dueño se movió, se liberó o salió de su ámbito, o después de que un
contenedor movió sus elementos (un ``push`` que lo hace crecer, un ``take``,
su destrucción). Tampoco puede escapar de la vida de lo prestado: devolver
``&x`` de un local es ``SEM037``.

.. admonition:: Diseño (todavía no implementado)

   La regla anterior se comprobará **al compilar**, sobre el MIR, junto con
   el análisis de flujo. Hoy solo la hace cumplir el **intérprete**, al
   ejecutar: leer por un préstamo inválido es ``RT003`` (o ``RT001`` si el
   dueño se movió). La VM no la comprueba en todos los casos y puede leer el
   valor viejo. Los casos conocidos están en ``c_errorstfix.md`` (secciones
   4 y 3c).

.. admonition:: No especificado

   No está decidido si dos préstamos ``ptr mutable`` al mismo valor pueden
   existir a la vez (``f(&x, &x)``). Hoy compila. Rust lo prohíbe.

.. _ref-contenedores:

Contenedores y bloques
----------------------

Un contenedor es **dueño de sus elementos**: un ``Vector<Res>`` destruye sus
``Res`` al morir, y un bloque de ``mem`` destruye sus celdas no vacías al
soltarlo con ``mem.release``. ``Vector<int>`` no tiene nada que destruir y
se copia libremente.

Lo que **copiaría** un elemento (``v.get(i)``, ``v[i]``) no se puede con un
elemento que tiene destructor (``SEM038``). Para esos:

- ``v.at(i)`` lo **presta** (un ``T ptr``);
- ``v.at_mut(i)`` lo presta para modificarlo (un ``T ptr mutable``);
- ``v.take(i)`` lo **saca**: pasa a ser de quien lo recibe;
- ``v.set(i, move x)`` lo reemplaza, y el viejo se destruye.

Escribir en una copia no tendría efecto, y por eso es un error:
``v[0].n = 5`` es ``SEM041``. Se escribe ``v.at_mut(0).n = 5``.

.. code-block:: srcx

   #from io #import stdp
   #import array.vector as vec

   struct { str name; } Res;
   hook fn __free__(Res ptr r) -> void { stdp.println(f"free {r.name}"); }

   fn main() -> int {
       var vec.Vector<Res> v = vec.dynamic<Res>(2);
       v.push(Res{ name: "e0" });            // el vector es el dueño
       v.push(Res{ name: "e1" });
       stdp.println(v.at(0).name);           // -> e0
       var Res t = v.take(0);                // ahora 'e0' es de 't'
       stdp.println(f"len {v.len()}");       // -> len 1
       return 0;
   }                                         // -> free e0
                                             // -> free e1

Un préstamo de un elemento deja de valer en cuanto el contenedor mueve sus
elementos. Se pide justo antes de usarlo, no se guarda.

.. _ref-prestamo-patron:

Lo que liga un patrón y lo que da ``??``
----------------------------------------

Un ``match`` no saca nada de su sujeto. Lo que liga un patrón
(``case Shape.Circle(r)``, o ``case v`` sobre un ``T?``) es el contenido
**prestado**: no se reasigna (``SEM003``), solo se modifica si el sujeto se
puede modificar, no se cede (``move v`` o ``return v`` es ``SEM036``) y no se
destruye al cerrar la rama.

``x ?? d``, en cambio, es una lectura: da una **copia** del contenido. Si el
contenido tiene destructor, eso es ``SEM032``. Un opcional con destructor se
abre con ``match``.

.. admonition:: No especificado

   Hoy, si un patrón liga un nombre que coincide con el de un local ya
   movido, el compilador rechaza un programa válido (``SEM004``). Es un
   error conocido (``c_errorstfix.md``, 3c).

.. _ref-capturas:

Lo que lee una lambda
---------------------

Una lambda lee los locales y los parámetros de quien la escribe (sus
**capturas**) en su sitio, sin copiarlos. Una captura es un préstamo de
lectura: no se asigna, no se mueve, no se libera ni se modifica a través de
ella (``SEM003``, ``SEM015``), y no se cede (``SEM036``).

Es seguro sin un análisis de vidas porque una lambda no puede sobrevivir a
lo que lee. Solo existe como argumento de una llamada (``SEM050``), y la
función que la recibe solo puede llamarla o pasarla a otro parámetro de tipo
función (``SEM051``), nunca guardarla. Así que la lambda termina antes de que
termine esa llamada, y lo que captura sigue vivo mientras tanto.

Falta una cosa: mientras la lambda corre, la función que la recibió puede
estar modificando lo mismo que la lambda lee. Si esa misma llamada presta
``x`` como ``mutable`` (``apply(&x, ...)`` hacia un ``ptr mutable``, o
``v.sort_by(...)``, cuyo receptor es ``mutable``) y una lambda de la llamada
lee ``x``, el programa no compila (``SEM052``). La comprobación es local:
mira por la raíz (``&q.a`` y una lambda que lee ``q.b`` también se rechazan)
y no sigue a un ``ptr mutable`` guardado antes en otra variable, que sigue
siendo un error al ejecutar (``RT001``).

.. _ref-arenas:

Arenas
------

.. admonition:: Diseño (todavía no implementado)

   Una **arena** reserva un bloque grande de una vez, reparte memoria dentro
   de él y, al destruirse, lo devuelve entero sin recorrer lo que contiene.
   En suriaX no será una construcción del lenguaje sino un tipo de librería,
   con las reglas de propiedad de cualquier otro valor: tiene un dueño y
   muere cuando muere su dueño. La librería todavía no existe. Mientras
   tanto, un árbol se guarda en un ``Vector`` y sus nodos se enlazan por
   índice.

.. _ref-no-hay:

Lo que no hay
-------------

**Recolector de basura**: nunca. La destrucción está en el código.

**Regiones**: el modelo anterior (hasta la versión 0.1.4), retirado porque no
se podía verificar. Ver :doc:`../memory_decision`.

**Recuento de referencias**: todavía no. Si llega, será un tipo de librería
que reparte la propiedad entre varios dueños, apoyado en este modelo.
