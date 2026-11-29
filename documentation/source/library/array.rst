.. _lib-array:

``array``: el vector
====================

.. code-block:: srcx
   :class: fragmento

   #import array.vector as vec

``array.vector`` publica ``Vector<T>``: una secuencia de elementos del mismo
tipo, contigua, que se recorre por índice. Está escrito en suriaX sobre
``mem``. El elemento es un parámetro de tipo, así que ``Vector<str>`` y
``Vector<Point>`` son el mismo código.

.. code-block:: srcx

   #from io #import stdp
   #import array.vector as vec

   fn main() -> int {
       var vec.Vector<int> v = vec.dynamic<int>(2);
       v.push(30);
       v.push(10);
       v.push(20);                       // estaba lleno: crece
       v.sort();
       v[0] = 5;
       stdp.println(f"{v.get(0)} {v[1]} {v.len()} {v.pop()} {v.len()}");   // -> 5 20 3 30 2
       var int? where = v.find(lambda (int ptr x) -> bool: x[0] > 10);
       stdp.println(f"{where ?? -1} {v.count_if(lambda (int ptr x) -> bool: x[0] > 0)}");
       // -> 1 2
       return 0;
   }

Crear
-----

``fn make<T>(int cap) -> Vector<T>``
   Un vector vacío de capacidad **fija**: ``push`` sobre uno lleno lanza
   (ver la nota de abajo). La declaración corta
   ``int vec.Vector v[5];`` es lo mismo que ``vec.make<int>(5)``.

``fn dynamic<T>(int inicial) -> Vector<T>``
   Un vector vacío que **crece**: ``inicial`` es el primer bloque, no un
   límite. Al llenarse duplica su capacidad, así que ``n`` ``push`` cuestan
   O(n) en total.

``fn adopt<T>(T ptr mutable bloque, int len, int cap) -> Vector<T>``
   Un vector que se hace dueño de un bloque de ``mem`` que ya tiene ``len``
   elementos, sin copiarlos. Crece como uno de ``dynamic``.

Leer y escribir
---------------

Los índices van de 0 a ``len() - 1``. Fuera de ahí, ``get``, ``set``,
``v[i]`` y ``v[i] = x`` lanzan ``excepciones.IndiceFueraDeRango``, aunque el
bloque tenga espacio reservado.

``fn len(Vector<T> ptr self) -> int``
   Cuántos elementos tiene.

``fn cap(Vector<T> ptr self) -> int``
   Cuántos espacios tiene reservados ahora.

``fn fixed(Vector<T> ptr self) -> bool``
   Si la capacidad es un límite (``make``) o no (``dynamic``).

``fn get(Vector<T> ptr self, int i) -> T`` y ``v[i]``
   Una **copia** del elemento ``i``. Con un elemento con destructor es
   ``SEM038``.

``fn set(Vector<T> ptr mutable self, int i, T x) -> void`` y ``v[i] = x``
   Reemplaza el elemento ``i``. El que había se destruye.

``fn at(Vector<T> ptr self, int i) -> T ptr``
   **Presta** el elemento ``i``, sin copiarlo.

``fn at_mut(Vector<T> ptr mutable self, int i) -> T ptr mutable``
   Lo presta para **modificarlo** en su sitio: ``v.at_mut(0).x = 7``.

``fn data(Vector<T> ptr self) -> T ptr``
   Presta el bloque entero, para quien lee memoria contigua.

``at`` y ``at_mut`` prestan elementos que son objetos (structs, enums con
datos). Con elementos escalares (``int``, ``str``…) son ``SEM013``: se leen
con ``get`` y se escriben con ``set``. Un préstamo de ``at``, ``at_mut`` o
``data`` deja de valer si el vector **crece**, si el elemento sale o si el
vector muere (ver :ref:`ref-prestamos`).

Agregar y quitar
----------------

``fn push(Vector<T> ptr mutable self, T x) -> void``
   Agrega ``x`` al final. Un ``x`` con destructor se pasa con ``move``.

``fn pop(Vector<T> ptr mutable self) -> T``
   Saca el último elemento y lo devuelve (es de quien lo recibe). Sobre un
   vector vacío, lanza.

``fn take(Vector<T> ptr mutable self, int i) -> T``
   Saca el elemento ``i`` y corre los siguientes una posición.

.. admonition:: No especificado

   ``get``, ``set``, ``v[i]`` y ``v[i] = x`` fuera de rango lanzan
   ``excepciones.IndiceFueraDeRango``. Pero ``push`` sobre un vector fijo
   lleno, ``pop`` sobre uno vacío y ``at``, ``at_mut`` o ``take`` fuera de
   rango lanzan hoy un **texto** (un ``str``), que solo atrapa un
   ``catch (str s)`` o un ``catch (e)``. Lo coherente con el resto de la
   librería sería ``IndiceFueraDeRango`` y ``EstadoInvalido``.

Ordenar, filtrar y preguntar
----------------------------

``fn sort(Vector<T> ptr mutable self) -> void``
   Ordena de menor a mayor con ``<``. Solo existe para un ``T`` que cumple
   ``Ord`` (``SEM039`` si no). Es **estable** (ante un empate queda primero
   el que estaba antes), O(n log n) siempre, y mueve los elementos sin
   copiarlos.

``fn sort_by(Vector<T> ptr mutable self, fn(T ptr, T ptr) -> int cmp) -> void``
   Ordena con ``cmp``: negativo si el primero va antes, 0 si empatan,
   positivo si va después. Para ordenar por una clave, al revés o un ``T``
   sin orden propio. También estable.

``fn filter(Vector<T> ptr self, fn(T ptr) -> bool keep) -> Vector<T>``
   Un vector nuevo con **copias** de los elementos que cumplen ``keep``.

``fn any(...)``, ``fn all(...)``, ``fn count_if(...)``, ``fn find(...) -> int?``
   Con un ``fn(T ptr) -> bool``: si alguno lo cumple, si todos, cuántos, y el
   índice del primero que lo cumple (o ``null``). ``any``, ``all`` y
   ``find`` paran en cuanto saben la respuesta.

Las que reciben una función aceptan una función con nombre o una lambda.
Si la función lanza a mitad de un ``sort`` o un ``sort_by``, el vector queda
en un estado no especificado.

Dos vectores son ``==`` si tienen el mismo largo y los mismos elementos, uno
a uno. La capacidad no cuenta.

.. note::

   **Estado:** ``sort_by``, ``filter``, ``any``, ``all``, ``count_if`` y
   ``find`` reciben una función como valor, así que solo se pueden llamar en
   el intérprete (la VM: ``VM001``). ``sort`` con un tipo que ordena
   ``__cmp__`` también.

Para aplicar una función a cada elemento o acumular, ver :doc:`func`.
