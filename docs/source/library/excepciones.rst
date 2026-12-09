.. _lib-excepciones:

``excepciones``: el repertorio de excepciones
=============================================

.. code-block:: srcx
   :class: fragmento

   #import excepciones as exc

Todas las excepciones de la librería estándar, en un solo lugar, como las de
Python: quien lee un programa sabe dónde buscar qué puede fallar, y quien lo
escribe no inventa un tipo nuevo para cada error común. Son structs: se
lanzan con su literal y se atrapan por su tipo (ver
:ref:`ref-excepciones`). ``catch (e)`` sin tipo atrapa cualquiera, sin
importar este paquete.

Las que lanza el runtime
------------------------

Cuando una operación no tiene resultado, el runtime lanza una de estas, igual
que un ``throw`` del programa. Llevan el mensaje y la posición de la
operación que falló (si la lanza una función de la librería estándar, la de
la llamada en el programa). Si nadie la atrapa, el programa termina con su
código.

.. table::
   :widths: auto

   ============================  ==========  ===========================================================
   Tipo                          Código      Cuándo
   ============================  ==========  ===========================================================
   ``DivisionPorCero``           ``EXC001``  ``a / b`` o ``a % b`` entre enteros, con ``b`` igual a cero
   ``IndiceFueraDeRango``        ``EXC002``  un índice fuera de una cadena, un vector o un bloque
   ``ErrorDeArchivo``            ``EXC003``  una operación de ``sistema`` que no se pudo hacer (no
                                             existe, es una carpeta, no es UTF-8, falta permiso)
   ``ConversionInvalida``        ``EXC004``  un texto que no se convierte (``text.parse_int("12a")``)
   ``DesplazamientoInvalido``    ``EXC005``  ``x << n`` o ``x >> n`` con ``n`` fuera de 0..63
   ``MatchFailure``              ``EXC006``  un ``match`` sobre un enum o un ``T?`` sin rama que encaje
   ============================  ==========  ===========================================================

Las seis tienen los campos ``str mensaje``, ``int linea`` e
``int columna``.

Las de uso general
------------------

Para que el programa las lance. Solo llevan ``str mensaje``: quien las lanza
sabe qué pasó.

``ValorInvalido``
   Un valor del tipo correcto pero inaceptable: una edad negativa, un texto
   vacío donde hace falta uno.

``NoEncontrado``
   Se buscó algo que no está: una clave, un nombre.

``NoImplementado``
   Una operación declarada que todavía no está hecha.

``EstadoInvalido``
   La operación no tiene sentido en el estado actual: sacar de una pila
   vacía, usar algo ya cerrado.

.. code-block:: srcx

   #from io #import stdp
   #import excepciones as exc

   fn ratio(int a, int b) -> int {
       if (a < 0) { throw exc.ValorInvalido{ mensaje: "a negativo" }; }
       return a / b;
   }

   fn main() -> int {
       try {
           var int r = ratio(1, 0);
       } catch (exc.DivisionPorCero e) {
           stdp.println(f"{e.mensaje} en {e.linea}:{e.columna}");   // -> división por cero en 6:12
       };
       try {
           var int r = ratio(-1, 1);
       } catch (exc.ValorInvalido e) {
           stdp.println(e.mensaje);                                // -> a negativo
       };
       return 0;
   }

Los errores ``RT`` (usar algo movido, agotar la pila, un destructor que
lanza) no son excepciones y no están aquí: no se atrapan (ver
:ref:`ref-excepciones`).
