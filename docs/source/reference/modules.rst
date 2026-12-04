.. _ref-modulos:

Módulos y librerías
===================

Casi todo lo que hace un programa de suriaX viene de librerías: imprimir,
partir un texto, guardar en un diccionario. El lenguaje trae muy poco
incorporado a propósito: antes de añadir una palabra reservada se pregunta
si lo mismo se puede hacer con una librería y un hook. Este capítulo dice
cómo se escribe una librería y cómo se importa. Qué trae la librería estándar
está en la referencia de la librería.

.. _ref-modulos-export:

Escribir una librería: ``#export``
----------------------------------

.. code-block:: ebnf

   export_dir = "#export" ( [ "as" ] IDENTIFIER | "package" "as" IDENTIFIER ) [ ";" ] ;

Una librería es un archivo ``.libsrx`` que **termina** con
``#export [as] <alias>``. Sin esa línea no es importable (``SEM010``). El
**alias** es el nombre con el que otros la importan, y no tiene por qué
coincidir con el nombre del archivo. No puede ser una palabra reservada.

.. code-block:: srcx
   :class: fragmento

   // util.libsrx
   public fn twice(int x) -> int { return 2 * x; }

   #export as util

Lo que la librería declara en su nivel superior es lo que publica, según su
visibilidad (ver :ref:`ref-visibilidad`). Una librería puede tener
globales, que se inician antes que el programa.

Un ``.srcx`` también se puede importar si termina en ``#export``. El
compilador lo acepta con una nota (``NOTE001``) que recomienda ``.libsrx``:
la extensión dice para qué es el archivo.

.. _ref-paquetes:

Paquetes
~~~~~~~~

Una **carpeta** puede publicarse entera como **paquete**. Su archivo padre,
``main.libsrx`` (o ``<carpeta>.libsrx``), termina en
``#export package as <alias>``. Cada otro ``.libsrx`` de la carpeta es un
**submódulo**, con su propio ``#export``. El padre no importa a sus
submódulos: la carpeta los descubre sola.

.. code-block:: text

   shapes/
   ├── main.libsrx      // ... #export package as shapes
   └── circle.libsrx    // ... #export as circle

Lo que declara el padre es la raíz del paquete (``shapes.version()``), y cada
submódulo cuelga de él (``shapes.circle.area(2)``). Así una librería grande
no obliga a importar un alias por archivo, y dos paquetes pueden tener un
submódulo con el mismo nombre sin chocar.

.. _ref-importar:

Importar
--------

.. code-block:: ebnf

   import_dir     = "#import" lib_name [ "as" IDENTIFIER ] [ ";" ] ;
   from_dir       = "#from" lib_name "#import" IDENTIFIER [ "as" IDENTIFIER ] [ ";" ] ;
   import_binding = [ qualifier ] IDENTIFIER "=" ( import_dir | from_dir ) ;
   lib_name       = IDENTIFIER { "." IDENTIFIER } ;

Hay cuatro formas, y todas ligan un nombre en el ámbito del archivo:

.. table::
   :widths: auto

   ====================================  ===========================  ==============================
   Forma                                 Liga                         Se usa
   ====================================  ===========================  ==============================
   ``#import util``                      la librería, como ``util``   ``util.twice(1)``
   ``#import util as u``                 la librería, como ``u``      ``u.twice(1)``
   ``#import shapes.circle``             un submódulo, como           ``circle.area(2)``
                                         ``circle``
   ``#from shapes #import circle``       un submódulo, como           ``circle.area(2)``
                                         ``circle``
   ``#from util #import twice``          una sola declaración         ``twice(1)``
   ``const sh = #import shapes;``        la librería, como ``sh``     ``sh.version()``
   ====================================  ===========================  ==============================

El ``;`` al final de una directiva es opcional. Un nombre que la librería no
publica es ``SEM011``, y si existe pero es ``internal``, el mensaje lo dice.

Lo que publica una librería se nombra **cualificado** por su alias, también
sus tipos: ``var geo.Point p = geo.Point{ x: 1, y: 2 };``. Dentro de la
librería se escribe ``Point`` a secas. Los dos nombres se refieren al mismo
tipo (ver :ref:`ref-tipos-reglas`).

.. code-block:: srcx

   #import IO
   #import IO as console
   #from io #import stdp

   fn main() -> int {
       IO.stdp.println("uno");        // -> uno
       console.stdp.println("dos");   // -> dos
       stdp.println("tres");          // -> tres
       return 0;
   }

.. admonition:: No especificado

   Las dos formas de dar un alias, ``#import IO as X`` y
   ``const X = #import IO;``, conviven. Falta decidir cuál es la preferida.

.. _ref-resolucion:

Dónde se busca una librería
---------------------------

Un ``#import nombre`` se busca, en este orden:

1. en la **carpeta del archivo** que importa;
2. en las rutas de ``libraries.libsrx_paths`` de ``.suriaX_config.yaml``
   (por defecto, ``./lib``);
3. en la **librería estándar** (la carpeta ``lib/`` del compilador).

Lo primero que se encuentra gana. Por eso una librería propia en la carpeta
del programa **tapa** a una de la librería estándar con el mismo nombre.

En cada carpeta, un nombre se busca como archivo (``nombre.libsrx``), como
paquete (``nombre/``) y como ``nombre.srcx``. Un import **con puntos**
(``shapes.circle``) solo lo resuelve un paquete. Uno **sin puntos** prefiere
el archivo al paquete si existen los dos (mejor no nombrarlos igual). La
carpeta de un paquete se encuentra aunque las mayúsculas no coincidan
(``#import IO`` encuentra ``stdlib/io/``), pero manda el **alias**: si la
carpeta exporta otro nombre, el error lo dice.

Si no se encuentra, es ``SEM009``, y el mensaje dice **dónde** buscó. Una
cadena de imports que vuelve sobre sí misma (``a`` importa ``b`` y ``b``
importa ``a``) es ``SEM010``.

.. _ref-unidades:

Unidades
--------

Cada archivo, programa o librería, se compila a su **propia unidad**, con su
propio ``.phir``, nombrada por su alias completo (``IO.stdp.phir``). El
programa referencia a sus librerías sin copiarlas dentro, y cada motor las
enlaza al cargarlas. Esto se ve con ``--emit-hir``.
