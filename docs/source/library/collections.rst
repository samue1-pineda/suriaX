.. _lib-collections:

``collections``: diccionario y par
==================================

.. code-block:: srcx
   :class: fragmento

   #import collections.dictionary as dic
   #import collections.pair as pr

``collections.dictionary``
--------------------------

``Dictionary<K, V>`` guarda valores ``V`` bajo claves ``K``. Está escrito en
suriaX sobre ``mem``, con direccionamiento abierto: buscar una clave cuesta
casi siempre una o dos comparaciones.

.. code-block:: srcx

   #from io #import stdp
   #import collections.dictionary as dic
   #import text
   #import array.vector as vec

   fn main() -> int {
       var dic.Dictionary<str, int> counts = dic.make<str, int>(8);
       var vec.Vector<str> words = text.split_whitespace("a b a c a b");
       var int i = 0;
       while (i < words.len()) {
           var str w = words.get(i);
           counts.put(w, counts.get_or(w, 0) + 1);
           i++;
       }
       stdp.println(f"{counts.get("a")} {counts.get_or("z", 0)} {counts.len()}");   // -> 3 0 3
       stdp.println(f"{counts.contains("b")} {counts.remove("b")} {counts.contains("b")}");
       // -> true true false
       return 0;
   }

**Qué puede ser clave.** Lo que tiene hash e igualdad: ``int``, ``bool``,
``char``, ``str``, ``byte``, un enum sin datos y un struct con ``__hash__``
(su igualdad es la de valor, campo a campo, salvo que declare ``__eq__``; dos
claves iguales tienen que dar el mismo hash). Un ``float`` no puede ser clave
(``nan`` no es igual a sí mismo). Una clave con destructor tampoco.

**El orden** de ``keys()``, ``values()`` e ``items()`` es el de las casillas,
que depende del hash: no es el de inserción, y puede cambiar cuando el
diccionario crece.

``fn make<K, V>(int capacity) -> Dictionary<K, V>``
   Un diccionario vacío con lugar para ``capacity`` claves antes de crecer.
   Crece solo.

``fn put(Dictionary<K, V> ptr mutable self, K key, V value) -> void``
   Guarda ``value`` bajo ``key``. Si la clave ya estaba, su valor viejo se
   reemplaza (y se destruye).

``fn get(Dictionary<K, V> ptr self, K key) -> V``
   Una **copia** del valor de ``key``. Si no está, ``excepciones.NoEncontrado``.

``fn get_or(Dictionary<K, V> ptr self, K key, V default) -> V``
   Una copia del valor, o ``default`` si la clave no está. No agrega la
   clave.

``fn at(Dictionary<K, V> ptr self, K key) -> V ptr``, ``fn at_mut(...) -> V ptr mutable``
   Prestan el valor guardado, para leerlo o modificarlo en su sitio
   (``d.at_mut("k").push(1)``). Si la clave no está, ``NoEncontrado``. El
   préstamo deja de valer si el diccionario crece o la clave se quita.

``fn take(Dictionary<K, V> ptr mutable self, K key) -> V``
   Saca el valor (la clave se quita): es de quien lo recibe.

``fn contains(Dictionary<K, V> ptr self, K key) -> bool``
   Si ``key`` está.

``fn remove(Dictionary<K, V> ptr mutable self, K key) -> bool``
   Quita ``key`` y su valor (que se destruye). Devuelve si estaba.

``fn len(Dictionary<K, V> ptr self) -> int``
   Cuántas claves hay.

``fn keys(...) -> vec.Vector<K>``, ``fn values(...) -> vec.Vector<V>``, ``fn items(...) -> vec.Vector<pr.Pair<K, V>>``
   Copias de las claves, de los valores, o de los dos juntos, en el mismo
   orden.

Un diccionario es **dueño** de sus valores: los destruye al morir, al
reemplazarlos y al quitarlos. Con un ``V`` con destructor, lo que copiaría
un valor (``get``, ``get_or``, ``values``, ``items``) es ``SEM038``: se lee
con ``at`` y se saca con ``take``.

``collections.pair``
--------------------

``Pair<K, V>`` es un struct con dos campos, ``key`` y ``value``. Es lo que
devuelve ``items()``, y sirve para cualquier función que tenga que devolver
dos cosas. Se construye con su literal:
``pr.Pair<str, int>{ key: "ana", value: 31 }``.
