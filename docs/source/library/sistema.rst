.. _lib-sistema:

``sistema``: lo que el programa le pide al sistema
==================================================

.. code-block:: srcx
   :class: fragmento

   #import sistema.archivos as arch
   #import sistema.proceso as proc
   #import sistema.entrada as entrada
   #import sistema.comandos as cmd
   #import sistema.tiempo as tiempo
   #import sistema.rutas as rutas

Un submódulo por área. Debajo de cada función hay una **llamada al host**,
no una *syscall*: cada motor la cumple con su plataforma y con el mismo
contrato.

- Un texto se lee y se escribe en **UTF-8**, sin traducir los fines de
  línea.
- Todo fallo del sistema es ``excepciones.ErrorDeArchivo`` (``EXC003``), con
  un mensaje que nombra lo que falló. Un argumento inválido es
  ``ValorInvalido``.
- Un listado de carpeta sale **ordenado**.

El target web no tiene ninguna de estas llamadas: un programa que importa
``sistema`` no compila para el web.

``sistema.archivos``
--------------------

``fn leer(str ruta) -> str``
   Todo el contenido de un archivo de texto UTF-8.

``fn escribir(str ruta, str texto) -> void``
   Escribe ``texto`` en ``ruta``, reemplazando lo que hubiera.

``fn read_bytes(str path) -> vec.Vector<byte>``, ``fn write_bytes(str path, vec.Vector<byte> ptr data) -> void``
   Lo mismo, con bytes en vez de texto, sin decodificar.

``fn existe(str ruta) -> bool``
   Si existe un archivo o una carpeta con esa ruta.

``fn listar(str carpeta) -> vec.Vector<str>``
   Los nombres de lo que hay en una carpeta, ordenados.

``fn crear_carpeta(str ruta) -> void``
   Crea la carpeta y las que le falten por encima, como ``mkdir -p``. Si ya
   existe, no hace nada.

``fn borrar(str ruta) -> void`` **(solo intérprete)**
   Borra un archivo o una carpeta **vacía**. Vaciar una carpeta es decisión
   del programa.

``fn renombrar(str origen, str destino) -> void`` **(solo intérprete)**
   Mueve ``origen`` a ``destino`` de una vez: quien mire ve el viejo o el
   nuevo, nunca uno a medias. Si ``destino`` existe, se reemplaza. Es la
   forma segura de reescribir un archivo: escribir un temporal y
   renombrarlo.

``fn modificado(str ruta) -> int`` **(solo intérprete)**
   Cuándo cambió por última vez, en milisegundos desde 1970.

``File`` y ``fn open(str path, str mode) -> File``
   Un archivo abierto, para usarlo con ``with``. Los modos son los de
   Python: ``"r"`` (leer), ``"w"`` (escribir desde cero) y ``"a"`` (agregar
   al final). Métodos: ``read()``, ``write(str)`` y ``close()``. Se cierra
   solo al morir. ``"r"`` lee el archivo entero al abrir y ``"w"``/``"a"``
   lo escriben entero al cerrar, así que no sirve para un archivo que no
   cabe en memoria. Cerrar puede fallar: ``close()`` lanza
   ``ErrorDeArchivo``, y el cierre automático, que no puede lanzar (es un
   destructor), escribe el fallo en la salida de errores. Para atraparlo,
   ``f.close()`` dentro del ``with``.

.. code-block:: srcx

   #from io #import stdp
   #import sistema.archivos as arch
   #import excepciones as exc

   fn main() -> int {
       arch.escribir("notes.txt", "uno\ndos\n");
       with arch.open(var arch.File f, "notes.txt", "a") {
           f.write("tres\n");
       };
       stdp.print(arch.leer("notes.txt"));    // -> uno
                                              // -> dos
                                              // -> tres
       try {
           var str s = arch.leer("missing.txt");
       } catch (exc.ErrorDeArchivo e) {
           stdp.println("no existe");          // -> no existe
       };
       return 0;
   }

``sistema.proceso``
-------------------

``fn argumentos() -> int``
   Cuántos argumentos recibió el programa. El 0 es el archivo que se
   ejecuta, como en C y en Python. Los argumentos se pasan después de
   ``--``: ``python compiler/main.py prog.srcx --run -- a b``.

``fn argumento(int i) -> str``
   El argumento ``i``. Si no existe, ``IndiceFueraDeRango``.

``fn escribir_error(str texto) -> void``
   Escribe en la salida de **errores** (``stderr``).

``fn salir(int codigo) -> void``
   Termina el programa **ya**, con ``codigo``, sin desenrollar: no corren
   los ``finally`` ni los destructores, tampoco los de las globales (ver
   :ref:`ref-terminacion`).

``sistema.entrada`` **(solo intérprete)**
-----------------------------------------

La entrada estándar, para usar el programa en una tubería.

``fn linea() -> str``
   La siguiente línea, sin su fin de línea. Pedirla cuando la entrada ya
   terminó es ``ErrorDeArchivo``.

``fn terminada() -> bool``
   Si se acabó la entrada.

``fn todo() -> str``
   Todo lo que queda de la entrada, tal cual.

``sistema.comandos`` **(solo intérprete)**
------------------------------------------

``fn ejecutar(vec.Vector<str> ptr orden) -> Resultado``
   Lanza el programa ``orden[0]`` con los argumentos que siguen, espera a que
   termine y devuelve un ``Resultado`` con ``int codigo``, ``str salida`` y
   ``str errores``. Su entrada estándar está vacía.

``fn ejecutar_con_entrada(vec.Vector<str> ptr orden, str entrada) -> Resultado``
   Igual, pero el programa recibe ``entrada`` por su entrada estándar.

No hay intérprete de órdenes de por medio: los argumentos llegan tal cual,
así que un nombre con espacios o con ``;`` no se convierte en otra orden.
Para una orden del intérprete (una tubería, ``dir``) hay que pedirlo:
``"sh", "-c", ...`` o ``"cmd", "/c", ...``. El programa se busca en el
``PATH``; si no existe, ``ErrorDeArchivo``. Que termine con un código
distinto de 0 **no** es una excepción: está en ``codigo``. Lo que escribe que
no sea UTF-8 llega con el carácter de reemplazo (U+FFFD).

.. admonition:: No especificado

   ``ejecutar`` espera sin límite de tiempo y guarda en memoria todo lo que
   el programa escribe.

``sistema.tiempo`` **(solo intérprete)**
----------------------------------------

``fn ahora() -> int``
   Milisegundos desde el 1 de enero de 1970 (UTC).

``fn reloj() -> int``
   Nanosegundos de un reloj que nunca va hacia atrás. Sirve para **medir**,
   restando dos lecturas; su valor solo no significa nada.

``fn dormir(int ms) -> void``
   Espera ``ms`` milisegundos.

``sistema.rutas``
-----------------

Calcula rutas exactamente como ``os.path`` de Python en el sistema donde
corre. No inventa reglas: existe para que un programa ubique y escriba rutas
igual en cualquier motor. Ninguna de estas toca el disco, salvo
``absoluta``, ``directorio_actual``, ``es_carpeta`` y ``es_archivo``.

.. table::
   :widths: auto

   =========================================  ======================================
   Función                                    Equivale a
   =========================================  ======================================
   ``fn directorio_actual() -> str``          ``os.getcwd()``
   ``fn entorno(str nombre) -> str``          la variable de entorno, o ``""``
   ``fn separador() -> str``                  ``"\"`` en Windows, ``"/"`` en los demás
   ``fn absoluta(str ruta) -> str``           ``os.path.abspath``
   ``fn normaliza(str ruta) -> str``          ``os.path.normpath``
   ``fn une(str a, str b) -> str``            ``os.path.join``
   ``fn carpeta_de(str ruta) -> str``         ``os.path.dirname``
   ``fn nombre_de(str ruta) -> str``          ``os.path.basename``
   ``fn es_carpeta(str ruta) -> bool``        ``os.path.isdir``
   ``fn es_archivo(str ruta) -> bool``        ``os.path.isfile``
   =========================================  ======================================

.. note::

   Los nombres de ``sistema`` y de sus funciones están en español porque son
   anteriores a la regla de nombrar en inglés todo lo nuevo. Se renombrarán
   en un solo lote, antes de que haya usuarios.
