.. _ref-lexico:

Análisis léxico
===============

Un programa de suriaX es un texto. Antes de leer su estructura, el
compilador lo parte en **tokens**: identificadores, palabras reservadas,
literales, operadores y signos de puntuación. Este capítulo dice cómo. Lo
que pasa dentro del lexer (cómo decide, en qué orden, a qué velocidad) está
en :doc:`../lexical_analysis`.

.. _ref-archivo:

El archivo fuente
-----------------

Un archivo fuente es texto **UTF-8**. Se acepta, y se ignora, una marca de
orden de bytes (BOM) al principio. Las líneas pueden terminar en ``\n`` o en
``\r\n``.

Hay dos clases de archivo, y la extensión dice cuál es:

``.srcx``
   Un **programa**: lo que se ejecuta.

``.libsrx``
   Una **librería**: declara lo que otros importan y termina con
   ``#export`` (ver :ref:`ref-modulos-export`).

El final de una línea no significa nada. Lo que termina una sentencia es el
``;``, que es **obligatorio**, y los bloques se delimitan con llaves. La
indentación tampoco cuenta: es para quien lee.

.. code-block:: srcx
   :class: fragmento

   var int x = 5 print(x);    // PAR003: se esperaba ';'

.. _ref-comentarios:

Comentarios
-----------

Hay dos formas:

.. code-block:: ebnf

   line_comment  = "//" { ?cualquier code point salvo el salto de línea? } ;
   block_comment = "/-" { ?cualquier code point? } "-/" ;

Un comentario de bloque **no se anida**: el primer ``-/`` lo cierra, aunque
haya otro ``/-`` dentro. Un ``/-`` que no se cierra antes del final del
archivo es ``LEX004``. Un comentario no produce ningún token; para el
lenguaje es lo mismo que un espacio.

.. code-block:: srcx

   #from io #import stdp

   /- Un comentario de bloque
      puede ocupar varias líneas. -/
   fn main() -> int {
       stdp.println("hola");   // y uno de línea llega hasta el final
       return 0;
   }

.. _ref-espacios:

Espacios
--------

Los caracteres con la propiedad Unicode ``White_Space`` (espacio,
tabulador, saltos de línea y los demás) separan tokens y no producen
ninguno. Solo hacen falta donde dos tokens se leerían como uno:
``var int x`` necesita los espacios; ``x+1`` y ``x + 1`` son lo mismo.

Dentro de un literal de texto el espacio es parte del literal. Un salto de
línea, en cambio, no puede aparecer dentro de un literal (ver
:ref:`ref-cadenas`).

.. _ref-identificadores:

Identificadores
---------------

.. code-block:: ebnf

   IDENTIFIER  = id_start { id_continue } ;
   DUNDER      = "__" id_continue { id_continue } "__" ;
   id_start    = ?letra Unicode? | "_" ;
   id_continue = id_start | digit ;

Un identificador empieza por una letra (de cualquier escritura: ``ñandú``
vale) o por ``_``, y sigue con letras, dígitos y ``_``. No puede empezar por
un dígito. Un carácter que no es letra, dígito ni signo del lenguaje, como un
emoji, es ``LEX001``. Se distinguen mayúsculas de minúsculas: ``total`` y
``Total`` son dos nombres.

Un nombre con la forma ``__x__`` es un **dunder**. El lexer reconoce la
forma sin mirar el nombre. Que sea un *hook* del lenguaje (``__free__``,
``__print__``…) lo decide el análisis semántico (ver
:ref:`ref-hooks`). Fuera de eso, un dunder es un nombre como cualquier otro.

.. _ref-palabras-reservadas:

Palabras reservadas
-------------------

Estas 48 palabras son del lenguaje y no se pueden usar como nombre
(``PAR003`` lo dice y sugiere otro):

.. table::
   :widths: auto

   ========================  ==================================================================
   Categoría                 Palabras
   ========================  ==================================================================
   tipos                     ``int`` ``float`` ``bool`` ``char`` ``str`` ``byte`` ``void``
                             ``type`` ``error``
   literales                 ``true`` ``false`` ``null``
   declaraciones             ``fn`` ``lambda`` ``struct`` ``enum`` ``const`` ``var`` ``test``
   visibilidad               ``public`` ``private`` ``internal``
   especificadores           ``hook`` ``dunder``
   control de flujo          ``if`` ``else`` ``while`` ``match`` ``case`` ``return``
                             ``break`` ``continue``
   excepciones y pruebas     ``try`` ``catch`` ``throw`` ``finally`` ``expect``
                             ``errfinally``
   memoria                   ``move`` ``free`` ``ptr`` ``mutable`` ``with``
   operadores con nombre     ``and`` ``or`` ``not`` ``cast`` ``sizeof``
   ========================  ==================================================================

**Palabras contextuales.** ``as``, ``package``, ``cpp``, ``requires`` y
``self`` solo tienen un significado especial en una posición concreta (un
``#import ... as``, un ``#export package``, un ``#extern cpp``…). En el
resto del programa son identificadores corrientes.

**Nombres predefinidos.** ``print``, ``len`` y ``hash`` no son palabras
reservadas: son funciones integradas (ver :doc:`../library/builtins`), y una
función del programa con el mismo nombre manda sobre ellas. ``Eq``, ``Ord``,
``Hash`` y ``Print`` tampoco lo son: solo existen como cotas de un genérico
(ver :ref:`ref-cotas`).

.. _ref-literales:

Literales
---------

.. _ref-literal-entero:

Enteros
~~~~~~~

.. code-block:: ebnf

   INT_LIT = digits
           | "0x" hex_digit { [ "_" ] hex_digit }
           | "0b" bin_digit { [ "_" ] bin_digit }
           | "0o" oct_digit { [ "_" ] oct_digit } ;
   digits  = digit { [ "_" ] digit } ;

Un entero se escribe en decimal, hexadecimal (``0x``), binario (``0b``) u
octal (``0o``). Las letras hexadecimales valen en mayúscula y en minúscula.
El ``_`` separa grupos de dígitos para leerlos mejor y no cambia el valor.
Tiene que ir **entre dos dígitos**: ``1_000`` vale; ``1__0``, ``1_`` y
``0x_FF`` son ``LEX007``.

Un literal entero es de tipo ``int``, un entero con signo de 64 bits. Hay
dos reglas de rango distintas:

- Un literal **decimal** tiene que caber en ``int``. ``9223372036854775808``
  es ``AST006``. ``-9223372036854775808`` vale, porque el ``-`` se aplica al
  literal y el resultado cabe.
- Un literal con **prefijo de base** es un patrón de 64 bits: puede llegar a
  64 bits y se lee en complemento a dos. ``0xFFFFFFFFFFFFFFFF`` es ``-1``.
  Más de 64 bits es ``LEX007``.

.. _ref-literal-flotante:

Flotantes
~~~~~~~~~

.. code-block:: ebnf

   FLOAT_LIT = digits "." digits [ exponent ]
             | digits exponent ;
   exponent  = ( "e" | "E" ) [ "+" | "-" ] digits ;

Un flotante tiene dígitos **a los dos lados** del punto: ``1.``  y ``.5`` no
son literales (escribe ``1.0`` y ``0.5``). Un literal con exponente es
**siempre** ``float``, aunque no tenga punto: ``1e3`` vale ``1000.0``. Un
literal con prefijo de base no tiene exponente: ``0x1e3`` es el entero 483.

Un literal flotante es de tipo ``float`` (IEEE-754, 64 bits). Si su valor no
se puede representar, es ``LEX006``. Eso pasa tanto si es demasiado grande
(``1e400``) como si no es cero y se queda en cero al representarlo
(``1e-400``).

.. _ref-literal-caracter:

Caracteres
~~~~~~~~~~

.. code-block:: ebnf

   CHAR_LIT  = "'" ( char_item | escape ) "'" ;
   escape    = "\" ( "n" | "t" | "r" | "0" | "\" | '"' | "'" ) ;

Un literal de carácter es **un** punto de código Unicode entre apóstrofes.
``'ñ'`` vale; ``''`` y ``'ab'`` son ``LEX012``. Es de tipo ``char``.

Las secuencias de escape son las siete de la tabla. No hay otras: ``\x41``
o ``A`` son ``LEX005``. Para un carácter que no se puede escribir, usa
``cast<char>(n)`` con su punto de código.

.. table::
   :widths: auto

   ==========  ===========================
   Escape      Significa
   ==========  ===========================
   ``\n``      salto de línea (U+000A)
   ``\t``      tabulador (U+0009)
   ``\r``      retorno de carro (U+000D)
   ``\0``      el carácter nulo (U+0000)
   ``\\``      una barra invertida
   ``\"``      una comilla doble
   ``\'``      un apóstrofe
   ==========  ===========================

.. _ref-cadenas:

Cadenas
~~~~~~~

.. code-block:: ebnf

   STRING_LIT = '"' { char_item | escape } '"' ;

Una cadena va entre comillas dobles y admite los mismos escapes que un
carácter. Es de tipo ``str``. **No** puede contener un salto de línea: un
literal que llega al final de la línea sin cerrarse es ``LEX003``. Un texto
de varias líneas se escribe con ``\n``.

Una cadena normal **nunca interpola**: en ``"x = {x}"`` las llaves son
texto.

.. _ref-fstrings:

Cadenas con formato (f-strings)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. code-block:: ebnf

   FSTRING_LIT = 'f"' { char_item | escape | "{{" | "}}"
                      | "{" expression [ "!r" ] [ ":" format_spec ] "}" } '"' ;
   format_spec = [ "0" ] [ digits ] [ "." digits ] [ "d" | "x" | "X" | "b" | "o" | "f" ] ;

Una cadena precedida de ``f`` es una **f-string**: cada ``{expresión}`` se
evalúa y se sustituye por su texto. ``{{`` y ``}}`` escriben una llave.

Lo que va dentro de las llaves es **código**, como en Python 3.12. Un
literal se escribe tal cual, con sus propias comillas, y lo que hay dentro
de él no cierra la interpolación: ``f"{len("ab")}"`` y ``f"{"}"}"`` valen.
Una ``\`` fuera de un literal, dentro de las llaves, es ``LEX005``. Una
interpolación no puede cruzar un salto de línea.

Tras la expresión pueden ir ``!r`` (la **representación**: una cadena con
sus comillas, un carácter con sus apóstrofes) y ``:`` seguido de un
especificador de formato: un ``0`` para rellenar con ceros, un ancho, una
precisión y un tipo (``d`` decimal, ``x``/``X`` hexadecimal, ``b`` binario,
``o`` octal, ``f`` flotante con precisión). Qué especificador vale para qué
tipo, y qué texto da cada valor, lo dice la sección de f-strings de las
expresiones.

.. code-block:: srcx

   #from io #import stdp

   fn main() -> int {
       var int n = 42;
       var str name = "suriaX";
       stdp.println(f"{n} {n:5d}| {n:05d} {n:x} {n:X} {n:b} {n:o}");
       // -> 42    42| 00042 2a 2A 101010 52
       stdp.println(f"{3.14159:.2f} {name!r} {'c'!r} {name:10}| {len(name)}");
       // -> 3.14 "suriaX" 'c' suriaX    | 6
       stdp.println(f"{{n}} {f"{n}" + "!"} {"}"}");
       // -> {n} 42! }
       return 0;
   }

.. admonition:: No especificado

   El ancho y la precisión de un formato no tienen límite. Hoy un ancho
   enorme (``{x:99999999999d}``) agota la memoria del intérprete y la VM
   escribe sin parar. Está anotado en ``c_errorstfix.md`` (UB-4). Falta
   decidir el tope y si se comprueba al compilar.

.. _ref-literales-palabra:

``true``, ``false`` y ``null``
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

``true`` y ``false`` son los dos valores de ``bool``. ``null`` es el valor
"sin valor" de un tipo opcional ``T?``, y solo de esos (ver
:ref:`ref-opcionales`).

Un ejemplo con todas las formas:

.. code-block:: srcx

   #from io #import stdp

   fn main() -> int {
       var int million = 1_000_000;
       var int mask = 0xFF_FF;
       var int flags = 0b1010_0001;
       var int perms = 0o755;
       var int all_ones = 0xFFFFFFFFFFFFFFFF;    // patrón de 64 bits: vale -1
       var float ratio = 2.5e-3;
       var float thousand = 1e3;                 // con exponente, siempre float
       var char letter = 'ñ';
       var char newline = '\n';
       var str quote = "dijo \"hola\"";
       var str braces = f"{{literal}} {million / 1000}k";
       stdp.println(f"{million} {mask} {flags} {perms} {all_ones}");
       // -> 1000000 65535 161 493 -1
       stdp.println(f"{ratio} {thousand} {letter} {cast<int>(newline)}");
       // -> 0.0025 1000.0 ñ 10
       stdp.println(quote);    // -> dijo "hola"
       stdp.println(braces);   // -> {literal} 1000k
       return 0;
   }

.. _ref-operadores:

Operadores y puntuación
-----------------------

.. table::
   :widths: auto

   ===================  ==============================================================
   Clase                Tokens
   ===================  ==============================================================
   aritméticos          ``+`` ``-`` ``*`` ``/`` ``%``
   de bits              ``&`` ``|`` ``^`` ``~`` ``<<`` ``>>``
   comparación          ``==`` ``!=`` ``<`` ``<=`` ``>`` ``>=``
   asignación           ``=`` ``+=`` ``-=`` ``*=`` ``/=`` ``%=`` ``&=`` ``|=`` ``^=``
                        ``<<=`` ``>>=``
   paso                 ``++`` ``--``
   opcional             ``?`` ``??``
   flecha               ``->``
   puntuación           ``(`` ``)`` ``{`` ``}`` ``[`` ``]`` ``,`` ``;`` ``:`` ``.``
   ===================  ==============================================================

El lexer toma siempre el token **más largo** posible: ``--`` es un token, así
que ``--1`` no es "menos menos uno". Para eso hay que separar: ``- -1``.

Tres operadores no los forma el lexer, sino el parser, con dos tokens
**pegados**: ``>>`` y ``>>=`` (dos ``>``) y ``??`` (dos ``?``). El motivo es
que esas mismas secuencias aparecen en los tipos: ``Vector<Vector<int>>``
cierra dos listas de argumentos, e ``int??`` es un tipo con dos sufijos. El
parser los junta solo donde espera un operador, y solo si no hay nada entre
ellos: ``1 > > 0`` no es un desplazamiento.

``&`` tiene dos papeles: delante de una expresión es la dirección
(``&x``); entre dos, el "y" de bits (``a & b``).

.. _ref-directivas-lexico:

Directivas y decoradores
------------------------

.. code-block:: ebnf

   DIRECTIVE = "#" ( "import" | "export" | "extern" | "test" | "from" ) ;
   DECORATOR = "@" IDENTIFIER ;
   RAW_BLOCK = "{" ?código C++ crudo, con las llaves balanceadas? "}" ;

Una **directiva** es un ``#`` pegado a una de cinco palabras. Cualquier otra
(``#define``) es ``LEX010``. Qué hace cada una está en :ref:`ref-modulos` y
en :ref:`ref-pruebas`. ``#test <fase>`` tiene una regla propia: si aparece,
tiene que ser lo primero del archivo (``PAR020``).

Después de ``#extern cpp``, el bloque entre llaves **no se tokeniza**: es
código C++ que el lexer guarda tal cual, como un único token ``RAW_BLOCK``,
hasta la llave que equilibra la primera.

Un **decorador** es un ``@`` pegado a un nombre: ``@impl``, ``@trait``.
Qué decoradores existen lo dice :ref:`ref-declaraciones`.

.. admonition:: No especificado

   Un decorador desconocido (``@raro fn f() -> void { }``) hoy se acepta
   sin ningún aviso. Falta decidir si es un error.
