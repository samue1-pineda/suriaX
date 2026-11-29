.. _lib-d-types:

``d_types``: números de ancho fijo
==================================

.. code-block:: srcx
   :class: fragmento

   #from d_types #import dt_variables as dt

``d_types.dt_variables`` publica tipos numéricos de **ancho fijo** que el
lenguaje no trae: ``int8``, ``int16``, ``int32``, ``float16``, ``float32`` y
``float64``. Son tipos opacos (ver :ref:`ref-tipos-opacos`), y lo que se
puede hacer con ellos lo dicen sus hooks:

- ``__sizeof__``: su tamaño en bytes (``sizeof(dt.int32)`` es 4);
- ``__min__`` y ``__max__``: su rango, así que un literal que cabe se acepta
  sin ``cast`` (``const dt.int8 a = 10;``) y uno que no cabe es ``AST006``;
- ``__cast__`` hacia el tipo, que **trunca** como en C: ``cast<dt.int8>(300)``
  es ``44``. Los flotantes redondean al formato IEEE-754 de ese ancho;
- ``__cast__`` de vuelta al primitivo (``cast<int>(a)``), que hace falta para
  operar con el valor o escribirlo.

.. code-block:: srcx

   #from io #import stdp
   #from d_types #import dt_variables as dt

   fn main() -> int {
       const dt.int8 small = 100;
       var dt.int8 wrapped = cast<dt.int8>(300);
       stdp.println(f"{cast<int>(small)} {cast<int>(wrapped)} {sizeof(dt.int32)}");   // -> 100 44 4
       return 0;
   }

No tienen aritmética propia: se convierte al primitivo, se opera y se vuelve.
