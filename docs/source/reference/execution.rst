.. _ref-ejecucion:

Modelo de ejecución
===================

Este capítulo dice qué pasa cuando un programa corre: en qué orden, qué
nombre se refiere a qué, cómo viaja una excepción y cómo termina.

.. _ref-programa:

Programas y unidades
--------------------

Un **programa** es un archivo ``.srcx`` junto con las librerías que importa,
directa o indirectamente. Cada archivo es una **unidad**: se compila por
separado (cada una a su propio ``.phir``) y las unidades se enlazan al
cargarlas. Cómo se encuentra una librería está en :ref:`ref-modulos`.

Un programa se compila y se ejecuta con
``python compiler/main.py programa.srcx --run``. ``--run interpreter`` fuerza el
intérprete, el motor de referencia (ver :ref:`ref-normativo`).

.. _ref-orden-ejecucion:

El orden de ejecución
---------------------

Un programa corre en este orden:

1. Se inician las **librerías** que usa, antes que el programa, así que un
   global del programa puede depender de uno de una librería.
2. Se ejecuta el **nivel superior** del programa, de arriba abajo: cada
   global recibe su valor inicial y cada sentencia suelta se ejecuta, en el
   orden en que están escritas.
3. Si el programa declara ``main``, se llama a ``main``.
4. Se destruyen las globales (ver :ref:`ref-globales-destruccion`).

``main`` es **opcional**. Sin él, el programa es un *script*: su nivel
superior es todo lo que hace. Con él, el nivel superior corre igual, antes de
``main``.

.. code-block:: srcx

   #from io #import stdp

   var int calls = 0;
   stdp.println("nivel superior");   // -> nivel superior

   fn main() -> int {
       stdp.println("main");         // -> main
       return 0;
   }

``main`` se declara ``fn main() -> int`` o ``fn main() -> void``. Con
``int``, el valor que devuelve es el **código de salida** del proceso. Con
``void``, o sin ``main``, el código es 0. Los argumentos de la línea de
órdenes no llegan como parámetros de ``main``: se leen con
``sistema.proceso`` (ver :doc:`../library/sistema`).

.. admonition:: No especificado

   - Un ``main`` con parámetros hoy compila; el intérprete da ``RT006`` al
     ejecutarlo y la VM lee valores sin iniciar. Falta decidir si es un
     error de compilación.
   - El código de salida que recibe el sistema operativo son los 8 bits
     bajos del valor de ``main`` (``return 300;`` sale con 44), como en
     POSIX. No está decidido si un valor fuera de 0..255 es un error.

.. _ref-nombres:

Nombres y ámbitos
-----------------

Un **ámbito** es la región del programa donde un nombre declarado existe.
Hay tres clases:

**El del archivo.** Funciones, tipos, globales y los alias de los
``#import``. Las funciones y los tipos se pueden usar **antes** de su
declaración: una función puede llamar a otra escrita más abajo. Las globales
no: se inician en orden, y usar en el valor inicial de una global otra que se
declara después es ``SEM045``.

**El de una función.** Sus parámetros y lo que declara su cuerpo.

**El de un bloque.** Cada bloque entre llaves de un ``if``, un ``while``,
una rama de ``match``, un ``try``, un ``catch``, un ``finally``, un ``with``
o una lambda. Lo que se declara dentro vive hasta la llave que lo cierra.

Un nombre se busca del ámbito más interior hacia afuera. Declarar dos veces
el mismo nombre **en el mismo ámbito** es ``SEM002`` (también dos funciones
con el mismo nombre: no hay sobrecarga). En un ámbito interior sí se puede
declarar un nombre que ya existe afuera: lo **tapa** hasta que el bloque
termina. Un nombre que no se encuentra en ningún ámbito es ``SEM001``.

.. code-block:: srcx

   #from io #import stdp

   fn main() -> int {
       var int x = 1;
       if (true) {
           var int x = 2;            // tapa a la 'x' de afuera
           stdp.println(f"{x}");     // -> 2
       }
       stdp.println(f"{x}");         // -> 1
       return 0;
   }

Los **tipos** y los **valores** tienen espacios de nombres separados: un
struct ``Point`` y una variable ``Point`` pueden convivir. Un nombre declarado
con ``type`` y las variantes de un enum viven en los dos.

.. _ref-excepciones:

Excepciones
-----------

Una **excepción** es un valor que se lanza con ``throw`` y viaja hacia
afuera, saliendo de bloques y de funciones, hasta que un ``catch`` lo
atrapa. Se puede lanzar un valor de **cualquier** tipo: un struct, un enum, un
``int``, un ``str``. La sintaxis de ``try`` está en :ref:`ref-try`.

**Qué atrapa un** ``catch``. Las ramas se prueban en orden. Una rama con tipo
(``catch (Oops o)``) atrapa si el tipo **estático** del valor lanzado (el que
el compilador le dio en el ``throw``) es exactamente ese, con su nombre
completo: ``char`` no atrapa un ``str``, y ``catch (b.Error e)`` no atrapa el
``Error`` de otra librería. Una rama sin tipo (``catch (e)``) atrapa
cualquiera. Si ninguna rama encaja, la excepción **sigue** hacia el ``try``
de más afuera.

**Qué pasa mientras viaja.** Al salir de cada bloque y de cada función se
destruyen sus locales, como en cualquier otra salida, y corre el
``finally`` de cada ``try`` que atraviesa. El valor lanzado es de quien lo
atrapa, que lo destruye al cerrar su ``catch``. ``throw x;`` cede ``x``: el
compilador inserta el ``move``.

.. code-block:: srcx

   #from io #import stdp

   struct { int code; } Oops;

   fn main() -> int {
       try {
           throw Oops{ code: 4 };
       } catch (Oops o) {
           stdp.println(f"atrapado {o.code}");   // -> atrapado 4
       } finally {
           stdp.println("finally");              // -> finally
       };
       try {
           throw 42;
       } catch (str s) {
           stdp.println("no es un str");
       } catch (int n) {
           stdp.println(f"int {n}");             // -> int 42
       };
       return 0;
   }

**Las excepciones del runtime.** Una operación que no tiene resultado
(dividir un entero por cero, leer fuera de un índice, abrir un archivo que
no existe, convertir un texto que no es un número) **lanza** una excepción,
igual que un ``throw`` del programa. Sus tipos están en la librería
``excepciones`` (``DivisionPorCero``, ``IndiceFueraDeRango``…, ver
:doc:`../library/excepciones`), y sus códigos son la familia ``EXC``. Se
atrapan como cualquier otra. Traen el mensaje y la posición de la operación
que falló. Si la lanza una función de la librería estándar, la posición es
la de la llamada en el programa.

**Los errores de la máquina no se atrapan.** Un error ``RT`` (usar algo
después de un ``move``, leer por un préstamo inválido, agotar la pila, que un
destructor lance) no es una excepción: indica que el programa está roto, no
una situación de la que recuperarse. Ningún ``catch`` lo ve.

.. _ref-terminacion:

Cómo termina un programa
------------------------

.. table::
   :widths: auto

   ===================================  ============================  =========================
   Forma                                Código de salida              Qué se destruye
   ===================================  ============================  =========================
   ``main`` vuelve (o termina el        el valor de ``main``, o 0     todo: locales y globales
   script)
   una excepción que nadie atrapa       70 (y el mensaje, con su      todo, al desenrollar
                                        código ``EXC`` o ``RT020``)
   un error ``RT``                      70 (y el mensaje)             todo, al desenrollar
   ``sistema.proceso.salir(n)``         ``n``                         nada
   ===================================  ============================  =========================

Una excepción sin atrapar y un error ``RT`` **desenrollan** el programa entero
antes de terminar: corren los ``finally`` y los destructores de cada marco y,
al final, los de las globales. Es la decisión de diseño de suriaX, a
diferencia del ``std::abort`` de C++: el estado sigue vigilado mientras se
desenrolla, así que un destructor que choca con algo roto da su propio error
en vez de comportarse de forma indefinida. Si un destructor falla durante el
desenrollado, se informa y no se vuelve a intentar.

Dos situaciones convierten una excepción en un error ``RT``, porque habría
dos excepciones a la vez: un destructor que lanza (``RT021``) y un
``finally`` que lanza mientras ya viaja otra (``RT022``). A partir de ahí
el programa termina como con cualquier ``RT``, desenrollando lo que queda.

La **pila** tiene un límite de anidamiento de llamadas, que depende del
motor y del tamaño de cada marco. En el intérprete es del orden de mil
llamadas. Pasarlo es ``RT019`` y no se puede atrapar, así que un programa
recursivo no puede recuperarse de una entrada demasiado profunda. Un
recorrido de un árbol muy hondo se escribe con una pila explícita (un
``Vector``) en vez de recursión.

.. admonition:: No especificado

   El límite de la pila no está fijado por el lenguaje: hoy el intérprete
   llega a unas 1250 llamadas y la VM a 4096.

Con ``--test``, el programa no corre su ``main``: corre sus pruebas (ver
:ref:`ref-pruebas`).
