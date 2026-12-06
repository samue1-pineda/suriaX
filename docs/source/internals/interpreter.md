# El intérprete tree-walk (`runtime/`)

El intérprete ejecuta el **HIR** de un programa —la IR serializada en
protobuf que es el contrato del compilador— recorriendo su árbol. Es la ruta
del target `interp`, alternativa a la VM del backend C++, y vive en
`runtime/interpreter/`. Junto a él están el núcleo de memoria en C++
(`runtime/logic_mem/`), el puente que hace ejecutable `#extern cpp`
(`runtime/extern_cpp/`) y el cargador de módulos nativos (`runtime/cxx_api.py`).

Para qué sirve:

- ejecutar un `.srcx` y sus `.libsrx` de punta a punta sin el backend C++;
- **hacer cumplir en ejecución** el modelo de memoria (propiedad,
  use-after-move, use-after-free), que es la visualización educativa que
  busca el lenguaje y el terreno donde el análisis estático no ve todo;
- ser un **oráculo**: el mismo HIR corre aquí y en la VM y la salida se
  compara (*differential testing*);
- servir de base al depurador (`depurador/`, `dap/`).

## Cómo se usa

```bash
python compiler/main.py programa.srcx --run interpreter          # compila y ejecuta aquí
python compiler/main.py programa.srcx --run interpreter --time   # con tiempos por fase

python runtime/interpreter/main.py dumps/programa.srcx.phir                # resumen del .phir
python runtime/interpreter/main.py dumps/programa.srcx.phir --exec         # ejecutarlo
python runtime/interpreter/main.py dumps/x.phir --exec --trace-memory      # con la traza de memoria
python runtime/interpreter/main.py dumps/x.phir --exec -- arg1 arg2        # argumentos del programa
```

`--run` sin valor usa el `target` del `.suriaX_config.yaml` (por defecto
`native`, la VM). Los parámetros del intérprete viven en la sección
`interpreter:` del yaml (`entry`, `trace_memory`, `max_steps`). La CLI
directa (`main.py`) no lee el yaml: arma los mismos parámetros desde sus
banderas, y las banderas de C++ salen del entorno.

`main.py` fija el límite de recursión de Python en 10 000, el mismo que
`compiler/main.py`. El tree-walk gasta varios marcos de Python por cada
llamada de suriaX, y con límites distintos el mismo `.phir` daría o no
`RT019` según la puerta por la que se ejecute.

## Por qué sobre el HIR y no sobre el AST

1. **El HIR es la costura de desacople.** El mismo HIR lo ejecuta este
   intérprete y lo baja el backend nativo (C++ → MIR → VM). Lo que el
   intérprete valida sobre el HIR —modelo de memoria, despacho de hooks,
   propiedad— vale para los dos consumidores; sobre el AST no habría esa
   garantía.
2. **Un solo lugar decide las reglas.** El HIR trae resueltas las decisiones
   de la Semántica: tipos (`Expr.type_id`), a qué hook despacha cada sitio
   (`HookRef`), qué hay que destruir al cerrar un bloque (`Block.drops`), si
   un `return` transfiere (`transfers`), cómo se resolvió cada import. El
   intérprete las **ejecuta**, no las redecide: no hay riesgo de que la
   ruta interpretada y la nativa diverjan en semántica.

La consecuencia práctica: si aquí salta un error que la Semántica debió
atrapar, es una brecha del análisis estático, y encontrarla es para lo que
sirve esto. Un nombre que no está en el environment (`RT006`) es un bug del
frontend, no un error esperable del usuario.

## Mapa del código

| Paquete | Responsabilidad |
|---|---|
| `loader/` | Lee y valida cada `.phir` y los liga en una `Image` |
| `interpreter/` | Orquestador: globales, nivel de módulo, entrada, pruebas, errores sin atrapar |
| `evaluator/` | El tree-walk: un mixin por área del lenguaje |
| `enviroment/` | La cadena de frames `nombre -> Cell` |
| `hook/` | Índices O(1) de hooks, métodos y conversiones |
| `memory/` | Celdas con estado, punteros y bloques; selección del backend nativo |
| `values/` | Representación de los valores que no son primitivos de Python |
| `intrinsics/` | La interfaz del host: la implementación de cada prototipo sin cuerpo |
| `errors/` | Errores de ejecución con código estable |
| `depurador/` | Núcleo del depurador: cuándo parar y qué hay a la vista |
| `dap/` | El depurador hablado en DAP, para un editor |

El flujo es unidireccional: `loader` → `interpreter` → `evaluator` →
(`enviroment`, `hook`, `memory`, `intrinsics`); `values` y `errors` son hojas
que todos usan. Ningún módulo importa la configuración: quien llama pasa un
diccionario ya cargado. Cada paquete reexporta su API desde su `__init__.py`.

Cuando dos archivos de un paquete se necesitan mutuamente al ejecutar, el
segundo le inyecta el nombre al primero al final del módulo
(`_structs_module.EnumValue = EnumValue`) en vez de importarlo, para no
formar un ciclo de imports.

## Carga: el loader y la imagen

`loader.load_module` es el punto por el que el HIR entra al intérprete:

- **Fallo rápido de esquema.** Una `schema_version` fuera de
  `SUPPORTED_SCHEMA_VERSIONS` se rechaza antes de tocar el contenido: nunca
  se interpretan bytes con un layout desconocido.
- **Un solo camino.** El esquema 1 (tipos en línea, sin pool) se normaliza
  al 2 al cargar (`compiler/hir/schema_v1`), y el resto del intérprete no
  sabe que existió.
- Los stubs de protobuf salen de `compiler/hir/stubs.py`: un solo lugar del
  proyecto sabe generar y cargar `hir_pb2`.

`load_image` carga el `.phir` principal y todas sus unidades, transitivamente
y una sola vez por alias; cada `LibraryRef.phir` se resuelve relativo al
archivo que lo referencia.

**La identidad de una unidad es su nombre calificado** (`IO.stdp`), no el
alias suelto del `#export`: es la clave de `Image.units`, el nombre de su
`.phir` y el `LibraryRef.alias`. Sin calificar, dos paquetes con un
submódulo homónimo (`alpha.util` y `beta.util`) compartirían entrada y el
segundo ganaría en silencio. Un paquete son varias unidades hermanas —el
padre (`IO`) y una por submódulo (`IO.stdp`)—; el padre no importa a sus
hijos, así que `_namespace_member` resuelve el miembro `stdp` de `IO`
buscando la unidad hermana `IO.stdp` (una consulta en un diccionario).

**El intérprete no re-resuelve imports.** `ImportDirective` trae los nombres
que la Semántica ya decidió: `binding` (el nombre local) y `unit` (la unidad
a ligar). Un `#from cosa #import Plano` de un struct no liga nada: sus usos
ya viajan con el nombre canónico (`cosa.Plano`); el de un enum sí (sus
variantes).

`Unit` indexa una unidad:

- funciones por nombre, incluidos los dunder que no son hook (`__write__`);
- los overloads de `__cast__` comparten nombre y chocan en ese índice, pero
  nunca se llaman por nombre: van por la tabla de conversiones;
- un método de `@impl` (cuyo `dunder` es su propio nombre) **no** se indexa
  por nombre: se despacha por `(tipo, nombre)`, y por nombre pisaría a una
  `fn` homónima del módulo (`fn distancia` y `@impl Punto { fn distancia }`
  conviven en la Semántica);
- los cuerpos de hooks por `(nombre, línea)`;
- los enums: una variante con payload es un `VariantCtor` (la aridad viene
  del esquema); en un enum suma, una variante sin datos es un `EnumValue`
  sin campos, **uno solo por variante**, que `match` reconoce por
  identidad; un enum estilo C da `EnumItem`.

`Image.type_params` reúne los parámetros de tipo de todas las unidades: un
`HookRef` cuyo dueño es uno de ellos viene de una cota (`print(x)` con
`T: Print`) y se despacha con el tipo del valor. Un parámetro no choca con un
tipo real de su archivo (la Semántica lo rechaza) y el despacho estático se
intenta siempre antes.

El resumen de la CLI (`loader/summary.py`) escribe los tipos con
`format_type` de la vista legible del HIR: un resumen y una vista legible del
mismo artefacto no pueden discrepar sobre cómo se llama un tipo.

## La interfaz del host: intrínsecos

`#extern cpp{}` no hace falta para imprimir. Una librería declara la
primitiva como **prototipo**, `fn __write__(str s) -> void;`, que viaja en el
HIR como una `FunctionDecl` sin cuerpo. Al llamar a una función sin cuerpo el
intérprete busca su nombre en `intrinsics.REGISTRY`: si está, ejecuta la
función de Python; si no, `RT008`.

Es una costura, no un parche: la misma primitiva la resuelve cada consumidor
del HIR a su manera —el intérprete con Python (`intrinsics/`), la VM con C++
(`Machine::host_call`, en `backend/src/vm/host*.cpp`)— sin que la librería ni
el HIR cambien. La superficie nativa es mínima (`__write__`, los bloques de
`stdlib/mem` y las llamadas al host de `stdlib/sistema` y `stdlib/text`) y
todo lo demás es suriaX encima. La lista completa está en
`stdlib/LLAMADAS_AL_HOST.md`. Una `.libsrx` no debería incrustar `#extern
cpp{}` para algo que pueda expresarse como prototipo + intrínseco.

Añadir un intrínseco es una entrada en `REGISTRY` (o `register`), sin tocar el
evaluador ni el loader. `suriax_write` y `__write__` son el mismo servicio
bajo dos nombres.

**Mismo contrato en los dos motores.** Las llamadas al host no son
*syscalls*: son servicios con el mismo contrato en el intérprete y en la VM,
porque un programa no debe poder notar en qué motor corre:

- los mensajes de error son canónicos (`FileAccessError`), no el
  `strerror` del sistema, que cambia con el idioma y la plataforma;
- los archivos se leen y escriben como UTF-8 **sin traducir** los fines de
  línea (`newline=""`);
- una carpeta se lista ordenada por nombre: el orden del sistema de
  archivos no está definido;
- la entrada estándar se lee como bytes y se decodifica como UTF-8, no con
  la codificación de la consola; el fin de línea no forma parte de la
  línea. `fijar_entrada` permite cambiarla: bajo el depurador la entrada del
  proceso es el canal del protocolo, y si el programa la leyera se comería
  los mensajes del editor. Saber si queda entrada exige intentar leerla
  (`_peek_line`);
- las rutas son `os.path` tal cual: son las mismas funciones con las que el
  compilador en Python ubica librerías y escribe rutas en el `.phir`, así
  que el compilador escrito en suriaX tiene que producir las mismas cadenas
  (la VM reimplementa `ntpath`/`posixpath` y la prueba diferencial compara);
- lanzar un programa no pasa por un shell: el primer argumento es el
  programa y los demás le llegan tal cual, así un nombre con espacios o con
  `;` no se convierte en otra orden. Su salida se decodifica con
  reemplazo: puede no ser UTF-8;
- `__salir__` termina sin desenrollar y sin correr ningún `__free__`, como
  `std::_Exit` (no `std::exit`, que destruiría los estáticos); vuelca antes
  lo ya escrito;
- `__borrar__` solo borra carpetas vacías (vaciarlas es una decisión del
  programa, no un efecto secundario) y lo que no existe es un error (suele
  ser un error de ruta); `__renombrar__` es atómico, la forma de escribir un
  archivo sin dejarlo a medias: un temporal y renombrarlo;
- `__modificado__` da milisegundos desde 1970, la unidad de `tiempo.ahora()`.

**Texto.** Los índices cuentan *code points*, como `s[i]`. Las clases de
caracteres usan la base de datos de Unicode sin idioma (el mismo resultado
en cualquier máquina). `is_digit` es `isdecimal` y no `isdigit`, que acepta
`²` o `①`; `is_alnum` es `is_alpha or is_digit` con esas definiciones, y no
`isalnum`, que acepta `½`, para que las tres clases cuadren entre sí.
Partir, recortar y contar están en el host porque en suriaX costarían una
vuelta del intérprete por carácter; lo que devuelve varias partes se pide en
dos tiempos (`__cuenta_*__` dice cuántas, la otra las escribe en un bloque de
ese tamaño que la librería entrega como `Vector`, porque el host no fabrica
structs de la librería). `_lines_of` no es `str.splitlines`, que corta
también en `\f`, `\v`, `\x85`, U+2028… y daría números de línea distintos de
los del editor. `parse_float` comprueba la misma gramática que la VM y usa
`float()`, que como `strtod` da el `double` más cercano.

**Tipos de ancho fijo** (`intrinsics/casts.py`). `int8` y compañía son
tipos nominales de `stdlib/d_types`, no primitivos. Su ancho no se puede
escribir en suriaX (haría falta aritmética de bits sobre un entero que ya es
de 64), así que la librería declara la conversión como prototipo —`hook fn
__cast__(int n) -> int8;`— y el host pone el cuerpo. Es lo que hace el tipo
real y no una etiqueta con un `__sizeof__` al lado. Los enteros truncan en
complemento a dos, como hará la VM sobre el registro real; los flotantes se
redondean con `struct` al ancho IEEE-754 destino, y un desbordamiento da
infinito, como dice la norma. `CASTS` se indexa por el nombre simple del tipo
(`int8`, no `dt_variables.int8`): la identidad calificada es del compilador
(que dos homónimos de librerías distintas no compartan hooks); el host aporta
"la conversión a un entero de 8 bits", una propiedad del ancho. `ANCHOS` se
deriva del formato y tiene que coincidir con el `__sizeof__` de la librería.

## Valores (`values/`)

Lo más directo que preserve la semántica, sin envolver en el camino caliente:

| Tipo | Valor en Python |
|---|---|
| `int`, `float`, `bool`, `str` | nativos de Python |
| `char` | `str` de un *code point* |
| `null` | `None` |
| `T?` | el valor de `T`, o `None` |
| struct | `StructValue`: nombre + `{campo: Cell}` |
| item de enum estilo C | `EnumItem` (un `int` que sabe su nombre) |
| variante de enum suma | `EnumValue` (payload en celdas) |
| constructor de variante | `VariantCtor` |
| puntero | `Pointer` a una `Cell` |
| bloque de `__reserve__` | `Block` |
| `fn` con nombre | `FunctionValue` |
| `lambda` | `LambdaValue` |
| módulo importado | `Namespace` |
| `type` | `TypeValue` |

Decisiones que no se ven en la tabla:

- **Los campos son celdas**, para que `&p.x` y la escritura por un puntero
  tengan destino real. El payload de una variante también: participa del
  mismo modelo de memoria que un campo.
- **`FunctionValue`** no captura nada, así que se copia libremente y no
  tiene destructor. `==` compara la declaración y no el objeto de Python:
  `lib.f` crea uno nuevo cada vez que se evalúa.
- **`LambdaValue`** lee su entorno subiendo por el marco vivo donde se
  escribió, sin copiar nada. Es seguro porque la Semántica garantiza que una
  lambda no escapa: solo existe como argumento de una llamada y muere antes
  que ese marco. Guarda su unidad porque los tipos de su cuerpo son índices
  en el pool de esa unidad aunque la llame una librería (`Vector.filter`).
- **`VariantCtor`** es un valor y no una forma sintáctica que el intérprete
  reconozca, porque la variante también se nombra pelada (`Literal(5)`).
- **`EnumItem`** sigue siendo un `int` para todo (comparar, ordenar, el hash
  que comparte con la VM, `cast<int>`, guardarlo en un bloque), pero sabe su
  nombre: dentro de un genérico (`f"{x}"` con `x: T`) el tipo estático no
  nombra el enum y el texto lo decide el valor (`VERDE` y no `1`). Su
  atributo se llama `enum_of` y no `enum_name` para que lo que despacha
  hooks por `getattr(valor, "enum_name")` no lo tome por un tipo con hooks (un
  enum estilo C no puede declararlos, SEM006). `repr`/`str` siguen siendo los
  del entero, y la aritmética devuelve un `int` llano (`ROJO + 1` ya no es un
  item).
- **Una variante sin datos de un enum suma** es un `EnumValue` sin campos y
  no un entero: así la reconoce todo lo que despacha por el tipo del valor
  (`__eq__`, `__hash__`, `__cmp__`, `&v[i]`, un f-string en un genérico).
- El `repr` de un `StructValue` tiene la forma del lenguaje
  (`P{x: 3, s: "hi"}`): es la que sale en una traza o en un `throw` sin
  atrapar.

### Semántica de valor: `copy_on_bind`

Un struct es un **valor**; el único tipo que refiere a otro sitio es `ptr`.
Ligar a un nombre nuevo, asignar, pasar por parámetro, devolver, guardar en un
campo o recibir en un `catch` **copia**. Sin la copia, `var Caja b = a;`
dejaría a los dos nombres sobre el mismo objeto, `b.v = 99` cambiaría `a`, y
la regla de punteros perdería sentido: escribir por un `ptr` de solo lectura
es `SEM015`, pero bastaría pasar el struct por valor y mutarlo.

La copia es **profunda en los campos y superficial en los punteros**: celdas
nuevas para cada campo, pero un `ptr` guardado sigue apuntando a lo mismo
(eso es un préstamo). Un enum con payload se copia igual. Un **bloque en un
campo** (el almacenamiento de un `Vector`) es del struct, como el buffer de
un `std::vector`, y se copia celda a celda; un bloque ligado a una variable
`ptr` es un puntero y no se copia. Lo inmutable (primitivos) y lo que es
referencia a propósito (punteros, bloques sueltos, namespaces) se devuelve
tal cual.

No se copia lo que nadie más tiene: un literal recién creado o el resultado
de una llamada, que ya es una copia o algo transferido (`_NEW_KINDS`,
`_bound_value`). Copiarlo otra vez es trabajo tirado, y copiar un `Vector`
copia su bloque entero.

## Environment (`enviroment/`)

Un `Frame` es un diccionario `nombre -> Cell` con un `parent`: el espejo
dinámico de la cadena de `Scope` de la Semántica (misma forma, otra
estructura: la Semántica sabe qué existe y de qué tipo; el environment, qué
vale en esta ejecución). La resolución sube por la cadena en O(profundidad).

- El frame raíz de una llamada cuelga de los **globales de su unidad**, no
  del llamador: el lenguaje no tiene cierres y el scope es léxico.
- El cuerpo de una función corre en el **mismo** frame que sus parámetros:
  la Semántica los declara en el mismo scope, y los drops del cuerpo incluyen
  los parámetros que la función posee; en un frame hijo no se encontrarían.
- El shadowing entre frames es legal (la Semántica ya rechazó duplicados en
  un mismo scope).
- `Frame.lanzados` existe solo en el marco de un `catch`: un `catch (e)` no
  sabe al compilar qué atrapó, así que `throw e;` recupera de ahí el tipo con
  el que llegó el valor.

## Despacho de hooks (`hook/`)

El HIR trae a qué hook despacha cada sitio como un `HookRef` (dueño, clase,
nombre). `hook/dispatch.py` construye los índices que el evaluador consulta
en O(1):

- `(owner_type, kind, hook_name) -> (unidad, decl)` para los hooks;
- `(owner_type, nombre) -> (unidad, decl)` para los métodos de usuario
  (`c.__bump__()`), con el dueño sacado del primer parámetro;
- `(clave del origen, clave del destino) -> (unidad, decl)` para
  `__cast__`.

La clave de un hook es una **terna** porque el vocabulario no es cerrado: un
hook declarado por el usuario (HTIMS) llega con `kind == EXTENDED` y su
identidad en `hook_name`; los del vocabulario fijo llevan `hook_name == ""`.
`hook_key` es el único sitio que la construye, de modo que los llamadores
dicen qué buscan y no cómo se indexa.

La clave de un tipo (`type_key`) es estructural e **incluye los argumentos
de un genérico**: `Vector<int>` y `Vector<str>` son tipos distintos y no
pueden colapsar en la misma entrada de conversiones.

El cuerpo de un hook se busca por `(nombre, línea)` en su unidad, pero eso
solo no basta: la tabla de hooks del programa trae también los de sus
librerías (la Semántica los fusiona) con la línea de **su** archivo, y otro
hook del programa podría estar, por casualidad, en la misma línea.
`_is_body_of` compara la forma de la firma (primer parámetro y retorno, sin
`ptr`) y solo descarta lo que se ve distinto; lo que encajó por posición con
otra forma queda como respaldo para no dejar nunca un hook sin cuerpo. Gana
la primera unidad que registra una clave, el mismo orden determinista de la
fusión de la Semántica.

Un hook es una `FunctionDecl` normal: ejecutarlo es una llamada corriente.
Un `HookRef` vacío es una llamada normal.

## Memoria (`memory/`): el núcleo educativo

Aquí el intérprete gana su sueldo: **ejecuta** la propiedad y falla en
ejecución cuando el programa la viola. La Semántica ya rechazó lo que pudo
(`SEM004`, `SEM005`, `SEM015`); esto es la red para los caminos que el
análisis lineal conservador de `memory_check` deja pasar a propósito (por
ejemplo, a través de ramas). Lo que la Semántica ya garantiza no se
re-verifica: escribir por un `ptr` no mutable no se comprueba aquí.

### Celdas con estado

No hay arenas ni regiones: el modelo por regiones se retiró en v0.2.0 (ver
`docs/source/memory_decision.rst`), y una arena es un tipo de librería que
reserva un bloque y lo devuelve entero al destruirse, sobre estas mismas
celdas. Lo que hay es **una celda por binding** con estado:

| Estado | Se llega por | Leerla | Volver a operarla |
|---|---|---|---|
| `LIVE` | declarar / asignar | sí | sí |
| `MOVED` | `move x` | `RT001` | `RT002` |
| `FREED` | `free x` | `RT003` | `RT003` |

Que el estado viva **en la celda** y no en una tabla aparte es lo que hace
que un `Pointer` hacia ella vea la invalidación: desreferenciar un puntero a
una celda liberada es `RT003`, sin rastrear quién apuntaba a qué. Escribir en
una celda movida la **revive** (un valor nuevo no está movido, la misma regla
que `memory_check` aplica al reasignar); en una liberada, no.

### Drop automático

Al cerrar un bloque, `_exec_block` recorre `Block.drops` y destruye lo que
siga vivo. El reparto es deliberado: **qué** puede necesitar destruirse lo
dice el TIPO (estático, lo decidió la Semántica); **si** hace falta lo dice
el ESTADO de la celda (dinámico, ya estaba). Por eso un `move` dentro de un
`if` sale correcto sin análisis de flujo: si la rama corrió, la celda está
`MOVED` y no se toca.

El drop va en un `finally`: el bloque también se cierra por `return`,
`break`, `continue` y `throw`, y un drop solo en la salida normal sería una
fuga con cualquier `return` temprano. Los bloques sin drops —casi todos—
toman un camino rápido que no paga el `try`. `_cell_of_path` corre dentro de
ese `finally`, así que nunca llama a `read()`: una excepción ahí taparía la
que venía en curso.

Un `R?` que vale `null` no tiene nada que destruir (`T?` es un envoltorio y
hereda la respuesta de lo que envuelve); llamar al `__free__` con `null`
daría un `RT004` o una destrucción de más.

**Temporales.** Un valor con recursos que nadie recibe —`recibe(R{...})` no
le da dueño a nadie— muere al terminar la **sentencia** que lo produjo (el
frontend marca el nodo; el intérprete obedece). La marca es el largo de una
pila, y se suelta también si la sentencia sale por una excepción. Los de la
condición de un `if`/`while` mueren al terminar de evaluarla, como en C++;
si no, un `while` acumularía uno por vuelta. Si un argumento lanza, los ya
evaluados que eran nuevos se destruyen (`usa(R{...}, falla())` no le entrega
el `R` a nadie), como hace la VM con sus temporales.

**Destruir por tipo** (`_destroy_by_type`, el *drop glue*). Para lo que el
frontend no puede aplanar (`Drop.by_type`) se aplica la misma regla que
`compiler/sema/resolution/drops.py`: si el tipo declara `__free__`, corre ese
y se hace cargo de sus campos; si no, sus campos del último al primero; un
bloque de `mem` destruye sus celdas no vacías de la última a la primera y las
deja liberadas. Se hace con una pila explícita y no con recursión: una lista
enlazada puede ser más larga que la pila de Python.

**Un destructor nunca lanza** (`RT021`). Todo lo que destruye (fin de
ámbito, temporal, `free`) pasa por `_destroy` para que la regla no dependa de
por dónde murió el valor. Es la regla de C++ (destructores `noexcept`): si un
`throw` ya está subiendo y un `__free__` lanza otro, habría dos excepciones
en vuelo y el `catch` solo puede recibir una; la segunda reemplazaría a la
primera sin decir nada. Un `throw` escrito en un `__free__` ya es `SEM034`;
esto cubre el `__free__` que llama a algo que lanza.

### Move y préstamos

- `move x` transfiere el valor y marca la celda. Como **expresión** primero
  lee y luego invalida (una celda movida ya no se lee), y entrega el valor
  sin copiar: transferir es entregar el mismo objeto. `move p.x` marca la
  celda del campo; un `move a[i].x` (ruta dinámica) solo verifica sus
  lecturas y deja el rastreo fino al MIR, como `memory_check`.
- **Devolver transfiere.** `return x` de una ruta local con recursos
  (`transfers`, decidido por el frontend) deja la celda `MOVED`: si no, el
  drop del bloque destruiría lo que el llamador acaba de recibir. Vale
  también para un campo (`return a.b`). Una global devuelta se presta, no se
  entrega: marcarla la dejaría inservible para el resto del programa.
  Devolver un `int` o un campo de un receptor prestado no transfiere nada.
  Lo que no se transfiere y no es nuevo se devuelve **copiado**: si no,
  `dame().n = 5` cambiaría la global que `dame` devolvió.
- **Parámetros.** Cada uno recibe su copia, salvo uno declarado `ptr`, que es
  un préstamo: copiarlo rompería justo lo que existe para permitir, que un
  hook o un método muten el receptor. Lo decide el tipo declarado.
- **Receptor de un método.** Un objeto se comparte tal cual (sus campos son
  celdas: es su propio préstamo), y un método que lo muta se ve fuera, como
  un `T ptr mutable`. Un escalar que el método toma por `T ptr` recibe el
  préstamo de su celda, como `&x`.
- **Préstamo de un elemento.** `&b[i]` (lo que usan `Vector.at`/`at_mut`)
  solo existe para un objeto: la VM lo presta por su handle y no tiene
  punteros al interior de un bloque para un escalar (eso es `RT011` en los
  dos motores). El préstamo presta **el objeto**, no la celda
  (`Pointer.target`): si el contenedor lo reemplaza (`set`, `v[i] = x`) o lo
  saca (`take`), la celda tiene otro objeto y leer por el préstamo viejo es
  `RT003`, como en la VM. El préstamo de una variable sí sigue a la celda:
  `p = &x; x = 5` lee 5, como en C.

### Bloques (`memory/block.py`, `intrinsics/memory.py`)

Un `Block` es lo que entrega `__reserve__`: N celdas contiguas, cada una su
propia celda, así `&buf[i]`, la escritura por índice y el estado move/free
viven en la celda sin casos especiales. Es deliberadamente mínimo: reservar,
indexar, copiar, mover y soltar; el realloc y el crecimiento los pone una
librería encima (`stdlib/mem`) y el layout real es cosa del backend. La
reserva pide primero la lista entera de una vez, para que una reserva
imposible falle en el acto (`RT023`) en vez de crear celdas durante minutos.

- `__copy__` copia por valor (un struct con sus bloques), como la VM: soltar
  el bloque viejo destruye lo que tiene, y compartir objetos se llevaría los
  datos del nuevo.
- `__take__` saca un valor y deja la celda movida: es lo que necesita `pop`
  de un vector con destructor (devolver una copia dejaría dos dueños).
- `__move__` es `__copy__` dejando el origen vacío: así crece un vector con
  destructor (reservar mayor, mover, soltar el viejo, que ya no tiene nada
  que destruir).
- `__release__` no devuelve memoria al sistema (de eso se encarga el
  recolector de Python): marca cada celda liberada, que es el invariante que
  le importa al lenguaje. Marca además `released`, para que un acceso por un
  préstamo viejo diga que el contenedor reubicó su almacenamiento o murió, y
  no mande a buscar un `free` que no existe.

### El backend nativo de memoria (`runtime/logic_mem/`)

La máquina de estados de las celdas tiene una implementación en C++ puro
(`include/mem_core.hpp`), sin pybind11 ni Python, para que cualquier
consumidor la pueda enlazar. Un `Value` es etiquetado (`null`, `int`,
`float`, `bool` y un id `EXTERN` opaco): lo que no es primitivo lo guarda el
host y el núcleo nunca toca un objeto de Python. Las operaciones devuelven un
**código de estado** y no excepciones, para no atar a quien lo enlace al
runtime de excepciones de C++. Los handles son monotónicos dentro de un run
(sin reuso no hay *stale handle*) y `reset()` recicla todo entre runs; el
intérprete lo llama al empezar cada `run` para no acumular celdas de
programas anteriores en el mismo proceso.

`cxx_entry.cpp` es el adaptador pybind11 (módulo `memory_c`): convierte
objetos de Python a `Value` y guarda lo no primitivo en su propio almacén.
`memory/native.py` ofrece `NativeCell`, con la misma interfaz que `PyCell`,
así el evaluador no cambia; traduce los códigos de estado a `RT001`/`RT002`/
`RT003`/`RT015` con su posición (un doble `free` se informa como uso tras
`free`). Un `EnumItem` viaja envuelto (`_TaggedItem`) como objeto opaco: el
núcleo guardaría el `int` como `int64_t` y devolvería un entero sin nombre.

Selección (`pointer._select_cell`): el nativo si `memory_c` carga, si no
Python puro, sin que el frontend dependa nunca de esto. `SURIAX_NATIVE_MEM=0`
fuerza Python y `=1` exige el nativo. `LOAD_ERROR` guarda por qué no cargó,
porque "no se construyó", "se construyó para otra versión de Python" y "el
`.so` está roto" se arreglan distinto.

El `.so` se construye con el CMake único del repositorio (`cmake -S . -B
build && cmake --build build`) con el mismo Python del intérprete, y queda en
`runtime/logic_mem/build/`, donde lo busca `runtime/cxx_api.py`.
`test/e2e/test_native_memory.py` valida la clase `Memory` y compara la salida
de los dos backends.

### `runtime/cxx_api.py`

El único punto de entrada del runtime hacia un módulo nativo: no está atado a
ninguno, descubre las bibliotecas bajo `runtime/<módulo>/build`, las carga y
las cachea (`api.load("memory_c")`).

## El evaluador (`evaluator/`)

`Evaluator` compone un mixin por área (llamadas, destrucción, celdas,
sentencias, `match`, memoria, excepciones, expresiones, texto, aritmética,
igualdad, asignación, accesos, tipos), como el `ScopeResolver` de la
Semántica. `exec_stmt` y `eval_expr` despachan por `WhichOneof` contra
tablas `str -> método` construidas una vez por instancia. El control de flujo
va por señales (`_Return`, `_Break`, `_Continue`): cuestan solo cuando
ocurren y no hay banderas en el camino caliente.

**La unidad activa.** Los tipos de las expresiones viajan como índice en el
pool de **su** unidad (`Expr.type_id`, esquema 2), así que resolverlos exige
saber de qué módulo salió la expresión. `call_function` la cambia al entrar y
la restaura al salir; el nivel de módulo de una librería corre con esa
librería activa, porque resolver sus tipos contra el pool del programa daría
un fallo interno o, peor, otro tipo en silencio. Por la misma razón el tipo
de retorno o de un parámetro se resuelve en la unidad de la función, no en la
del llamador.

**Llamadas.**

- Una función con tipo de retorno que se cae por el final es `RT017`, no un
  `null` silencioso: el lenguaje no tiene coerciones ni inferencia, y ese
  `null` aparecería impreso tres funciones más allá. Es un error de
  ejecución y no de compilación a propósito: decidirlo estáticamente exige
  tratar los bucles infinitos como divergentes, y sin eso se rechazaría un
  `while` infinito legítimo; manda el contrato de cero falsos positivos.
- El `RecursionError` de Python se convierte en `RT019` en el marco donde
  ocurrió; si construir el error vuelve a agotar la pila, lo convierte el
  marco de arriba, con más margen. Nunca sale un traceback. El límite no es
  un número fijo (depende de cuánto anida cada cuerpo; la VM tiene el suyo),
  así que el mensaje dice la profundidad alcanzada.
- Un prototipo llama a su intrínseco; el host no sabe desde dónde lo
  llamaron, así que su error recibe la posición del sitio de llamada
  (`ubicar`). Soltar un bloque destruye sus celdas no vacías.
- `x.hook(...)`: el receptor no viaja en `node.args`; se detecta porque al
  cuerpo le falta exactamente un parámetro, y vale igual para `x.print()`
  que para `b.__gravity__(dt)`. Se evalúa antes que los argumentos: es el
  orden escrito y puede tener efectos.
- `len(s)` de un `str` y `print` de un primitivo son nativos. Llegan como un
  `HookRef` con dueño primitivo que marca el frontend: se reconocen por tipo,
  y una `fn len` del usuario nunca pasa por ahí.
- Una llamada comprobada contra una **cota** (`print(x)` con `T: Print`,
  `x.area()` con `T: Forma`) se despacha por el tipo del valor, porque el
  cuerpo genérico es uno solo para todas las instancias. Sin destino es un
  error explícito: no se adivina.
- `Tipo.metodo` como valor toma el dueño del receptor (el primer parámetro,
  ya canónico), no del nombre escrito, que puede llevar un alias que solo
  existe en esa unidad.
- Un `EnumItem` que entra en algo declarado `int` deja de ser el item: si
  no, un genérico que lo recibiera lo escribiría por su nombre.

**Aritmética** (`arithmetic.py`). Dos targets del mismo programa no pueden dar
números distintos, y de ahí salen todas las reglas:

- `int` es de 64 bits con signo y **envuelve** al desbordar, como el target
  web (`BigInt.asIntN(64, …)`) y la VM. Además, un valor desbordado no
  cabría en una celda nativa (`int64_t`) y daría un error de pybind11, que no
  es un diagnóstico del lenguaje.
- La división entera **trunca hacia cero** (como C e `i64.div_s`, no como el
  `//` de Python): `-7 / 2` es `-3`. El resto lleva el **signo del
  dividendo** (`-7 % 3` es `-1`), que es lo que hace la instrucción del
  hardware. Las dos reglas se sostienen mutuamente: con ese cociente y ese
  resto se cumple `(a/b)*b + a%b == a`. `INT_MIN / -1` desborda.
- Dividir por cero es error (`EXC001`) solo entre **enteros**, donde no hay
  respuesta y el hardware trapea. Entre flotantes, IEEE-754 da `±inf` o
  `NaN`, y se construyen a mano porque el `/` y `fmod` de Python lanzan.
  Dividir por un cero literal ni compila (`SEM035`).
- Bits sobre 64 bits con signo: `<<` envuelve, `>>` es aritmético; un
  desplazamiento fuera de `[0, 64)` es `EXC005` (en C es indefinido).
- `??` cortocircuita como `or`. `!=` es siempre la negación de `==`, también
  con un `__eq__` declarado; los cuatro operadores de orden de un tipo propio
  salen del mismo `__cmp__`, que la Semántica ya exigió (`AST006`,
  `SEM039`): si falta, el HIR no salió de este frontend y se dice con
  posición en vez de inventar un orden.

**Igualdad y hash** (`equality.py`). `==` es igualdad de valor: un struct o
enum con `__eq__` usa el hook; sin él, campo a campo con la igualdad de cada
campo (comparar la identidad de Python daría `false` justo después de
`b = a`, que copia). Un puntero compara la dirección y no lo apuntado:
seguirlo podría no terminar (una lista circular) o confundir dos préstamos de
cosas distintas que valen lo mismo. Un bloque en un campo, igual: el
intérprete no sabe cuántas celdas están en uso, así que el contenedor que lo
sabe declara su `__eq__` (`Vector` lo hace). El hash es **el mismo de la VM**
(splitmix64 para enteros, FNV-1a de 64 bits sobre el UTF-8 de un texto),
porque el orden de las claves de un diccionario depende de él y los dos
motores lo imprimen igual.

**`cast`** (`types.py`). Un `char` es un escalar de Unicode (0..0x10FFFF sin
los sustitutos, que solo existen en UTF-16); un `byte` trunca módulo 256 como
la VM; un primitivo a `str` usa el mismo texto que un f-string, para que
`cast<str>(true)` y `f"{true}"` no puedan diferir. Un `__cast__` se busca por
el **par** (tipo estático de origen, destino): un tipo puede declarar varias
conversiones (`int -> int8` y `float -> int8`) y el `HookRef` no las
distingue. Un `__cast__` prototipo lo resuelve el host por el destino, no por
nombre (todos se llaman `__cast__`). Hacia un enum sin payload no se
transforma nada —el valor ya es el entero y el nombre es cosa de la
compilación—: va antes de la tabla para no exigir un `__cast__` vacío, y solo
le da su `EnumItem`. Saber si un tipo es un enum se pregunta a la tabla de
símbolos que el HIR ya transporta: ni un dato nuevo en el esquema ni una
marca del frontend.

**Indexar y acceder** (`access.py`, `cells.py`). `s[i]` de una cadena cuenta
*code points*, lo mismo que `len`: contar dos cosas distintas en la misma
cadena sería una trampa. Un nominal con `__index__`/`__index_set__` despacha
al hook también a través de un puntero (`v: Vector<T> ptr`), y el receptor es
el propio puntero, así `__index_set__` escribe en el original. Un `E ptr`
tiene dos formas en ejecución, el préstamo de una celda o un bloque de
`mem.reserve`, cuyo valor es su elemento 0; el deref implícito de `.campo` y
de `match` sigue las dos.

**`match`** (`matching.py`). Un patrón es una expresión que se evalúa y se
compara (`case 0`), o desestructura una variante (`case Nodo.Literal(v)`):
entonces sus argumentos son nombres que se van a ligar y no se evalúan, y el
payload se liga **por celda** (mutarlo en la rama se ve fuera). Que las dos
formas se escriban igual evitó inventar una sintaxis de patrones. El sujeto
se desreferencia solo, como en `.campo`, porque un árbol recursivo se
escribe con punteros (`Suma(Expr ptr, Expr ptr)`) y exigir un deref
explícito haría imposible el caso que motiva los tipos suma. Una variante sin
datos es un objeto único y se compara por identidad, sin pasar por el
`__eq__` del programa: un `match` elige la forma, no la igualdad declarada.
`case null` mira el sujeto sin desreferenciar (en un `T ptr?` el que puede
ser null es el puntero); `case v` liga el contenido prestado.

**Texto de un valor** (`text.py`, `formatting.py`). Con el tipo estático, un
item de enum se escribe por su nombre, como hace la VM con la tabla de
nombres del MIR; un tipo concreto no nominal manda (`var int n =
Color.VERDE;` escribe `1`). `{x!r}` da la representación (comillas y escapes,
el enum con su tipo), y un struct se escribe siempre así, como el `str` de
Python que por defecto es el `repr`. Dentro de un genérico el tipo estático
es `T` y no nombra nada, así que decide el valor (`_value_text`): sale igual
que con el tipo concreto, salvo que el valor no distingue un `str` de un
`char`. El formato de un f-string (`[0][ancho][.precision][tipo]`) es un
algoritmo propio y no el `format` de Python, para que la VM haga exactamente
lo mismo.

## Errores y excepciones (`errors/`, `exceptions.py`)

Una jerarquía propia, separada de los errores de compilación: aquí el
programa ya pasó el análisis y falla ejecutando. Cada error lleva un código
estable y la posición del nodo. Hay dos familias:

- **`EXCxxx`** (`ExcepcionDelPrograma`): una operación sin resultado posible
  —dividir por cero, un índice fuera de rango, un texto que no es un
  número—. Es una excepción **del programa**: el `try` más cercano la atrapa
  (`catch (excepciones.DivisionPorCero e)` o `catch (e)`), y solo si nadie lo
  hace termina el programa.
- **`RTxxx`**: el programa está roto o la máquina no puede seguir (usar algo
  movido, agotar la pila, un destructor que lanza). No se atrapan.
  `severity` es `critical`, y `panic` en las violaciones de memoria.

Unos casos que vale la pena entender:

- Una `EXCxxx` se convierte al struct `excepciones.<Tipo>`
  (`stdlib/excepciones.libsrx`) en **un solo sitio**, el `try`, que es el
  único que sabe que alguien quiere atraparla: quien detecta el fallo no
  necesita saberlo. Si ninguna rama la acepta, se relanza la original con su
  código. Su clave de tipo es la canónica (la del export de la librería), la
  misma que el HIR escribe en el `catch` aunque el import use otro alias.
  Sin atrapar, un `throw` de una de esas excepciones (`IndiceFueraDeRango`,
  que lanza `Vector`) se informa con su código y no como `RT020`: es el mismo
  tipo que lanza el acceso a un bloque y tiene que decir lo mismo.
- `RT012` no es atrapable: la Semántica ya rechaza una conversión sin
  resultado (`SEM016`), así que llegar ahí es un HIR inconsistente. Una
  conversión que pueda fallar en un programa válido (`str -> int`) es
  `EXC004`.
- `EXC002` se comprueba antes del acceso: la memoria queda intacta y el
  programa puede seguir.
- `RT018`: no todo cruza a C++ (un bloque de `str` es una lista de objetos,
  no un buffer). Es de ejecución porque el tipo del prototipo es válido; lo
  que falla es el contenido, que solo se conoce al llamar.
- `RT022`: un `finally` que lanza mientras ya viajaba otra excepción. Corría
  precisamente porque una salía, y el `catch` de afuera solo puede recibir
  una: es la misma regla que `RT021`.
- `RT023`: el intérprete no cuenta bytes como `suriax-hir --memoria-max` (el
  tamaño de sus objetos de Python no dice nada del programa); lo da solo
  cuando una reserva no cabe en la máquina.

**El filtro de un `catch`** compara el tipo **estático** del valor lanzado
—el que anotó la Semántica en el `throw` y viaja en el HIR— con el de la
rama, entero y canónico, como la VM (una etiqueta por tipo). Mirar el valor
en ejecución confundiría un `char` con un `str` de largo 1 y compararía los
nominales por nombre corto (`catch (b.Error e)` atraparía un `a.Error` de
otra librería). La prueba dinámica (`_is_of_type`) queda solo como respaldo
si el HIR no trae el tipo; es la única parte del intérprete que pregunta el
tipo de un valor. `throw e;` dentro de un `catch (e)` relanza con el tipo con
que llegó, como `raise` en Python, para que un `catch` de más arriba lo siga
reconociendo. Lo lanzado se recibe por valor, una copia.

`finally` corre al salir por cualquier camino, también tras un `expect`
fallido, salvo un `RT`, que termina el programa como un proceso que muere.
`ExpectFallido` no es un `Thrown`: ningún `catch` lo atrapa (una prueba no
puede rescatarse de su propia comprobación).

**Posiciones.** La sentencia más interna que ve un error es la que falló y lo
sitúa en su unidad (`set_error_unit`), solo la primera vez. Con archivo sale
`(ruta:línea:col)`, solo fuera del programa principal, como los diagnósticos
de una librería al compilar; la ruta es la pública del `.phir`
(`<stdlib>/array/vector.libsrx`), corta e igual en cualquier máquina. Una
excepción que nace dentro de la **stdlib** (un intrínseco de archivos,
`text.parse_int`, un índice de `mem`) lleva en cambio la posición de la
llamada del programa que entró en ella: la línea de `vector.libsrx` no le dice
nada a quien llamó a `v.get(9)`. Si el struct lanzado trae `linea`/`columna`
en 0 se rellenan; distintas de 0 ya las puso quien las sabía. Un `RT` dentro
de la stdlib conserva la posición de la librería: es un fallo de ella.

## El orquestador (`interpreter/`)

`run(image, config)`:

1. construye el frame global de cada unidad (funciones, enums y sus items,
   que también resuelven pelados: `case Rojo:`), librerías primero y el
   programa al final;
2. corre el nivel de módulo de cada unidad en orden de declaración;
3. llama a la entrada (`interpreter.entry`, por defecto `main`);
4. destruye los globales y devuelve el código: el `int` de la entrada, 0, o
   70 (`EX_SOFTWARE`) si un error quedó sin atrapar.

**Modo guion.** Sin `main` y sin otra entrada pedida, el nivel de módulo es
el programa y termina con 0: así un `.srcx` estilo guion es ejecutable. Si se
pidió otra entrada y no existe, es `RT009`.

**Los globales mueren** al terminar, como los locales de un bloque: del
último declarado al primero, y las unidades al revés de como se
inicializaron, así el programa destruye lo suyo antes que sus librerías (un
global del programa puede depender de uno de una librería, por ejemplo un
`File` de registro que usa su `__free__`, y al revés no): la regla de C++
para los estáticos. Mueren tras una terminación normal y tras cualquier
error sin atrapar —`throw`, `EXCxxx` o `RT`—: un `RT` no es un `std::abort`,
el intérprete sigue vigilando el estado y un destructor que choca con él da
su propio error. El error original se escribe **primero**, para que lo que
digan los destructores no lo tape; si el fallo vino de destruir los
globales, no se reintenta. `sistema.proceso.salir` no los destruye. Qué
destruir lo decide el valor (`_has_destructor`, la pregunta de
`owns_resources` hecha sobre el valor), porque el HIR no lleva drops de nivel
de módulo y un campo nuevo en el esquema obligaría a regenerar el modelo de
la VM: un valor sin ningún `__free__` dentro no tiene nada que correr y un
puntero no es dueño. Tras destruir un global su celda queda liberada: si el
destructor de otro lo lee, es un uso tras `free` que se dice.

**Pruebas** (`run_tests`). Cada bloque `test` corre **aislado**: con los
globales de todas las unidades recién iniciados y destruidos al terminar, así
el resultado no depende de qué pruebas corrieron antes. Un `throw` sin
atrapar, un `expect` que no se cumple, un error de ejecución o un fallo al
iniciar o destruir sus globales la marcan fallida sin abortar la corrida.
`errfinally` corre solo si falló y `finally` siempre después, cada uno en su
ámbito sobre los globales. Aciertos y fallos salen por la salida estándar en
el orden en que corren (por dos canales se desordenarían en una tubería), y
el código es 0 o 1, el contrato de `test/main.py`.

## El depurador (`depurador/`, `dap/`)

`depurador/` es el núcleo y no sabe de protocolos ni de editores: decide
cuándo se detiene el programa y sabe contar lo que hay en ese momento. Quien
lo usa (`dap/`, una prueba, una consola) le da una función `al_parar`, y el
programa sigue cuando esa función vuelve. Se engancha en `exec_stmt`, por
donde pasa toda sentencia con su posición y su marco, y en `call_function`;
apagado, cuesta una comparación por sentencia.

Lo que lo hace de suriaX es la columna de **propiedad**: cada variable vive
en una celda que ya lleva su estado, así que el depurador dice de cada nombre
si es `dueña` de su valor, `prestada` (un puntero), `movida` o `liberada`.

Ante un error se detiene **en la sentencia que falló**, con la pila y las
variables intactas: cuando el error llega arriba ya no queda nada que mirar.
`SIN_ATRAPAR` para solo si ningún `catch` lo va a recibir (cuenta los `try`
abiertos con algún `catch`); `TODOS`, en cuanto se lanza. Un `RT` no es
atrapable nunca. Los puntos de parada se ponen sobre archivos de verdad: el
`.phir` guarda la ruta pública, y `fuente_de` la deshace; `misma_ruta`
normaliza porque el editor y el compilador escriben la misma ruta de formas
distintas.

`dap/` traduce al **Debug Adapter Protocol** (`python compiler/main.py
--dap`): JSON por la entrada y la salida estándar con su longitud delante.
Lo entienden VS Code, Neovim, Emacs y los IDE de JetBrains, así que hablarlo
aquí, y no dentro de una extensión, deja la lógica en el compilador y a cada
editor solo el trabajo de lanzar el proceso. Hay dos hilos: el principal lee
y contesta peticiones; el del programa compila y ejecuta, avisa con
`stopped` cuando se detiene y espera a que una petición lo despierte. Lo que
el programa escribe se convierte en eventos `output` (la salida estándar es
el canal) y su entrada estándar es una vacía. La propiedad llega al editor
como el tipo de cada variable y como un ámbito propio, `Propiedad`. La
desconexión corta el programa con `_Shutdown`, que hereda de `BaseException`
para que ningún `except Exception` del intérprete se la trague. Las banderas
de `launch` las interpreta una función que da la CLI (el depurador no conoce
la terminal) y se comprueban al lanzar, no a mitad de la sesión.

## `#extern cpp` ejecutable (`runtime/extern_cpp/`)

El mecanismo es el de siempre, prototipo + intrínseco: un `fn saluda() ->
void;` sin cuerpo es un contrato que alguien tiene que cumplir; los
intrínsecos lo cumplen con Python y `extern_cpp.bind` con el C++ que trae el
propio programa:

```srcx
#extern cpp{
#include <iostream>
extern "C" void saluda() { std::cout << "hola\n"; }
}

fn saluda() -> void;

fn main() -> int { saluda(); return 0; }
```

`bind` junta los bloques de toda la imagen (los de las librerías también: es
C++ que el programa necesita), los escribe en una unidad de traducción con
`#line` hacia el `.srcx` de cada bloque (para que un error del compilador de
C++ apunte al archivo que escribió el usuario, como `suriax-hir --emit-cpp`),
la compila a una biblioteca compartida y liga con `ctypes` cada prototipo que
el `.so` exporte. Nunca lanza: lo que falla va en el `Report`, y un prototipo
que no se liga queda como estaba (puede cumplirlo el host en Python, como
`__write__`). La VM hace lo mismo en su enlazado, sin `ctypes`.

Decisiones:

- **`extern "C"` es obligatorio**: el símbolo se busca por nombre y el
  *mangling* de C++ lo cambia según la firma.
- **Solo se ligan los prototipos que el programa declara**: el contrato lo
  fija el lenguaje, no lo que exporte la biblioteca.
- **No se recompila si nada cambió**: el compilador de C++ en cada ejecución
  convertiría un programa de milisegundos en uno de segundos. El compilador y
  las banderas se escriben dentro del `.cpp` generado, así un cambio de
  banderas cambia el archivo e invalida la caché.
- **Un solo estándar de C++** para todo el proyecto (`CXX_STANDARD` de
  `version.py`, el que lee CMake): un bloque compilado en otro estándar que
  el backend que lo enlace es un conflicto que compila y falla después.
- **Compilador**: el del yaml (`toolchain.cxx_compiler`), si no `CXX`, si no
  el que esté instalado. Uno escrito a mano se usa tal cual: caer en otro en
  silencio produciría otro binario. Hace falta un compilador, no un sistema
  de build: no se genera CMake ni Makefile.
- **Banderas**: tres fuentes que se suman porque responden a preguntas
  distintas —dónde están los `#include`, las del proyecto (yaml) y las de la
  máquina (`SURIAX_CPP_FLAGS`)—, más las que declaran los propios bloques
  (`requires(...)`). Las de enlazado son de la máquina (la misma librería
  necesita `-lX11` la use quien la use) y la variable de entorno no depende
  de `pyyaml`, que es opcional. Las de los bloques van primero: quien trae el
  C++ sabe de qué depende (el consumidor de una librería que usa X11 no tiene
  que saberlo), y la última palabra la tiene quien compila. `c_flags` se suma
  también al C++: un bloque que usa una librería de C necesita sus banderas
  de enlazado.
- **Windows**: `-dumpmachine` dice para qué máquina produce el compilador.
  Si produce 32 bits por defecto (el clang de Windows) y el proceso es de 64,
  se pide `-m64`. Con la ABI de MSVC una DLL solo exporta lo marcado
  `__declspec(dllexport)`, y un `extern "C"` corriente no lo está: se compila
  primero el objeto, se leen sus símbolos COFF (`definidos_coff`, la misma
  lectura que `backend/src/externo.cpp`) y se exporta solo lo que el programa
  declara y el objeto define (un `/EXPORT` de algo inexistente rompe el
  enlazado). `-fPIC` solo en ELF. Los mensajes de MSVC no vienen en UTF-8.

**La frontera de tipos** (`abi.py`): `int` → `int64`, `float` → `double`,
`bool` → `bool`, `char` → `uint32` (un *code point*, no un byte), `str` →
`const char*` UTF-8 a la ida, `byte` → `uint8`, `byte ptr` → `uint8_t*`.
Esta tabla tiene que decir lo mismo que `compiler/htims/utils/cxx.py`, que
genera el prototipo C++ que el usuario implementa: son los dos lados del
mismo contrato, no se importan una a la otra (`htims` no depende del runtime)
y un test las compara. No cruzan un nullable (cómo viaja el nulo no está
fijado), un nominal (su layout lo decide el backend), un `type` ni un
`error T`. Un `str` o un puntero de **retorno** no se ligan: quién libera ese
buffer o de quién es esa memoria son preguntas de propiedad sin decidir.

**Bloques de memoria** (`buffers.py`). La memoria del intérprete no son
bytes: es una lista de celdas con estado. C++ no puede leer eso, así que se
copia a un buffer contiguo, se pasa el puntero y al volver se copia de vuelta
celda a celda con `write` (escribir es una operación del modelo de memoria y
en la celda nativa `.value` es de solo lectura). Es copia de entrada y
salida, no memoria compartida: C++ no ve cambios de suriaX durante la
llamada (no puede haberlos: hay un solo hilo) y suriaX ve los de C++ al
volver. Solo cruzan bloques de `int`, `float` o `byte`: uno de structs o de
cadenas es un grafo de objetos (`RT018`). Que un bloque es de `byte` lo dice
el tipo del parámetro, no las celdas, que son enteros de Python.

Ejemplos que corren: `docs/source/internals/extern_cpp/`.

## No-objetivos

- **Rendimiento.** Es Python y es educativo: corrección y claridad antes que
  velocidad; tree-walk directo, sin bytecode ni JIT.
- **Ser el runtime definitivo.** La VM consume el mismo HIR; el intérprete es
  el oráculo del *differential testing* y la base del depurador.
- **Reimplementar reglas semánticas.** Todo lo que valida ya lo decidió la
  Semántica y viaja en el HIR.
- **Concurrencia, FFI general, un GC sofisticado.** La propiedad con `move`
  es determinista y no los necesita.

Lo que todavía falla está en `c_errorstfix.md`, incluido el catálogo de
comportamientos que terminan en `ICE000`.
