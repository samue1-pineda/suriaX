# La librería estándar por dentro

La librería estándar (`stdlib/`) está escrita en suriaX. Cómo se usa cada
función está en la referencia de la librería (`docs/source/library/`) y en el
comentario de cada función pública, que el servidor de lenguaje muestra al
pasar el ratón. Este documento cuenta cómo está organizada y por qué cada
pieza está hecha como está.

## Paquetes y alias

`stdlib/` es la ruta de búsqueda por defecto de `#import`
(`libraries.libsrx_paths` en el `.suriaX_config.yaml`). El compilador busca
primero en la carpeta del `.srcx` que importa y luego aquí; quien resuelve
estos archivos es el linker de librerías (`compiler/linker/`).

La regla central: **un módulo se llama como su alias (`#export`), no como su
archivo ni como su carpeta.** La carpeta solo localiza el paquete en disco
(tolerando mayúsculas: `#import IO` encuentra `stdlib/io/`); el alias es el
que manda y tiene que coincidir con el nombre del import.

Cada carpeta es un **paquete**: su `main.libsrx` lo cierra con
`#export package as <alias>` y cada otro `.libsrx` es un submódulo cuyo nombre
público da su propio `#export as <nombre>`.

```
stdlib/
├── io/           IO            IO.stdp (print, println), IO.stdpf (printf)
├── array/        array         array.vector: Vector<T>
├── math/         math          math.basic, math.constants
├── d_types/      d_types       d_types.dt_variables: int8, float16...
├── mem/          mem           reserva y movimiento de memoria
├── excepciones/  excepciones   los tipos de excepción, en la raíz
├── collections/  collections   collections.dictionary, collections.pair
├── func/         func          map, fold
├── result/       result        Result<T, E>
├── text/         text          cadenas
└── sistema/      sistema       archivos, proceso, entrada, comandos, tiempo, rutas
```

Toda librería es un paquete aunque tenga un solo archivo: así crecer es
añadir un submódulo y no mover lo que existe. Un paquete puede declarar cosas
en su raíz (`mem`, `excepciones`): `exc.DivisionPorCero` es un tipo del
`main.libsrx` de `excepciones`, y una familia nueva de excepciones entraría
como `excepciones/<familia>.libsrx` sin cambiar esa ruta (los dos motores
lanzan las del runtime por esa ruta).

**El padre no importa a sus submódulos**: la carpeta los descubre sola.
Escribir `#import stdp` dentro de `io/main.libsrx` crearía una unidad suelta
`stdp` además de la del paquete (`IO.stdp`). Por eso los `main.libsrx` de los
paquetes sin raíz propia tienen solo su `#export package`.

Desde el programa, un paquete, un submódulo o un símbolo:

```srcx
#import IO;                    // IO.stdp.print("hola");
#import IO.stdp;               // stdp.print("hola");
#import IO.stdp as p;          // p.print("hola");
#from IO.stdp #import print;   // print("hola");
```

Los tipos que publica una librería se nombran cualificados por el módulo,
tanto en una anotación como en un literal (`var point.Point b =
point.Point{ x: 3, y: 4 };`).

Cada unidad compila a su propio `.phir`, nombrado por su alias calificado
(`IO.phir`, `IO.stdp.phir`): dos paquetes con un submódulo homónimo no se
pisan. El linker de módulos del intérprete los liga al cargar.

Los nombres del código de las librerías nuevas están en inglés (`put`,
`get`, `keys`) y los comentarios en español; las más antiguas (`sistema`,
partes de `mem`) conservan nombres en español.

## Llamadas al host y hooks sin cuerpo

Lo que un programa le pide a la máquina (escribir, leer un archivo, la hora)
no son palabras del lenguaje ni *syscalls*: son funciones **sin cuerpo**
declaradas en la librería, cuya implementación pone el motor que ejecuta.
Son `internal` (o `private`): el programa usa la función pública que las
envuelve, así que una librería puede cambiar cómo usa al host sin cambiar su
interfaz. La lista completa, con la firma de cada una y qué motor la cumple,
está en `stdlib/LLAMADAS_AL_HOST.md`, que `test/unit/test_llamadas_al_host.py`
compara con la librería y con los motores.

Implementaciones:

- el intérprete: `runtime/interpreter/intrinsics/` (una entrada en `REGISTRY`);
- la VM: `Machine::system_call` en `backend/src/vm/host_system.cpp`, y
  `backend/src/rutas.cpp` para `sistema.rutas`;
- el target web solo tiene `__write__` y rechaza al compilar las librerías
  que usan las demás (no hay archivos, procesos ni reloj en un navegador).

El mismo patrón sirve para los hooks de memoria de `mem` y las conversiones
de `d_types`: un hook nuevo no cuesta una implementación dentro del
compilador. Se declara el prototipo y el host lo cumple, sin tocar la
Semántica.

Un argumento que el host no sabe recibir no se le pasa. Un `Vector` se
entrega como su bloque y su longitud (`__unir__`, `__ejecutar__`); lo que el
host produce de varias partes se pide en dos tiempos: cuántas son, y que las
escriba en un bloque que el `Vector` adopta sin copiarlas (`vec.adopt`,
usado por `text.split`, `text.to_bytes` y `archivos.read_bytes`). Así el host
nunca fabrica un `struct` de la librería.

## `IO`

`IO.stdp` publica `print` y `println` sobre `__write__`. El `struct String`
interno (con sus hooks `__print__` y `__len__`) es el ejemplo mínimo de un
hook sobre una instancia: el primer parámetro es un puntero al tipo dueño.

`IO.stdpf.printf` escribe la cadena tal cual: el lenguaje no tiene varargs,
así que no hay especificadores `%d`/`%s`, y la interpolación la hacen los
f-strings (`printf(f"n={n}\n")`). Si algún día hay varargs, `printf` puede
ganar especificadores sin cambiar de nombre ni romper el uso con f-strings.

## `mem`

`mem` publica las primitivas crudas de memoria (`__reserve__`, `__copy__`,
`__release__`, `__take__`, `__move__`) por el patrón prototipo + intrínseco.
Son genéricas en el elemento: el intrínseco del host reserva *celdas*, no
enteros, así que `mem.reserve<int>` y `mem.reserve<str>` son la misma
llamada y un vector puede guardar cualquier cosa.

Un bloque **posee sus celdas no vacías**: `release` las destruye (el
`__free__` de cada una). `take` saca una celda y `transfer` un tramo sin
destruir nada: las celdas quedan vacías y cada valor sigue con un solo dueño.
`copy` copia, y con un tipo con destructor es `SEM038` (la copia y el
original serían dos dueños).

- `release` es la que permite a un contenedor crecer sin fugar: reservar
  mayor, mover y soltar el viejo. Sin ella la única forma de crecer sería
  abandonar el bloque anterior, una contradicción en un lenguaje cuyo modelo
  es la propiedad. No es `free`: `free` opera sobre una celda con nombre y
  llama al `__free__` de su tipo; `release` suelta un bloque crudo, sin tipo
  propio.
- `take` es el `pop` de un vector de valores con destructor: devolver una
  copia dejaría dos dueños.
- `transfer` se llama así porque `move` es palabra reservada.
- `float_bits` / `float_from_bits` reinterpretan los 64 bits IEEE-754 de un
  `float` (el `f64::to_bits` de Rust). Es como se escribe un `double` en
  binario; el emisor del `.phir` de la V1 guarda así los literales `float`.

## `array.vector`

`Vector<T>` es una librería sobre `mem`, no un tipo mágico del compilador.
Sus operaciones son métodos de nombre llano en bloques `@impl Vector<T>`, con
el receptor explícito.

**Dos constructores, un solo tipo.** `make` da capacidad **fija** y `push`
sobre uno lleno lanza; `dynamic` crece. `make` es el constructor por
convención y por eso es el que fija: a él baja la azúcar de declaración
`int vec.Vector v[8];`, y ahí el número que escribió el usuario es una
reserva que pidió, no una sugerencia. Si creciera en silencio, sería mentira
el diagnóstico que promete avisar cuando se pasa (`SEM033` al compilar,
`throw` al ejecutar). `fixed()` lo publica para que quien recibe un vector
ajeno sepa si un `push` suyo puede lanzar.

**Crecer duplicando** hace que N `push` cuesten O(N) en total y no O(N²):
cada elemento se mueve como mucho una vez por duplicación, y las
duplicaciones son logarítmicas. `grow` mueve (no copia) y suelta el bloque
viejo, ya vacío.

**El rango de los índices es el de los elementos**, no el del bloque:
`get`, `set`, `v[i]` y `v[i] = x` pasan por `check_index`, que lanza
`IndiceFueraDeRango` fuera de `[0, len)`. Comprobar solo la capacidad dejaba
leer celdas vacías (`null`) y escribir elementos que `len`, `pop`, `sort` e
`==` no veían. La posición de la excepción va en 0: la librería no conoce la
de quien llama; el intérprete la rellena con la de la llamada del programa y
la VM todavía la deja en 0 (`c_errorstfix.md`, sección 1).

**Copia o préstamo.** `get` y `v[i]` entregan una copia, como ligar el
elemento a una variable; escribir en ella (`v[i].x = 7`) es `SEM041`. Para
cambiar un elemento en su sitio está `at_mut`, un préstamo que deja de valer
si el vector crece, si el elemento sale o si el vector muere (`RT003`).

**`sort`** vive en su propio `@impl Vector<T: Ord>` porque pide algo de `T`:
con la cota, el `<` se comprueba ahí y un `v.sort()` sobre un tipo que no se
ordena es `SEM039` en la llamada. Es una mezcla de abajo hacia arriba (tramos
de 1, 2, 4...) y no un quicksort: O(n log n) siempre, estable (ante un empate
gana la izquierda, así que se puede ordenar por una clave y luego por otra),
no recursiva (la profundidad de llamadas no crece con el vector) y mueve los
elementos con `mem.take` en vez de copiarlos, así que vale para un `T` con
destructor. Si `__cmp__` lanza a mitad, los elementos ya movidos al bloque
auxiliar no vuelven.

**`sort_by`** repite el algoritmo en vez de compartirlo con `sort`: `sort`
no puede pasarse `<` como función, porque una función genérica no es un
valor (`SEM044`). Las dos cabezas que compara salen a locales: `&origen[j]`
no presta un escalar (`&` sobre un elemento de un bloque solo presta
objetos, `RT011`) y `&` sobre un local vale para todo `T`.

**`filter`, `any`, `all`, `count_if` y `find`** pasan al predicado un
puntero a una **copia** del elemento por la misma razón. Por eso con un `T`
con destructor son `SEM038`; el día que exista el préstamo de un escalar, la
copia sobra y la firma no cambia. `filter` devuelve un vector dinámico aunque
el original sea fijo: su tamaño no lo eligió nadie. No hay `for_each`: la
captura de una lambda es de solo lectura, así que solo serviría para
escribir, y para acumular está `func.fold`. `find` devuelve `int?` y no `-1`:
"no está" es un estado que el tipo dice.

**`==`** tiene su hook `__eq__`: sin él se compararía campo a campo, y el
campo `datos` es un puntero, así que una copia nunca sería igual a su
original. La capacidad no cuenta: es cómo se guarda, no qué se guarda.

## `collections`

`collections.dictionary.Dictionary<K, V>` usa **direccionamiento abierto con
sondeo lineal**: tres bloques de `mem` del mismo tamaño (las claves, los
valores y el estado de cada casilla: libre, ocupada o borrada). La casilla de
una clave es `hash(clave) & (cap - 1)`; la capacidad es siempre una potencia
de 2, así que el `&` hace de módulo sin dividir. Si la casilla está ocupada
por otra clave se prueba la siguiente.

- **Borrar deja una lápida** y no una casilla libre: una búsqueda se detiene
  en la primera libre, y si `remove` la dejara libre, una clave guardada más
  adelante porque esta estaba ocupada ya no se encontraría.
- **Cuando ocupadas + lápidas pasan de 3/4** se duplica la capacidad y se
  reinserta todo (moviendo, no copiando): así una búsqueda casi siempre
  termina en una o dos casillas, y las lápidas desaparecen.
- **El orden de `keys()`** es el de las casillas, que depende del hash: no
  es el de inserción. Es el mismo en el intérprete y en la VM (calculan el
  mismo hash), pero cambia si cambia la capacidad.
- **Qué puede ser clave:** lo que tiene hash e igualdad. Nativos en `int`,
  `bool`, `char`, `str` y los enums sin payload; un struct necesita
  `__hash__` (`RT011` al usarlo sin él), y su igualdad ya es la de valor
  (campo a campo). `__eq__` solo hace falta si "iguales" no es "mismos
  campos" (una clave que ignora mayúsculas), y entonces `__hash__` tiene que
  seguir la misma regla. `float` no: NaN no es igual a sí mismo. Una clave
  con destructor no se admite (buscar copia la clave: `SEM038`).
- **Valores con destructor:** el diccionario es su dueño y los destruye al
  morir, al reemplazarlos y al quitarlos. Lo que copiaría uno (`get`,
  `get_or`, `values`, `items`) es `SEM038`; para leerlo está `at`, para
  quedárselo `take`. `get_or` no puede devolver a veces un préstamo y a
  veces el `default`, que es de quien llama.

`collections.pair.Pair<K, V>` es un struct genérico corriente, sin métodos;
es lo que da `Dictionary.items()`. **Vive en `collections` y no junto a
`result.Result`** porque todo programa que importa el diccionario carga
también el módulo de `Pair`, y `Result` es un enum genérico, que la VM
todavía rechaza en cualquier unidad cargada (`VM002`): juntos, ningún
programa con un diccionario —la V1 incluida— correría en la VM.

## `result`

`Result<T, E>` es un enum genérico con `Ok(T)` y `Err(E)` para el fallo que
es una respuesta normal y que quien llama tiene que mirar: el tipo de retorno
lo dice y el `match` (`SEM030` si falta una variante) obliga a tratar los dos
casos. Las excepciones siguen siendo para lo inesperado.

Tiene **su propio paquete** (y no un `core` compartido) por la misma
restricción de la VM: un `core` acabaría importado por otras librerías y
arrastraría `VM002` a todo programa con un diccionario. Con su paquete, solo
la paga quien escribe `#import result`.

Solo tiene dos ayudas, los usos que se repiten: `is_ok` y `unwrap_or`. No hay
`unwrap` que lance: quien quiera lanzar lo escribe en el `case Err`, con una
excepción que le diga algo a quien la atrape. `unwrap_or` copia el payload,
así que con un `T` con destructor es `SEM038`, como el `??` de un `T?`.

## `func`

`map` y `fold` cambian el tipo del elemento (`Vector<int>` a `Vector<str>`, o
a un acumulador `A`). Nacieron fuera de `Vector` porque un método no podía
tener parámetros de tipo propios; hoy podrían ser métodos (`fn map<U>` en
`@impl Vector<T>`), como `sort_by` y `filter`. Los argumentos de tipo se
deducen (`T` desde `Vector<T> ptr`, `U` desde `fn(T ptr) -> U`, sin
conversiones); o se escriben todos o ninguno.

`f` recibe un puntero a una copia del elemento por la misma razón que
`filter`. El acumulador de `fold` va y vuelve **por valor** (se mueve a `f`
y `f` devuelve el nuevo): así sirve un `A` con destructor, que tiene un solo
dueño en cada momento.

## `text`

Sin esta librería un texto se armaba carácter a carácter y cada `+` creaba
una cadena nueva: sacar un trozo o unir mil partes era cuadrático. `join` es
también la forma de **construir** un texto largo: las partes en un
`Vector<str>` y una sola unión al final (el `StringBuilder` de Java o el
`"".join(...)` de Python).

**Qué es del host y qué está escrito en suriaX.** Dos razones mandan una
operación al host:

1. Necesita las **tablas de Unicode** (qué es una letra en griego, que `ß` en
   mayúsculas es `SS`): mayúsculas y clases de caracteres. Escribirlas en
   suriaX sería copiar la base de datos de Unicode.
2. Escrita en suriaX daría **una vuelta del intérprete por carácter o por
   parte**: `split`, `split_whitespace`, `lines`, `trim*`, `count`, `rfind`.
   Serían lineales, pero cada vuelta cuesta del orden de 0,1 ms en el
   intérprete: partir en líneas un archivo de 10 000 líneas con un bucle de
   `find` y `push` tardaba casi 3 segundos; en el host, milisegundos. Y
   partir un archivo es lo primero que hace una herramienta que analiza
   texto.

Lo que se arma con un número fijo de llamadas (`contains`, `replace` =
`split` + `join`, `repeat`, `pad_*`) está escrito en suriaX: no gana nada en
el host y funciona en cualquier motor que tenga las primitivas que usa.
`repeat` duplica (`s`, `ss`, `ssss`...) y suma el bloque cuando el bit de `n`
está encendido: log2(n) vueltas y una copia total lineal en el resultado,
frente a n vueltas cuadráticas con un `+` por copia.

Las llamadas de Unicode, partición, recorte y búsqueda desde el final solo
las cumple, por ahora, el intérprete: en la VM son `RT008`, que nombra la
que falta. Las primitivas base (`slice`, `find`, `join`, `parse_*`, UTF-8)
están en los dos motores.

Decisiones sobre el contrato:

- **Unicode sin idioma:** las mismas reglas en cualquier máquina, sin
  depender de la configuración regional. Por eso `lower("I")` es `"i"`
  también para quien escribe en turco.
- **Las clases toman un `char`**, no un `str`: un analizador decide carácter
  a carácter, y una versión para cadenas tendría que inventar qué responde
  con `""` (en Python, `"".isdigit()` es falso aunque "todos" sus caracteres
  lo sean).
- **Donde Python responde algo inútil, `ValorInvalido`:** `split` y `replace`
  con un separador vacío (Python mete `new` entre cada dos caracteres, casi
  siempre por un patrón que llegó vacío), `count` con una parte vacía (Python
  da `len(s) + 1`), `repeat` con `n` negativo (Python da `""` y esconde un
  cálculo que salió mal). Y `slice` fuera de rango lanza en vez de recortar
  en silencio.
- **`lines` corta solo en `"\n"` y `"\r\n"`**, los mismos fines que entiende
  `sistema.entrada`: un `"\r"` suelto, U+2028 o `'\f'` no cortan, porque un
  editor no los cuenta como otra línea y el número de línea de un
  diagnóstico tiene que ser el que ve el usuario.
- **`parse_float` redondea correctamente:** da el `double` más cercano al
  decimal escrito, el mismo que Python, no una aproximación dígito a dígito.

## `sistema`

`sistema` es un paquete con un submódulo por área para que crecer (procesos,
entorno, tiempo) sea añadir un archivo. Cada motor cumple sus llamadas con su
plataforma y con el **mismo contrato**:

- texto UTF-8 sin traducir los fines de línea (un `\r\n` llega como `\r\n`);
- todo fallo es `excepciones.ErrorDeArchivo` (`EXC003`), con un mensaje que
  nombra la ruta y es el mismo en todas las máquinas;
- `listar` devuelve los nombres ordenados: el orden del sistema de archivos
  no está definido;
- `salir` termina sin desenrollar: los `__free__` pendientes no corren (como
  `std::exit`).

Por submódulo:

- **`archivos`**: además de leer y escribir enteros, `read_bytes` /
  `write_bytes` sin interpretar los bytes (la memoria la reserva el lenguaje;
  el host solo copia), `renombrar` atómico (quien mire ve el viejo o el
  nuevo, nunca uno a medias: es la forma segura de reescribir un archivo) y
  `modificado` en milisegundos desde 1970, la misma unidad que
  `tiempo.ahora`, que es lo que mira un build para saber qué rehacer.
  `File` (para `with`) se apoya en las mismas llamadas de archivo entero:
  `"r"` lee todo al abrir y `"w"`/`"a"` escriben todo al cerrar, así que no
  sirve para un archivo que no cabe en memoria. Cerrar puede fallar;
  `close()` lanza, pero el cierre automático del `__free__` no puede (un
  destructor nunca lanza, `RT021`), así que ahí el fallo se escribe en la
  salida de errores en vez de perderse.
- **`proceso`**: los argumentos llegan después de `--`
  (`suri prog.srcx -- a b`); el 0 es el archivo que se ejecuta, como en C y
  en Python.
- **`entrada`**: la entrada estándar, para usar un programa en una tubería.
  Bajo el depurador está vacía: allí la entrada estándar es el canal por el
  que habla el editor.
- **`comandos`**: lanza otro programa sin intérprete de órdenes de por medio,
  así que un nombre con espacios o con `;` no se convierte en otra orden;
  para una orden del intérprete hay que pedirlo (`"cmd", "/c", ...` o
  `"sh", "-c", ...`). Un código de salida distinto de 0 no es una excepción:
  decidir qué hacer es de quien llamó. La salida que no es UTF-8 llega como
  U+FFFD.
- **`tiempo`**: dos relojes porque responden a dos preguntas. `ahora()` es
  qué hora es (milisegundos desde 1970, UTC): se guarda o se compara con la
  fecha de un archivo, y salta si alguien cambia la hora del sistema.
  `reloj()` son nanosegundos desde un punto cualquiera que nunca va hacia
  atrás: solo sirve para restar dos lecturas.
- **`rutas`**: calcula rutas **exactamente como `os.path` de Python** en ese
  sistema (`absoluta` es `abspath`, `normaliza` es `normpath`, `une` es
  `join`...). No inventa reglas: existe para que el compilador escrito en
  suriaX ubique las librerías y escriba sus rutas igual que el de Python. En
  la VM es una reimplementación de `ntpath`/`posixpath`
  (`backend/src/rutas.cpp`, con las mismas llamadas de Windows que usa
  Python); la prueba diferencial la compara con el intérprete.

## `excepciones`

Un solo repertorio, como el de Python: quien lee un programa sabe dónde
buscar qué puede fallar, y quien lo escribe no inventa un tipo para cada
error común. Dos grupos:

- **Las que lanza el runtime** (`DivisionPorCero`, `IndiceFueraDeRango`,
  `ErrorDeArchivo`, `ConversionInvalida`, `DesplazamientoInvalido`): una
  operación sin resultado posible no termina el programa de golpe, lanza un
  valor como un `throw` del usuario. Traen el mensaje y la posición; si la
  lanza una función de la librería, la posición es la de la llamada en el
  programa, no una línea de la librería (en el intérprete; la VM todavía da
  la de la librería, o 0). Sin atrapar, el programa termina con su código
  (`EXC001`...).
- **Las de uso general** (`ValorInvalido`, `NoEncontrado`, `NoImplementado`,
  `EstadoInvalido`): solo llevan el mensaje, porque quien las lanza sabe qué
  pasó, no en qué línea está (como `raise ValueError("...")`).

Los errores de la máquina (`RT`: usar algo movido, agotar la pila, un
destructor que lanza) no se atrapan: indican un programa roto, no una
situación de la que recuperarse.

## `d_types`

`d_types.dt_variables` publica con `type` los tipos numéricos de ancho fijo
(`int8`, `int16`, `int32`, `float16`, `float32`, `float64`), que no son
primitivos del lenguaje. Todo lo que los hace útiles son hooks, sin cablear
nada en el compilador:

- **`__sizeof__`**, un cuerpo por tipo (sobrecarga por tipo dueño, como
  `__cast__`): `sizeof(int32)` es 4. El `int` primitivo no puede llevarlo
  (`SEM006` exige un tipo nominal); su disposición es cosa del backend. En el
  intérprete el valor sigue siendo un entero de Python: `__sizeof__` modela
  el tamaño, no trunca el valor (el ancho real de la aritmética lo aplica el
  MIR).
- **`__cast__` hacia cada tipo**, como prototipo: el ancho no se puede
  escribir en suriaX (haría falta aritmética de bits sobre un entero que ya
  es de 64), así que el cuerpo lo pone el host. `cast<int8>(300)` da 44, en
  complemento a dos como C. Los flotantes redondean al formato IEEE-754 del
  ancho destino. La vuelta al primitivo no pierde nada y también va sin
  cuerpo: la resuelve el target.
- **`__min__` / `__max__`** de cada entero: `__sizeof__` dice que `int8`
  mide un byte, pero no si va de -128 a 127 o de 0 a 255. Con el rango, "¿cabe
  el 10 en `const dt.int8 a = 10;`?" tiene respuesta al compilar: el frontend
  lee el literal de estos cuerpos, no los ejecuta. La asimetría es deliberada
  (la de Rust): un literal implícito tiene que caber, y `cast` sigue
  truncando. Los flotantes no publican rango: sus cotas no son enteras y el
  redondeo IEEE no es un recorte de rango.

Más sobre los tipos y tokens del compilador en `docs/source/internals/t_types.md`.
