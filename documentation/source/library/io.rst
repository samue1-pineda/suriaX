.. _lib-io:

``io``: la salida estándar
==========================

.. code-block:: srcx
   :class: fragmento

   #from io #import stdp      // o #import IO, y entonces IO.stdp.println(...)
   #from io #import stdpf

El paquete se exporta como ``IO`` y tiene dos submódulos.

``stdp``
--------

``fn print(str s) -> void``
   Escribe ``s`` tal cual, sin salto de línea.

``fn println(str s) -> void``
   Escribe ``s`` y un salto de línea.

Reciben un ``str``. Para escribir otro valor se usa una f-string
(``stdp.println(f"{n}")``) o la función integrada ``print``.

``stdpf``
---------

``fn printf(str fmt) -> void``
   Escribe ``fmt`` tal cual, sin salto de línea. Pensado para una f-string
   ya armada: ``stdpf.printf(f"{x:.2f}\n")``.

.. code-block:: srcx

   #from io #import stdp
   #from io #import stdpf

   fn main() -> int {
       stdp.print("sin salto; ");
       stdp.println("con salto");          // -> sin salto; con salto
       stdpf.printf(f"{3.14159:.2f}\n");   // -> 3.14
       return 0;
   }

Para escribir en la salida de **errores** está
``sistema.proceso.escribir_error`` (ver :doc:`sistema`).
