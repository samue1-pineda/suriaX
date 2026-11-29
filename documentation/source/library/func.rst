.. _lib-func:

``func``: herramientas funcionales
==================================

.. code-block:: srcx
   :class: fragmento

   #import func

``fn map<T, U>(vec.Vector<T> ptr v, fn(T ptr) -> U f) -> vec.Vector<U>``
   Un vector nuevo con ``f`` aplicada a cada elemento de ``v``, en el mismo
   orden. ``v`` no cambia.

``fn fold<T, A>(vec.Vector<T> ptr v, A init, fn(A, T ptr) -> A f) -> A``
   Acumula: empieza con ``init`` y, para cada elemento, lo reemplaza por
   ``f(acumulado, elemento)``.

Los argumentos de tipo se deducen (``func.map(&v, f)``), y la forma escrita
(``func.map<int, str>(&v, f)``) también vale. ``f`` puede ser una función con
nombre, un método escrito ``Tipo.metodo`` o una lambda.

Cada elemento llega a ``f`` como **puntero** (``T ptr``): un ``int`` se lee
con ``x[0]`` y un struct por sus campos (``p.name``). Hoy ese puntero es a
una **copia** del elemento, así que con un ``T`` con destructor las dos son
``SEM038``.

.. code-block:: srcx

   #from io #import stdp
   #import array.vector as vec
   #import func

   fn label(int ptr x) -> str { return f"<{x[0]}>"; }

   fn main() -> int {
       var vec.Vector<int> v = vec.dynamic<int>(3);
       v.push(1);
       v.push(2);
       v.push(3);
       var vec.Vector<str> labels = func.map(&v, label);
       var int total = func.fold(&v, 0, lambda (int acc, int ptr x) -> int: acc + x[0]);
       stdp.println(f"{labels.get(2)} {total}");   // -> <3> 6
       return 0;
   }

.. note::

   **Estado:** reciben una función como valor, así que solo se pueden llamar
   en el intérprete (la VM: ``VM001``).

No hay ``for_each``: una lambda no modifica lo que captura, así que no
serviría para acumular. Para eso está ``fold``.
