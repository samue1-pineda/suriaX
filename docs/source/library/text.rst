.. _lib-text:

``text``: operaciones sobre cadenas
===================================

.. code-block:: srcx
   :class: fragmento

   #import text

Lo que una herramienta que analiza texto hace todo el tiempo: buscar,
cortar, partir, recortar, convertir. Un ``str`` es inmutable (ver
:ref:`ref-primitivos`), así que todas devuelven un valor nuevo.

Los **índices cuentan caracteres** (puntos de código), igual que ``s[i]`` y
``len(s)``, no bytes. Un índice fuera de la cadena es
``excepciones.IndiceFueraDeRango``, y un argumento sin respuesta posible (un
separador vacío, repetir ``-1`` veces) es ``excepciones.ValorInvalido``.

Para **construir** un texto largo, se guardan las partes en un
``Vector<str>`` y se unen una sola vez con ``join``: cada ``+`` crea una
cadena nueva, y unir mil partes de a una sería cuadrático.

.. code-block:: srcx

   #from io #import stdp
   #import text
   #import array.vector as vec

   fn main() -> int {
       var str line = "  name = suriaX  ";
       var str clean = text.trim(line);
       var int eq = text.find(clean, "=");
       var str key = text.trim(text.slice(clean, 0, eq));
       var str value = text.trim(text.slice(clean, eq + 1, len(clean)));
       stdp.println(f"[{key}] [{value}]");             // -> [name] [suriaX]
       var vec.Vector<str> parts = text.split("a,b,,c", ",");
       stdp.println(f"{parts.len()} {text.join(&parts, "|")}");   // -> 4 a|b||c
       stdp.println(f"{text.upper("straße")} {text.replace("a-b-c", "-", "+")}");
       // -> STRASSE a+b+c
       return 0;
   }

.. note::

   **Estado:** ``lower``, ``upper``, las clases de caracteres (``is_*``),
   ``split``, ``split_whitespace``, ``lines``, ``trim``, ``trim_start``,
   ``trim_end``, ``count``, ``rfind`` y ``replace`` son llamadas al host que
   la VM todavía no tiene (``RT008``). El resto funciona en los dos motores.

Buscar y cortar
---------------

``fn slice(str s, int start, int end) -> str``
   Los caracteres de ``start`` (incluido) a ``end`` (excluido). Es
   estricto: si el tramo no cabe en ``s``, ``IndiceFueraDeRango``.

``fn find(str s, str part) -> int``
   La posición de la primera aparición de ``part``, o ``-1``.

``fn find_from(str s, str part, int start) -> int``
   Como ``find``, buscando desde ``start``.

``fn rfind(str s, str part) -> int``
   La posición de la **última** aparición, o ``-1``.

``fn contains(str s, str part) -> bool``
   Si ``part`` aparece en ``s``.

``fn count(str s, str part) -> int``
   Cuántas veces aparece ``part``, sin solaparse (``count("banana", "an")``
   es 2). ``part`` vacía es ``ValorInvalido``.

``fn starts_with(str s, str prefix) -> bool``, ``fn ends_with(str s, str suffix) -> bool``
   Si ``s`` empieza o termina con el texto dado.

Partir y unir
-------------

``fn split(str s, str sep) -> vec.Vector<str>``
   Las partes entre cada ``sep``, como ``str.split(sep)`` de Python: una
   parte más que separadores, con ``""`` donde hay dos seguidos o en un
   extremo. ``sep`` vacío es ``ValorInvalido``.

``fn split_whitespace(str s) -> vec.Vector<str>``
   Las palabras separadas por espacio (cualquier ``is_space``), sin partes
   vacías.

``fn lines(str s) -> vec.Vector<str>``
   Las líneas, cortando en ``\n`` y en ``\r\n``. Un ``\r`` suelto no corta,
   y el último fin de línea no abre una línea vacía.

``fn join(vec.Vector<str> ptr parts, str separator) -> str``
   Todas las partes, con ``separator`` entre cada dos.

Recortar y armar
----------------

``fn trim(str s) -> str``, ``fn trim_start(str s) -> str``, ``fn trim_end(str s) -> str``
   ``s`` sin los espacios (``is_space``) de los dos lados, del principio o
   del final.

``fn replace(str s, str old, str new) -> str``
   ``s`` con cada aparición de ``old`` cambiada por ``new``. ``old`` vacío es
   ``ValorInvalido``.

``fn repeat(str s, int n) -> str``
   ``s`` repetida ``n`` veces. ``n`` negativo es ``ValorInvalido``.

``fn pad_left(str s, int width, char fill) -> str``, ``fn pad_right(str s, int width, char fill) -> str``
   ``s`` rellenada con ``fill`` por la izquierda o por la derecha hasta
   ``width`` caracteres. Si ya es más larga, queda igual. Cuentan
   caracteres, no columnas de la terminal: un ideograma o un emoji ocupan
   dos columnas y cuentan uno.

Mayúsculas y clases de caracteres
---------------------------------

``fn lower(str s) -> str``, ``fn upper(str s) -> str``
   ``s`` en minúsculas o en mayúsculas, con las reglas de Unicode, sin
   idioma. Pueden cambiar el largo: ``upper("ß")`` es ``"SS"``.

``fn is_digit(char c) -> bool``
   Si ``c`` es un dígito decimal de cualquier escritura (``'7'``, ``'٣'``).
   ``'²'`` no lo es.

``fn is_alpha(char c) -> bool``, ``fn is_alnum(char c) -> bool``
   Si ``c`` es una letra (de cualquier escritura), o una letra o un dígito.

``fn is_space(char c) -> bool``
   Si ``c`` es un espacio: lo que recortan ``trim*`` y lo que separa
   ``split_whitespace``.

``fn is_upper(char c) -> bool``, ``fn is_lower(char c) -> bool``
   Si ``c`` es una mayúscula o una minúscula.

.. admonition:: No especificado

   ``is_digit`` acepta dígitos de cualquier escritura, y ``parse_int`` solo
   los ASCII: un texto que pasa ``is_digit`` carácter a carácter puede no
   convertirse.

Convertir
---------

``fn parse_int(str s) -> int``
   El entero que escribe ``s``, con signo opcional. Es estricto: un espacio,
   una letra o un texto vacío son ``ConversionInvalida``. Para leer un número
   con espacios alrededor, ``parse_int(text.trim(s))``.

``fn parse_float(str s) -> float``
   El ``float`` que escribe ``s`` (``"2.5e-3"`` vale ``0.0025``), con el
   mismo redondeo que Python. Si no es un número, ``ConversionInvalida``.

``fn to_bytes(str s) -> vec.Vector<byte>``
   Los bytes de ``s`` en UTF-8 (``"ñ"`` da dos).

``fn from_bytes(vec.Vector<byte> ptr bytes) -> str``
   La vuelta. Si los bytes no son UTF-8 válido, ``ConversionInvalida``.
