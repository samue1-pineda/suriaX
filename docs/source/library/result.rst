.. _lib-result:

``result``: el resultado de algo que puede fallar
=================================================

.. code-block:: srcx
   :class: fragmento

   #import result as res

``Result<T, E>`` es un enum genérico con dos variantes: ``Ok(T)``, el valor
cuando salió bien, y ``Err(E)``, el porqué cuando falló.

.. code-block:: srcx

   #from io #import stdp
   #import result as res

   fn parse_age(int raw) -> res.Result<int, str> {
       if (raw < 0) { return res.Result<int, str>.Err("edad negativa"); }
       return res.Result<int, str>.Ok(raw);
   }

   fn main() -> int {
       match (parse_age(-3)) {
           case res.Result<int, str>.Ok(age)  { stdp.println(f"edad {age}"); }
           case res.Result<int, str>.Err(why) { stdp.println(f"error: {why}"); }
       };                                               // -> error: edad negativa
       var res.Result<int, str> r = parse_age(30);
       stdp.println(f"{r.is_ok()} {r.unwrap_or(0)} {r}");   // -> true 30 Ok(30)
       return 0;
   }

Los argumentos de tipo se escriben siempre, al construir y en cada ``case``
(ver :ref:`ref-genericos`). Se abre con ``match``, y un ``match`` que no
cubre las dos variantes es un aviso (``SEM030``).

``fn is_ok(Result<T, E> ptr self) -> bool``
   Si es un ``Ok``.

``fn unwrap_or(Result<T, E> ptr self, T default) -> T``
   Una copia del valor de un ``Ok``, o ``default`` si es un ``Err``. Con un
   ``T`` con destructor es ``SEM038``: un valor así se abre con ``match``,
   que presta.

No hay un ``unwrap`` que lance: quien quiera lanzar lo escribe en su
``case Err``, con la excepción que le diga algo a quien la atrape.

**¿Resultado o excepción?** Las excepciones son para lo que no se espera (un
índice fuera de rango, un archivo que desaparece). ``Result`` es para el
fallo que es una respuesta normal y que quien llama tiene que mirar: el tipo
de retorno lo dice, y el ``match`` obliga a tratar los dos casos.

.. note::

   **Estado:** los enums genéricos solo existen en el intérprete. La VM
   rechaza todo programa que importe ``result``, aunque no lo use
   (``VM002``). Por eso ``result`` es un paquete propio: solo lo paga quien
   lo importa.
