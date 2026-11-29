.. _lib-mem:

``mem``: bloques de memoria
===========================

.. code-block:: srcx
   :class: fragmento

   #import mem

``mem`` reserva y suelta **bloques**: tramos de celdas contiguas de un mismo
tipo. Es la base sobre la que están escritos ``Vector`` y ``Dictionary``. Un
programa normal usa esos contenedores, no ``mem`` directamente.

Un bloque es un ``T ptr mutable`` cuyas celdas se leen y se escriben por
índice (``b[i]``). Un índice fuera del bloque es
``excepciones.IndiceFueraDeRango``. Un bloque **posee** sus celdas que no
están vacías: soltarlo destruye lo que tienen.

.. code-block:: srcx

   #from io #import stdp
   #import mem

   fn main() -> int {
       var int ptr mutable b = mem.reserve<int>(3);
       b[0] = 10;
       b[1] = 20;
       b[2] = 30;
       var int ptr mutable c = mem.reserve<int>(3);
       mem.copy<int>(c, b, 3);
       stdp.println(f"{c[0] + c[2]} {mem.float_bits(1.0) == 0x3FF0000000000000}");   // -> 40 true
       mem.release<int>(c);
       mem.release<int>(b);
       return 0;
   }

``fn reserve<T>(int n) -> T ptr mutable``
   Un bloque de ``n`` celdas. ``n`` negativo es ``IndiceFueraDeRango``; si no
   hay memoria, ``RT023``.

``fn release<T>(T ptr mutable bloque) -> void``
   Devuelve el bloque y destruye lo que tienen sus celdas. Después el bloque
   no se puede usar (``RT003``). Un bloque se suelta con ``release``, no con
   ``free``.

``fn copy<T>(T ptr mutable dst, T ptr src, int n) -> void``
   Copia ``n`` celdas de ``src`` a ``dst``. Con un ``T`` con destructor es
   ``SEM038``. Si ``n`` no cabe en alguno de los dos,
   ``IndiceFueraDeRango``.

``fn take<T>(T ptr mutable bloque, int i) -> T``
   **Saca** el valor de la celda ``i``: la celda queda vacía y el valor es de
   quien lo recibe.

``fn transfer<T>(T ptr mutable dst, T ptr mutable src, int n) -> void``
   **Mueve** ``n`` celdas de ``src`` a ``dst``: las de origen quedan vacías.
   Es como crece un contenedor de valores con destructor.

``fn float_bits(float x) -> int``, ``fn float_from_bits(int bits) -> float``
   Reinterpretan los 64 bits IEEE-754 de un ``float`` como un ``int``, y la
   vuelta. No convierten el valor.

.. admonition:: No especificado

   Leer una celda que nunca se escribió no tiene un resultado decidido. Hoy
   el intérprete la trata como ``null`` (y operar con ella es un error
   interno, UB-6) y la VM lee ``0``.
