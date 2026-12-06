# Backend C++: lector del HIR, MIR y VM

El backend nativo **lee** el HIR, lo **resuelve**, lo baja a **MIR**
(registros virtuales y CFG), **verifica** la propiedad sobre el grafo y lo
**ejecuta** en una VM de registros. Vive en `backend/`, se construye con el
CMake de la raíz (`cmake/`) y su CLI es `suriax-hir`. Falta el JIT y
cualquier artefacto nativo (ver `c_errorstfix.md`, punto 1).

```
  frontend Python                backend C++
 ┌────────────────┐   .phir     ┌──────────────────────────────────────┐
 │ lexer → parser │ ──────────▶ │ leer      include/hir/loader.hpp     │
 │ → AST tipado   │  protobuf   │ ligar     Image (N unidades)         │
 │ → semántica    │             │ ver       include/hir/view.hpp       │
 │ → HIR          │             │ resolver  include/hir/resolve.hpp    │
 └────────────────┘             │ bajar     include/mir/mir.hpp        │
                                │ verificar include/mir/verify.hpp     │
                                │ ejecutar  include/mir/vm.hpp         │
                                │ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ │
                                │ JIT / binario nativo    (pendiente)  │
                                └──────────────────────────────────────┘
```

Las bajadas del resto del compilador (AST → HIR, HIR → WIR) están en
[lowering.md](lowering.md); el HIR, en [hir.md](hir.md).

## Cómo verlo

```bash
python compiler/main.py prog.srcx --emit-hir              # -> dumps/prog.srcx.phir
build/bin/suriax-hir dumps/prog.srcx.phir                 # resumen
build/bin/suriax-hir dumps/prog.srcx.phir --pretty        # vista legible
build/bin/suriax-hir dumps/prog.srcx.phir --link          # + unidades ligadas
build/bin/suriax-hir dumps/prog.srcx.phir --verify        # ¿algún nodo sin handler?
build/bin/suriax-hir dumps/prog.srcx.phir --resolve       # funciones, slots, llamadas
build/bin/suriax-hir dumps/prog.srcx.phir --mir           # el MIR + la verificación
build/bin/suriax-hir dumps/prog.srcx.phir --run           # lo ejecuta en la VM
build/bin/suriax-hir dumps/prog.srcx.phir --run --trace   # + cada llamada y retorno
build/bin/suriax-hir dumps/prog.srcx.phir --run --memoria # + objetos, cadenas y bytes
build/bin/suriax-hir dumps/prog.srcx.phir --run --pasos 0 --memoria-max 512M
build/bin/suriax-hir dumps/prog.srcx.phir --run --extern libmio.so  # C++ ya construido
build/bin/suriax-hir dumps/prog.srcx.phir --emit-cpp extern.cpp
```

`--mir` imprime una línea por instrucción, agrupadas por bloque, con su
terminador: el mismo programa que en `--hir-pretty` era un árbol aquí es un
grafo. Cuánto más rápida es la VM que el intérprete, y por qué existe, está
medido en `docs/source/vm_decision.rst` (`python utils/bench/bench_vm.py`).

## El lector del HIR

### Por qué existió antes que el MIR

El lector (`hir/loader.hpp`) es el paso 3 de `compiler/hir/PROTOBUF_BRIDGE.md`
(sección 4) y su propósito original no era ejecutar nada sino **congelar el
contrato de la frontera**: mientras exista un consumidor C++ que lee todo lo
que el emisor escribe, y una prueba que lo compara con el lector de Python, el
HIR no puede derivar sin que se note. Cuando empezó el lowering a MIR, la
entrada ya estaba probada.

Es un espejo deliberado de `runtime/interpreter/loader/`: las mismas piezas
(`load_module`, `Unit`, `Image`, `load_image`), los mismos índices y la misma
regla de resolución de rutas (cada `LibraryRef.phir` es relativo al
directorio del archivo que lo referencia, porque las unidades viajan juntas).
Dos lectores del mismo contrato que no se parecen son dos contratos.

- `Unit` es **dueña** de su `Module`: el árbol se recorre por referencia
  durante toda la vida de la imagen, y copiarlo por consulta sería copiar el
  programa. Sus índices son locales: funciones, dunders por `(nombre, línea)`
  (los overloads de `__cast__` comparten nombre y solo se distinguen por su
  posición), valores de los `enum` (solo variantes unidad: una con payload es
  un constructor) y bloques `test`.
- `Image` construye los índices **una vez** sobre todas las unidades. Eso
  convierte cada `HookRef` del árbol en un lookup O(1), que es la propiedad
  por la que los hooks viajan como referencia y no como `Symbol` embebido.
  `load_image` recorre las librerías con una worklist con vistos por alias:
  una librería compartida se carga una vez.
- `HookKey` es la terna (dueño, clase, nombre): desde HTIMS el vocabulario de
  hooks es abierto. `CastKey` es el par (origen, destino) por la identidad
  **estructural** del tipo (`type_key`), derivable de la firma del
  `__cast__`: el esquema no la repite.

Los errores viajan por **código de estado** (`LoadStatus`, `RunStatus`), no
por excepciones, igual que `runtime/logic_mem`: acoplar el ABI al runtime de
excepciones no compra nada, y este código lo puede enlazar algo que no lo
tenga. Las etapas que encuentran varios problemas los devuelven por **lista**
con su posición (`unresolved`, `unsupported`, `Finding`).

### Las dos invariantes

**1. Fail-fast de esquema.** `Module.schema_version` se valida antes de mirar
el contenido (`load_module`): un `.phir` de otra versión no es "casi
correcto", es un artefacto cuyo significado cambió. Las versiones soportadas
(`kSupportedSchemaVersions`) se mueven a la vez que las de
`runtime/interpreter/loader/` y `web/src/hir/decode.ts`, los tres lectores
vivos del contrato. Hoy son la 1 y la 2.

El esquema 1 (tipos inline, sin pool; el *rollback* `--hir-schema 1`) tiene
que poder seguir ejecutándose, así que `load_module` lo **normaliza** a la
forma del 2 (`normalize_schema_v1`, en `src/schema_v1.cpp`) y desde ahí la
VM, el MIR y las vistas tienen un solo camino. El pool sale en el mismo orden
que el del emisor (el tipo de cada nodo antes que el de sus hijos; en una
función, parámetros, retorno y cuerpo): no cambia lo que el programa
significa, pero hace que las vistas de un v1 coincidan con las de Python
(`test/backend/test_backend_cpp_schema_v1.py`). Un 1 que mezcla los dos
esquemas es un `.phir` mal formado, no "casi un v2", y se rechaza.

**2. Ningún nodo se salta en silencio.** El recorrido es un `switch` por cada
`oneof` **sin rama `default`**: añadir un caso al esquema rompe la compilación
(la exhaustividad verificable que promete `PROTOBUF_BRIDGE.md`; la
normalización del esquema 1 sigue la misma regla). Un mensaje que llega sin
caso puesto (un tag que el lector no conoce, que protobuf deja en los campos
desconocidos) se **anota con su posición** (`Unknown`) en vez de saltarse,
como `_error_unsupported` del emisor. `--verify` falla si queda alguno.

### El modelo de objetos: generado, sin protobuf

El lector trabaja sobre `include/hir/hir_modelo.hpp`, un modelo C++
**generado** desde `hir.proto` por `utils/gen_hir_cpp.py` (paquete
`utils/hir_cpp_gen/`) y guardado en el repositorio.

- La API es la de `protoc` (`has_x()`, `x()`, `x_size()`, `node_case()`): el
  resto del backend no cambió al quitar `libprotobuf`. Los campos que son
  palabras reservadas de C++ llevan `_` final (`sizeof_()`, `mutable_()`).
- Decodifica el formato de cable él mismo: varints, longitudes y campos
  desconocidos, que se saltan como manda protobuf.
- No es una tercera definición del esquema escrita a mano: el generador lee
  `hir.proto` con el mismo lector que el decodificador de Python
  (`compiler/hir/schema.py`), así que los dos lados entienden el mismo
  subconjunto de proto3. `test/unit/test_modelo_hir_cpp.py` regenera el modelo
  en memoria y falla si el guardado no es idéntico.
- El lector trabaja sobre esos mensajes directamente, sin un AST paralelo en
  C++, por la misma razón: sería otra definición del esquema que mantener.

**Por qué sin protobuf.** En Windows `libprotobuf` no se conseguía fácil, y
sin ella el backend quedaba sin construir y sus pruebas se omitían en
silencio. Los otros dos consumidores ya leían el formato con un decodificador
propio (Python con `compiler/hir/stubs.py`, el target web con
`web/src/hir/decode.ts`). Generarlo en vez de escribirlo a mano mantiene una
sola fuente, y guardarlo hace que construir el backend no necesite ni Python
ni `protoc`.

Cuando cambia `compiler/hir/proto/hir.proto` se regenera y se hace commit de
los dos juntos:

```bash
python utils/gen_hir_cpp.py            # regenera hir_modelo.hpp
python utils/gen_hir_cpp.py --check    # ¿está al día?
```

### Funciones como valores (`VM001`)

El tipo función (`fn(A) -> R`) se nombra por su número, `kFunctionTypeKind =
13`: en `hir.proto` se llama `FUNCTION_TYPE` (porque `FUNCTION` ya es de
`SymbolKind`), y el número es el contrato que viaja por el cable; el nombre,
no. Las vistas lo leen y lo escriben byte a byte como Python. Lo rechaza el
**lowering** al bajar cada función que lo usa, no la carga: las vistas tienen
que seguir leyendo el `.phir`, y un programa que importa una librería con una
función así sin usarla tiene que seguir corriendo (ver más abajo).

## Las vistas

`--pretty` y `--summary` (`hir/view.hpp`) son **byte-idénticas** a las de
Python:

```
--pretty   ==  python compiler/main.py <fuente> --emit-hir --hir-pretty
--summary  ==  python runtime/interpreter/main.py <archivo>.phir
```

No son adornos del CLI: son la única forma de demostrar que el lector C++
entendió lo mismo que los otros consumidores, y convierten
`test/backend/test_backend_cpp_*.py` en un **diferencial entre
consumidores**. La identidad byte a byte es una decisión: una vista
"parecida" no prueba nada. Si cambia el formato de `pretty.py`, `view.cpp`
cambia con él y la prueba lo dice el mismo día. De ahí detalles como:

- la alineación de `@ln:col` cuenta **puntos de código**, no bytes, porque
  Python alinea sobre `str` y un identificador con acentos desalinearía;
- un float se escribe como `repr(float)` de Python (la representación más
  corta que vuelve al mismo valor): aproximarlo rompe la identidad en el
  primer literal;
- el pool de tipos se resuelve a texto una vez (el mismo motivo por el que
  existe el pool en el artefacto);
- `write_pretty` escribe en *streaming*: el volcado de texto de protobuf de
  los programas grandes llegaba a 24 MB, y esa fue la razón de esta vista.

`format_type` escribe **todo** lo que participa de la identidad del tipo
(`error int`, `Vector<int>`): sin eso se perdía información en las dos
preguntas que más se hacen al depurar. La referencia es
`compiler/hir/pretty.format_type`. `type_key`, en cambio, es la identidad
**estructural** (espejo de `runtime/interpreter/hook/dispatch.type_key`): un
índice no puede depender de que dos tipos distintos nunca se escriban igual.

La vista muestra lo que el frontend decidió y el backend ejecuta sin volver a
decidirlo: el hook enlazado de cada operación, el `__free__` de un temporal
que nadie recibe, los drops que inserta el compilador al cerrar un bloque y
las `transfers` (sin verlas, los drops parecen incompletos). El sufijo `:tipo`
solo aparece donde aporta: en un literal es evidente; en una llamada o una
variable es lo que uno vino a buscar.

## La resolución

`hir/resolve.hpp` pasa de **leer** el HIR a **entenderlo**. Imprimir
`foo(2, 3)` no exige saber a qué `foo` se llama, si tiene cuerpo o si la
aridad cuadra, y eso es justo lo que el MIR necesita antes de bajar nada:

- cada **función** con sus **slots**: parámetros y locales en un solo espacio
  de índices, como WebAssembly; numerarlos aquí evita que cada backend
  invente su numeración;
- cada **sitio de llamada** con a qué se resuelve (`CallTarget`): una función,
  un prototipo del host (no es un fallo: es la frontera), un hook, un método
  por (dueño, nombre) (dos tipos pueden declarar `get`), un nativo de un
  primitivo (`len(s)`, `s[i]`: SEM006 prohíbe colgarle hooks), un
  constructor de variante, o `Unresolved`, que tiene su propia categoría para
  que un agujero del backend se vea;
- cada **destrucción** de bloque, con el hook ligado a su función: el
  frontend decidió dónde muere cada valor; aquí se comprueba que el
  destructor existe.

La identidad de un sitio es su nodo `Call`, no su posición: dentro de un
f-string todas las llamadas llevan la del f-string. `resolve` no falla: lo que
no entiende queda en `unresolved`, más útil que abortar en el primer nodo
raro. `write_resolved` (`--resolve`) permite comprobar a ojo, y en una
prueba, que el backend entendió lo mismo.

Las reglas de nombres son las del frontend y del intérprete, porque dos
consumidores que ligan nombres distintos ejecutan programas distintos:

- `bindings_of` toma la resolución de imports que **ya hizo** la Semántica
  (`ImportDirective.binding`/`unit`), no una que el backend re-decida.
  `#from io #import stdp` liga el submódulo `IO.stdp`.
- Un nombre punteado nombra la unidad por su alias **local** (`fe.evaluar`),
  que solo conoce la unidad que hizo el import; sin traducirlo acabaría en la
  `evaluar` del main, y un backend que confunde dos funciones genera llamadas
  al sitio equivocado. Un nombre pelado gana en su propia unidad; después, lo
  traído con `#from cosa #import doble`.
- Un método de `@impl` de nombre llano no entra en el índice por nombre: se
  despacha por (tipo, nombre) y pisaría a una `fn` homónima del módulo
  (`distancia(5)` ejecutaría el método con 5 como receptor).
- El orden es: todas las funciones, las ligaduras de cada unidad, los cuerpos
  y por último el índice de sitios, cuando los vectores ya no crecen.

## El MIR

Definido en `include/mir/mir.hpp` y bajado por `backend/src/mir/`.

| Pieza | Decisión |
|---|---|
| **Registros** | Virtuales e ilimitados: cada valor intermedio estrena el suyo. Asignarlos a registros de máquina es trabajo del JIT, y hacerlo aquí sería decidir dos veces. Registros y no pila porque un IR de registros hace explícito el flujo de datos (de dónde lee y dónde escribe cada instrucción), que es lo que necesitan el JIT y la verificación de préstamos; una pila lo esconde detrás del orden de evaluación. |
| **Locales** | No son registros: viven en el marco (`LoadLocal`/`StoreLocal`). Así un local puede tener dirección sin que cada valor intermedio la tenga. |
| **CFG** | Funciones hechas de bloques; cada bloque termina en exactamente un terminador (`Jump`, `Branch`, `Return`, `Throw`; `Unreachable` es un error del lowering). El `if`/`while` anidado del HIR pasa a ser un grafo, la única forma de hacer análisis de flujo y de dibujarlo. |
| **Sin SSA** | No hay nodos φ: un valor que llega por dos caminos (el resultado de un `and`) va a un local temporal, porque sin φ un registro solo puede definirse en uno. El análisis de la decisión está pendiente. |
| **Tipos** | Solo `I64`, `F64` y `Void`: el ancho de máquina es lo único que la ejecución necesita. `bool`, `char`, un `enum` sin payload, un handle y el índice de una cadena son `I64`; las distinciones del lenguaje ya las verificó el frontend. Las instrucciones son tipadas (`AddI`/`AddF`), y el ancho lo dan los operandos, no el resultado (`a < b` es bool). |
| **Agregados** | Un struct es un objeto en el montón y su valor es un **handle**: cabe en un registro y se copia como un entero. Sus campos se alcanzan por índice (`GetField`/`SetField`), que el frontend ya resolvió: los nombres no llegan aquí. Un bloque de `mem` se indexa con un índice **calculado** (`GetIndex`/`SetIndex`): eso es lo que lo separa de un struct. |
| **Cadenas** | Una `str` es el índice de su entrada en una tabla (`Program::strings`) internada por texto: cabe en un registro y no necesita memoria dinámica para pasarla, la misma decisión que el target web. La tabla crece al concatenar o interpolar. Comparar es comparar texto (`EqStr`): dos cadenas calculadas por caminos distintos tienen índices distintos. |
| **Excepciones** | Un `throw` es una **arista**: cada bloque dice a dónde va el control si algo lanza dentro (`handler`). Va en el bloque y no en la instrucción porque un `try` protege una región: el CFG sigue siendo dibujable y el JIT tiene una pregunta por bloque. Lo lanzado viaja con la etiqueta de su tipo (`Program::tags`), y el filtro del `catch` es una comparación de enteros (`throw_slot`/`tag_slot`) en vez de preguntar el tipo de un valor. |
| **Propiedad** | `move`/`free` dejan su huella (`MarkMoved`) y `&x` la suya (`Borrow`) aunque no calculen nada: sin ellas la verificación tendría que adivinar la transferencia mirando escrituras de banderas. Lo que inserta el lowering va marcado `synthetic`: la verificación no lo mira, porque un destructor lee un valor que puede estar movido y de eso responde su bandera. |
| **Memoria cruda** | Reservar y liberar bloques **no** son instrucciones: son prototipos del host (`__reserve__`, `__copy__`, `__release__`, `__take__`, `__move__` de `stdlib/mem`), como `__write__`. Meterlas en el MIR obligaría a cada consumidor a implementar el asignador, que es lo que el patrón prototipo + intrínseco evita. Un bloque de `byte` es compacto (un byte por celda, `imm = 1`) y es el `uint8_t*` que ve un `#extern cpp`. |
| **Nativos** | Las operaciones de un primitivo (`LenStr`, `IndexStr`, `ConcatStr`, `Hash`) son instrucciones: no son hooks (SEM006) ni prototipos. Las conversiones llevan el par origen → destino en la instrucción, porque en una máquina no es la misma operación en los dos sentidos. `NarrowI`/`NarrowF` son el cuerpo de los `__cast__` prototipo de `dt_variables`: el ancho fijo no se puede escribir en suriaX. |
| **Texto** | `ToStr` escribe un valor según su modo (los 3 bits bajos: 0 int/byte, 1 float, 2 bool, 3 char, 4 cadena, 5 enum suma, 6 enum sin payload, 7 struct; el bit 3 dice si puede ser null; lo de arriba, la tabla de nombres del enum). `Formatear` hace lo mismo con el formato de un f-string ya partido (`Program::formatos`): el algoritmo del intérprete, no el `printf` de C. |
| **Genéricos** | Se **monomorfizan** (`Instances`), como en C++ y Rust: cada función genérica se baja una vez por juego de tipos concretos. `T` se deduce unificando la firma con los tipos que el HIR anota en argumentos y resultado (`vec.dynamic<C>(4)` devuelve `Vector<C>`, luego `T = C`). Es lo que deja saber al compilar si un `T` es un objeto que hay que copiar y liberar; con una sola versión para todo `T` no se podía liberar lo que un `Vector<Punto>` guardaba. Si un parámetro no se deduce se baja la base sin copiar ni liberar `T`, y hay un tope contra la recursión polimórfica (`f<T>` que llama a `f<Caja<T>>`). |
| **Lo que no baja** | Se anota con su posición (`Program::unsupported`) y la función queda **sin cuerpo** en vez de a medias: un cuerpo incompleto ejecutaría otro programa. La lista vacía es la prueba de que el MIR cubre el programa. |
| **Nombres** | `Function::slot_names` y `Global::unit` existen para los diagnósticos y para leer el MIR: "el slot 3" no le sirve a nadie, y dos librerías pueden tener una global con el mismo nombre. Los slots que inventa el lowering van entre `<>`. |

### Lo que el MIR rechaza todavía

Lo que añadió la 0.4.1 y el MIR no baja se rechaza al bajar, con su posición
y su código (`mir/diagnostics.hpp`); la lista y las diferencias de
comportamiento con el intérprete están en `c_errorstfix.md`, sección 1.

- **VM001**, funciones como valores. En el programa se rechaza cada función
  que recibe, devuelve o guarda una, y cada expresión que la produce
  (`suri --run compiler` lo ejecuta en el intérprete). En una **librería** no
  se puede rechazar al cargar: `array.vector` declara
  `sort_by(fn(T ptr, T ptr) -> int cmp)` y todo programa con un `Vector` la
  importa. Esa función se baja a un cuerpo con los mismos parámetros y una
  instrucción que falla con VM001 al **ejecutarla**; quien la llame desde el
  programa ya se rechazó porque le pasa un valor función.
- **VM002**, desenvolver un `T?` (`case v`, `??`, una variante sobre `E?`) y
  los enums genéricos: leído sin su campo `binds`, `case v` compararía con un
  slot sin valor y no entraría nunca, en silencio; el payload `T` se bajaría
  con el ancho de un entero.
- **VM003**, una llamada que despacha una cota (`print(x)` con `T: Print`):
  su destino depende de la instancia.
- **VM004**, las lambdas: además del valor función falta la captura del marco
  donde se escribió (va antes que VM001).
- **VM005**, `print` de un primitivo: la VM solo escribe por `__write__` de
  `io`, que el programa puede no importar.

## El lowering HIR → MIR

`backend/src/mir/` baja una función por instancia de la clase `Lowering`
(`lowering.hpp`). Es una clase porque el recorrido lleva estado (el bloque en
curso, el siguiente registro, los bucles, ámbitos y `try` abiertos) que
pasar por parámetro sería escribirlo en cada método. Cada `.cpp` baja una
familia de construcciones; `lower.cpp` es la entrada `lower()` y
`printer.cpp` la vista `write_mir()`.

`lower()` recoge antes de bajar ningún cuerpo las globales de toda la imagen
(una función puede leer una de más abajo o de otra unidad) y los campos a los
que se les toma la dirección (cambian la forma de su struct). Las sentencias
de nivel de módulo se acumulan en una función sintética que la VM corre antes
de la entrada, librerías primero y el main al final, como el intérprete (una
global puede depender de otra de otra unidad); se cierra una sola vez al
final, porque cerrarla por unidad dejaría las globales siguientes detrás de un
`return`. El pool de tipos es siempre el de la unidad de la función: un
`type_id` no significa lo mismo en dos unidades, y el pool equivocado daría un
MIR con los tipos cambiados.

Lo que el lowering no vuelve a decidir: a qué llama cada llamada (lo decidió
`resolve`, que existe antes que el MIR justamente por eso), ni dónde muere
cada valor (lo anotó el frontend). Lo que sí decide:

- **Slots por declaración.** Una local es visible desde su declaración y
  cada declaración tiene su slot: dos `var` homónimas en ámbitos distintos
  (un `str nombre` en un `if` y un `Token nombre` después) no comparten el
  primero. Las banderas se crean con el resto de los slots, porque un slot
  nacido a mitad del lowering invalidaría los índices ya emitidos.
- **Sin inicializador** se emite el cero explícito (un `T?`, null): un marco
  no garantiza nada y un `var` en un bucle se declara en cada vuelta.
- **Un cuerpo que se acaba sin `return`** en una función que devuelve algo es
  RT017 al llegar ahí, como el intérprete; si el camino no se recorre nunca,
  no cuesta nada.
- **`match`** es una cadena de comparaciones, no una tabla de saltos: una
  `br_table` es densa (una entrada por valor entre el mínimo y el máximo) y
  `OK = 200, ROTO = 500` generaría trescientas entradas para dos casos. El
  sujeto se evalúa una vez. No se inserta un `default`: la exhaustividad la
  comprueba la Semántica (SEM030).
- **`and`/`or`** cortocircuitan: son una rama, no una instrucción. Aquí se ve
  por qué paga el CFG explícito.
- **Coma flotante** se decide por el tipo estático que anota el HIR, no por
  la forma del nodo (`1 + x` con `x` float suma floats). Un identificador no
  lleva `type_id` (el emisor solo anota las expresiones derivadas): su tipo
  es el declarado al abrir el slot.
- **Conversiones.** Con un nominal en el par manda la tabla de conversiones
  de la imagen, como el intérprete: un enum sin payload ya es el entero; un
  `__cast__` con cuerpo es una llamada; uno prototipo lo pone la máquina
  (ancho fijo) o no hace nada. Sin la tabla, `cast<dt.int8>(300)` daba 300 en
  vez de 44. El `__cast__` se busca por su firma: un paquete que re-exporta
  (`d_types`) lleva copias de los símbolos de su submódulo.
- **Hooks.** El símbolo da el nombre y el tipo dueño la unidad: dos tipos
  pueden declarar su `__free__`. El `type_id` del dueño se lee en el pool de
  la unidad que **declara** el hook (leído en el propio, `sizeof(dt.int8)`
  caía en el de `int16`). En una instancia, `x == y` con `T` un struct con
  `__eq__` llama a ese `__eq__`; sin hook, `==` es identidad de handles.
- **Enums.** Uno de variantes unidad **es** un entero (por eso
  `cast<int>(e)` funciona); uno con payload es un objeto con la etiqueta en
  el campo 0, también para sus variantes sin payload, porque el `match` lee
  siempre el campo 0. Mezclarlos haría pagar una asignación de montón al enum
  más simple del lenguaje.
- **Rutas a otra unidad** (`tk.TType.PLUS`, `constants.PI`) se resuelven por
  el alias del import de esta unidad, no por el nombre suelto: buscar una
  global por su nombre confundía dos homónimas de dos librerías. La identidad
  de un tipo la pone el `#export` de su archivo, sin el paquete, así que un
  alias se compara por su último tramo (`array.vector` nombra `vector`).
- **Una llamada se identifica por posición dentro de su archivo**: sin
  filtrar por unidad, `__write__(s)` en `stdp.libsrx:30:5` se confundía con
  un `stdp.println` del programa en la misma línea y columna, y `println` se
  llamaba a sí mismo hasta reventar la pila.

### `finally`

En un grafo sin subrutinas, el bloque `finally` se **emite copiado en cada
salida** del `try`: al final del `try` y de cada `catch`, en cada
`return`/`break`/`continue` que lo atraviesa y en el camino de la excepción
que sigue de largo. Cada copia lleva el manejador que le toca: en una salida
normal, el de afuera (lo que lance el `finally` sube); con una excepción en
vuelo, uno que termina el programa con RT022, porque no hay `catch` que pueda
recibir dos. Las copias no pueden compartir los slots de las variables del
`finally` (cada declaración del HIR tiene uno): cada copia recibe slots
nuevos y los originales se consumen sin emitir nada. La excepción en vuelo se
guarda aparte, porque un `try` dentro del `finally` pisaría el aterrizaje.

`catch (e) { ...; throw e; }` relanza con la etiqueta con la que llegó (como
`raise` en Python): con la del tipo desconocido, un `catch (T x)` de más
arriba no lo reconocería. El binding de un `catch` vive solo en su rama: si
tapa un nombre de afuera, ese nombre vuelve. Una excepción que ninguna rama
sabe manejar sigue propagándose: es lo que hace útil filtrar por tipo.

## Memoria: cada objeto muere con su dueño

La VM no tiene recolector de objetos: el MIR le dice cuándo muere cada uno.

- **Formas.** `Program::layouts` (calculado por `Shapes`, uno para todo el
  programa) dice qué campos de los objetos de cada tipo concreto son
  **propios**: un struct por valor, un enum con payload, o un bloque de `mem`
  guardado en un campo (el almacenamiento de un `Vector` es del `Vector`,
  como el buffer de un `std::vector`). Un puntero es un préstamo, una cadena
  se recoge aparte y un parámetro de tipo sin sustituir no se trata como
  propio. `Copy` y `Free` son profundos según la forma.
- **Dueños.**
  - **Un slot propio** (local, parámetro, binding de `catch`) tiene una
    **bandera de vivo**. La lista de drops es estática pero el drop no es
    incondicional: un valor movido o liberado ya no se destruye. El
    intérprete lo sabe porque su celda lleva el estado; aquí es un slot 0/1
    que se enciende al inicializar y se apaga al mover o liberar, como lo
    resuelve cualquier IR de registros (la alternativa, etiquetar cada valor
    en ejecución, respondería algo que el flujo ya decide). Al cerrar su
    ámbito, o salir por `return`, `break` o una excepción, se libera si
    sigue vivo; cada arista que abandona el ámbito pasa por sus destructores,
    porque un drop que solo corriera al caer por el final sería una fuga con
    un `return` temprano. Un parámetro por valor es dueño desde que empieza
    el cuerpo: su bandera nace encendida.
  - **`move`** no mueve nada en ejecución: apaga la bandera. La lectura
    ilegal posterior la rechaza el frontend. `free p` llama al destructor
    ahora; `free &x` libera lo de `x` y deja a `x` liberado (RT003 al
    usarlo). `return t` de un local propio cede su propiedad al llamador
    (`transfers`): si no, `t` moriría aquí y el llamador recibiría un valor
    destruido.
  - **Un objeto recién hecho** que nadie toma (`f().x`, `crear();`) muere al
    terminar su expresión completa: la sentencia, la condición de un
    `if`/`while` (en cada vuelta) o el lado derecho de un `and`/`or`.
  - **Asignar a un lugar** libera lo que había; si el frontend lo pide
    (`Assignment.drops_old`), lo destruye por su tipo.
  - **`catch (e)` sin tipo** se destruye según la etiqueta con la que llegó:
    un `throw 7` no es un objeto.
  - **Un campo cedido** (`move c.dentro`) queda en -1 (ningún handle vale
    -1) y su destrucción lo salta; si no, destruir `c` se llevaba lo cedido
    antes de que el nuevo dueño lo usara.
- **Semántica de valor.** Un struct es un valor: guardarlo en otro dueño
  (ligar, asignar, pasar por valor, meterlo en un campo, devolver un campo)
  lo **copia**, profundo en sus objetos propios (la regla `copy_on_bind` del
  intérprete). Solo se copia lo que sale de un **lugar** (una variable, un
  campo, una celda); un valor recién hecho (`C{...}`, `f()`, `move x`) se
  entrega tal cual.
- **Destruir por tipo (`Destruir`, el *drop glue*).** Lo que el frontend no
  puede aplanar en su lista de drops (un `T`, un `catch (e)` sin tipo, el
  valor viejo de una asignación, las celdas de un bloque) lo destruye la VM
  por la forma: si el tipo declara `__free__` (la instancia para su tipo
  concreto), corre ese y se hace cargo de sus campos; si no, sus campos
  propios y sus bloques, del último al primero; un bloque, sus celdas no
  vacías. Es la regla con la que el frontend aplana los drops de un tipo que
  conoce y la de `_destruir_por_tipo` del intérprete. Soltar un bloque
  (`__release__`) también destruye lo que tiene; `__take__` y `__move__`
  dejan celdas vacías (0) para sacar sin destruir.
- **Celdas.** Un escalar que tiene que vivir en el montón es un objeto de un
  campo: el de un local, parámetro o global al que se le toma la dirección
  (`&n`: el slot guarda el handle, leer `n` lee la celda, `p[0]` la lee por
  el puntero) y el valor de un `int?`, `float?`, `bool?` o `char?` (un
  `T?` de algo que ya es handle cabe en el registro con `-1` como null, pero
  `-1` es un entero válido). Un escalar que entra donde se espera un `T?` se
  **encaja**, y `==` compara lo que guardan (`EqCaja`): comparar handles
  diría "distintos" a dos celdas con el mismo número. `&p.x` sobre un campo
  escalar marca, para todo el programa y antes de bajar nada, que ese campo
  guarda una celda en todas las instancias de su struct. `&b[i]` de un
  elemento objeto es su handle (el préstamo de `Vector.at`); el de un escalar
  necesitaría un puntero interior y es RT011 en los dos motores.
- **Temporales y excepciones.** Un temporal vive en un registro y el
  desenrollado solo libera slots. Si algo que puede lanzar (una llamada, una
  división, un índice, un desplazamiento) se emite mientras un temporal
  espera dueño (`usa(C{...}, falla())`), el temporal pasa a un slot con
  bandera (`save_fresh`), escrito **donde nació**: entre el nacimiento y el
  punto que lo descubre puede haber ramas (un `match` sobre el temporal, el
  lado derecho de un `and`), y guardarlo en una sola dejaba la bandera apagada
  en las demás. Lo libera el `catch` de un `try` que ya estaba abierto cuando
  nació, o la limpieza de la función; sin nada que lance en medio no cuesta
  nada. Los argumentos por valor se consumen todos juntos justo antes de la
  llamada, y un `move x` pasado como argumento es un temporal hasta entonces.
  Un temporal que el camino de una excepción suelta se destruye por su tipo:
  nunca llegó a su dueño. Los campos de un literal se calculan antes de
  reservar el objeto: si uno lanza mueren los ya calculados, no un objeto a
  medias (correrle su `__free__` sería destruir algo que nunca existió; C++
  tampoco lo hace).
- **El desenrollado** (`function_cleanup`): una excepción que sale de la
  función destruye lo que la función deja vivo, como el intérprete (cuyos
  bloques destruyen en un `finally`). Sin él, la VM saltaba al `catch` del
  llamador con los locales sin destruir: el orden de salida difería y, si
  nadie atrapaba, no se destruían nunca. Es un bloque por función; todo
  bloque fuera de un `try` manda ahí sus excepciones.
- **Globales.** Una global dueña de un objeto se libera cuando `main` vuelve,
  de la última a la primera, sin su `__free__` (la diferencia con el
  intérprete está en `c_errorstfix.md`, sección 1).
- **Handles con generación.** Ver "El montón".
- **Cadenas.** No tienen un dueño: se **barren** (ver "Las cadenas").
- **Verificarlo.** `--run --memoria` dice cuántos objetos y cadenas quedaron
  vivos al terminar y de qué tipo (`vivos_por_tipo` dice dónde está una
  fuga). El diferencial exige cero en todo programa que termina normalmente,
  y la CI lo corre bajo ASan y UBSan.

## La verificación de propiedad

`mir/verify.hpp` es un análisis de flujo hacia adelante con un retículo por
slot: `NoInicializado → Vivo → Movido`, y `QuizaMovido` como la unión de los
dos. Unir dos caminos toma el peor: si por uno llega vivo y por otro movido,
leerlo es un error, porque el programa no sabe por cuál vino; es la única
respuesta honesta sin ejecutar. Termina porque el retículo tiene altura 3 y
el estado de un slot solo sube.

Está en esta etapa y no antes por el CFG: "¿este valor ya se transfirió
cuando se lee?" es una pregunta sobre **caminos**, y el HIR tiene árboles.
Sobre un árbol solo se contesta "hay un `move` en algún sitio"; sobre el
grafo, "por todos los caminos que llegan aquí el valor ya no es suyo". Es la
pieza entre el frontend (que rechaza lo que se ve en una sentencia) y el
intérprete (que caza en ejecución lo que se le escapa, RT001): un error de
propiedad no debería depender de que la rama que lo contiene se ejecute.

- La arista de excepción cuenta: sin ella el pad de un `try` sería código
  muerto y no se verificaría nada dentro.
- Reasignar revive: `x = otro` después de `move x` vuelve a hacerlo suyo
  (prohibirlo sería prohibir reutilizar una variable).
- Las instrucciones `synthetic` no se verifican: sería pedirle cuentas al
  destructor por destruir.
- `Finding::certain` distingue "pasa siempre" de "pasa por algún camino":
  las dos son errores, pero cambia cómo se lee el mensaje.

**Límite:** los préstamos se siguen dentro de un bloque; prestar en una rama
y transferir en otra no se cruza. Hacerlo pide llevar el conjunto de
préstamos vivos por el mismo punto fijo que el estado de los slots, que es la
extensión natural de este análisis. La propiedad sí cruza el grafo entero.

## La VM

`mir/vm.hpp` es un intérprete de **registros** del MIR, porque el MIR lo es.
Cada marco lleva sus slots y sus registros en dos vectores planos (los
índices son densos, la misma propiedad por la que el MIR numera registros), y
ejecutar es recorrer bloques hasta un `Return`. La VM es el requisito del
JIT, no su sustituto: un JIT compila lo que la VM ya sabe ejecutar, necesita
el mismo modelo de marco y la misma semántica, y algo con qué comparar sus
resultados; tenerla correcta primero hace que el JIT sea una optimización y
no un segundo lenguaje.

### Misma semántica que el intérprete

Es una obligación, no una coincidencia, y la comprueba
`test/backend/test_vm_diferencial_*.py` programa por programa (la serie de
excepciones, los programas de prueba, el proyecto de varios archivos, el
lexer y el parser del bootstrap): la misma salida, el mismo código de salida
y los mismos códigos de error. Un backend que discrepe ejecuta otro programa.

- Los enteros son de 64 bits y **envuelven**: la cuenta se hace sin signo,
  donde envolver está definido (con signo, el compilador podría optimizar
  asumiendo que no desborda). `INT_MIN / -1` también envuelve.
- La división entera trunca hacia cero (como C e `i64.div_s`), y el resto
  cumple `(a/b)*b + a%b == a`. Dividir por cero entre enteros es un error;
  entre flotantes da el infinito de IEEE-754; el resto de flotantes es
  `fmod`.
- `cast` de float a entero **satura** en vez de desbordar (convertir un NaN
  con `static_cast` es comportamiento indefinido), como el target web
  (`i64.trunc_sat_f64_s`). Los anchos fijos se calculan a mano: `int8` toma
  los bits bajos en complemento a dos (`cast<int8>(300)` es 44), binary32
  desborda a infinito explícitamente y binary16 redondea al par como
  `struct.pack("e")`, porque C++20 no trae `std::float16_t`.
- Un float se escribe como `str(x)` de Python (los menos dígitos que
  reproducen el valor, notación científica fuera de `[1e-4, 1e16)`, siempre
  con parte decimal). El texto de un valor (`format_value`), los formatos
  (`_con_formato`) y `hash` (`_hash`, del que depende el orden de un
  diccionario) son los del intérprete, porque es lo que acaba en la salida y
  el diferencial compara salidas.
- `len(s)` y `s[i]` cuentan **puntos de código**, no bytes, como el
  intérprete. Las cadenas se ordenan por bytes UTF-8 sin signo, que es el
  orden de los puntos de código (lo mismo que Python).
- Las llamadas al host de `sistema` y `text` siguen el contrato de
  `runtime/interpreter/intrinsics/` letra por letra, porque un programa no
  puede notar en qué motor corre: UTF-8 sin traducir fines de línea, mensajes
  de error canónicos y carpetas ordenadas por nombre. `stdlib/sistema/rutas`
  implementa los algoritmos de `ntpath`/`posixpath` (`mir/rutas.hpp`): el
  compilador de Python escribe sus rutas con `os.path`, y el compilador
  escrito en suriaX, que corre en esta VM, tiene que producir exactamente las
  mismas cadenas. Una ruta de suriaX se convierte desde UTF-8: en Windows un
  `std::string` se leería en la página de códigos del sistema.
- Una excepción que nadie atrapa sale con 70, el código del intérprete; el
  valor de `main` se devuelve entero (POSIX se queda con 8 bits y Windows con
  32, igual que el proceso del intérprete).

### Valores, marcos y excepciones

`Value` es una unión sin etiqueta: el MIR es tipado y cada instrucción sabe
qué mitad mirar; etiquetarlo costaría una comprobación por operación para
algo que se sabe al compilar. Un `throw` no es `!ok` en `RunStatus`: es
control de flujo, y solo es un fallo si nadie lo atrapa. Una excepción del
runtime (EXCxxx) es el mismo objeto que construye el intérprete
(`excepciones.<tipo>{mensaje, linea, columna}`) y viaja con la etiqueta de su
tipo, así que un `catch (exc.DivisionPorCero e)` la atrapa con la maquinaria
de siempre. Un destructor que lanza termina el programa (RT021): si subiera
durante un desenrollado habría dos excepciones en vuelo, la regla de C++ y
del intérprete.

El byte de estado por slot (vivo, movido, liberado: el `CellState` del
intérprete) da RT001/RT002/RT003 como el intérprete, y solo lo pagan las
funciones que mueven o liberan algún local (`vigila_estado`).

### El montón

Un objeto (`HeapObject`) son los campos de un struct o las celdas de un
bloque, por índice. Su handle lleva el índice en los bits 0..31 y la
**generación** en los bits 32..62. Liberar un objeto devuelve su hueco a una
lista y sube su generación: el hueco se reutiliza sin que un handle viejo lo
alcance, y el acceso por el handle viejo es RT003 (uso después de liberar), no
una lectura del objeto de otro. La generación empieza en 1, así que ningún
handle vale 0 (una celda sin usar) ni -1 (un campo cedido, un null), y un
entero pequeño nunca parece un handle. No hay recolector: cada objeto tiene
un dueño y la VM solo cumple lo que el MIR le dice (`Free`, `Copy`,
`Destruir`). Liberar y destruir son iterativos, con una pila propia: una
lista enlazada larga no agota la pila de C++. Un bloque de `byte` guarda sus
celdas una por byte, así un archivo de 1 MB ocupa 1 MB.

### Las cadenas

Una cadena no tiene un solo dueño (`var str b = a` comparte el índice y la
tabla deduplica por texto, para no crecer sin freno en un bucle que construye
siempre lo mismo), así que no muere con nadie: se **barre**. El barrido es
conservador (todo valor de los marcos, las globales y los campos de los
objetos vivos que pueda ser un índice la mantiene viva; un entero que
coincide por casualidad solo la retiene un rato más, nunca libera una en
uso), corre en un punto seguro (el inicio de un bloque, cuando ninguna
instrucción tiene una cadena a medias) y está amortizado: se hace cuando se
crearon tantas cadenas como hay vivas (o 4096). Las constantes del programa no
se recogen.

- La tabla viva es un `deque`: crecer no mueve las cadenas, así que las
  claves del índice por texto (vistas sobre ellas) siguen válidas. La búsqueda
  es por hash; una búsqueda lineal hacía que cada `+` o f-string costara
  O(cadenas vivas) y un lexer que arma lexemas se volvía cuadrático.
- Los puntos de código de una cadena se decodifican una vez y se guardan
  (una ASCII no guarda nada: su byte i es su carácter i): decodificarla en
  cada `s[i]` volvía cuadrático a un lexer que recorre su fuente.

### Límites

- **Pasos** (`--pasos`, por defecto 100 millones): un programa que no
  termina no puede colgar a quien lo ejecuta.
- **Memoria del programa** (`--memoria-max`, sin límite por defecto): cuenta
  lo que el programa crea (campos de 8 bytes, bloques de `byte`, el texto de
  las cadenas nuevas), no la memoria del proceso, así que es el mismo en todos
  los sistemas. Sirve en máquinas con poca memoria: cortar con un error que
  dice dónde en vez de que el sistema mate el proceso. Pasarse se detecta al
  terminar la instrucción y, antes de fallar, se recogen las cadenas que nadie
  usa: un programa correcto no debe fallar por basura que el barrido todavía
  no pasó a buscar.
- **Profundidad** (4096 marcos, `kMaxDepth`): una recursión sin caso base da
  RT019 con posición en vez de agotar la pila del proceso. Como cada llamada
  de suriaX es una llamada de C++, `suriax-hir` se enlaza con una pila de
  16 MB: con el MB por defecto de Windows el proceso moría (`0xC00000FD`) a
  unos 790 niveles.

### Rendimiento: la VM como una unidad de traducción

La VM está partida por responsabilidad (un `.cpp` por familia), pero se
**compila** como una sola unidad de traducción (un grupo unity de CMake, en
`cmake/Backend.cmake`). Por separado, el bucle de despacho no ve las
funciones que llama desde sus ramas (excepciones, montón, formatos) y la VM
pierde entre un 4 y un 6 % (un `while` aritmético y `fib` recursivo, 30
corridas alternadas, ruido de ±1 %). En grupo, `fib` vuelve a su velocidad y
el `while` queda a +3 %, sin causa atribuida. Un error de compilación sigue
nombrando al archivo real. Por lo mismo, los métodos pequeños que usa el
despacho se quedan inline en `machine.hpp` y la aritmética en `numeric.hpp`.
El lowering no es la ruta caliente y compila archivo por archivo.

## `#extern cpp`

El lexer captura el bloque **crudo** (`RAW_BLOCK`), la Semántica no lo mira
y el HIR lo transporta intacto. `collect_extern` recoge los bloques de
**todas** las unidades (una librería también puede traer C++), en el orden en
que el intérprete las inicializa, para que dos backends no discrepen sobre qué
definición vio antes el compilador de C++. `--emit-cpp` los escribe como una
unidad de traducción:

```cpp
// Generado por suriaX: los bloques '#extern cpp' del programa.
// unidad '<principal>'
#line 84 "programa.srcx"
int ayuda_nativa() { return 1; }
```

El `#line` hace que los errores del compilador de C++ apunten al `.srcx` del
usuario, con su línea, en vez de a un archivo generado que nadie escribió.
Un target que no sea `cpp` se rechaza con su unidad y su posición.

`--run` lo **construye y lo liga** (`mir/externo.hpp`) con el contrato del
intérprete (`runtime/extern_cpp/`): la misma tabla de tipos, el mismo
compilador (`$CXX`, `g++` o `clang++`), las mismas banderas (las de
`requires(...)` de los bloques y después `SURIAX_CPP_FLAGS`: la última
palabra la tiene quien compila) y la misma regla de caché. La biblioteca queda
junto al `.phir` (`extern/extern_cpp_vm.*`); con `--extern <biblioteca>` se
carga una ya construida. El compilador y las banderas van en la cabecera de la
unidad de traducción: cambiarlos cambia el archivo y la caché se invalida
sola. La configuración de `.suriaX_config.yaml` la lee el driver de Python;
aquí manda el entorno. Un fallo al construir se avisa y no detiene, como en el
intérprete: si de verdad falta una primitiva, la llamada lo dice con su
posición.

Dos cosas cambian respecto del intérprete, las dos a favor:

- **Sin libffi ni ctypes.** Un valor de la VM ya es de máquina (un entero de
  64 bits o un double), así que basta una llamada tipada. Cada parámetro es
  entero o double y hay hasta 6 (`kMaxParamsExterno`), así que hay 127 firmas
  por tipo de retorno, generadas al compilar con una plantilla: lo que hace
  libffi, reducido a lo que la frontera admite. Llamar por un puntero a
  función de otro tipo no está definido por el estándar; lo hace correcto la
  ABI: hasta 6 parámetros van en registros en System V y AArch64 y en ranuras
  de 8 bytes en Windows, y un `bool` o un `uint32_t` viajan en el mismo
  registro que un entero de 64 bits. El retorno sí se lee con su tipo (de un
  `bool` solo vale el byte bajo).
- **La memoria no se copia.** Una celda mide 8 bytes, así que un bloque de
  `int` **es** un `int64_t[]` y uno de `byte` un `uint8_t*`: C++ recibe el
  puntero a las celdas y escribe en ellas. El intérprete copia de ida y vuelta
  porque sus celdas son objetos de Python.

Con un toolchain de ABI de MSVC (el `clang++` de Windows) una DLL no exporta
nada que no se marque: se compila primero el objeto, se lee su tabla de
símbolos COFF (`definidos_coff`, la misma lectura que el intérprete) y se
exportan los prototipos que de verdad define (`/EXPORT` de uno que no existe
rompe el enlazado). Un `clang` de Windows produce 32 bits si nadie dice otra
cosa, así que el objetivo se fija explícitamente.

## Dónde está cada cosa

El lowering y la VM están partidos por responsabilidad, como LLVM: el nombre
del archivo dice qué falló y dónde se cambia. Cada carpeta tiene un header
interno (no se instala ni lo ve otro componente) donde la clase grande
declara sus métodos, y cada `.cpp` define una familia.

| Pieza | Archivo |
|---|---|
| Lector, `Unit`, `Image` | `include/hir/loader.hpp`, `src/loader.cpp`, `src/schema_v1.cpp` |
| Vistas y `#extern cpp` | `include/hir/view.hpp`, `src/view.cpp` |
| Resolución | `include/hir/resolve.hpp`, `src/resolve.cpp` |
| MIR | `include/mir/mir.hpp`, `src/mir/` |
| Verificación | `include/mir/verify.hpp`, `src/verify.cpp` |
| VM | `include/mir/vm.hpp`, `src/vm/` |
| `#extern cpp` en la VM | `include/mir/externo.hpp`, `src/externo.cpp` |
| Rutas de `sistema` | `include/mir/rutas.hpp`, `src/rutas.cpp` |
| CLI | `tools/hir_tool.cpp` (`suriax-hir`) |

| `src/mir/` (HIR → MIR) | Qué baja |
|---|---|
| `lowering.hpp` | La clase `Lowering` |
| `function.cpp`, `blocks.cpp` | La función entera, el desenrollado, la inicialización del módulo; un bloque |
| `statements.cpp`, `match.cpp`, `exceptions.cpp` | Sentencias; `match`; `try`/`catch`/`finally` y `throw` |
| `expressions.cpp`, `assignment.cpp`, `names.cpp`, `calls.cpp` | Expresiones y operadores; asignación; identificadores; llamadas |
| `aggregates.cpp`, `enums.cpp`, `indexing.cpp`, `strings.cpp`, `builtins.cpp` | Structs, enums, índices, texto y formatos, intrínsecos |
| `conversions.cpp`, `function_values.cpp`, `hooks.cpp`, `type_queries.cpp` | `cast`, funciones como valores (VM001), hooks, el tipo de una expresión |
| `drops.cpp`, `cells.cpp`, `temporaries.cpp`, `value_semantics.cpp` | Destrucciones, celdas, temporales y semántica de valor |
| `program_tables.cpp` | Cadenas internadas, funciones del host, globales y unidades |
| `types.hpp`, `shapes.hpp`, `instances.hpp`, `abi.hpp`, `diagnostics.hpp` | Consultas de tipos, formas, monomorfización, ABI de `#extern cpp`, mensajes de rechazo |
| `lower.cpp`, `printer.cpp` | La entrada `lower()` y la vista `write_mir()` |

| `src/vm/` (ejecuta el MIR) | Qué hace |
|---|---|
| `machine.hpp` | La clase `Machine`, con los métodos pequeños del despacho inline |
| `execution.cpp`, `dispatch.cpp` | Llamadas y el recorrido de bloques; el despacho de una instrucción |
| `exceptions.cpp`, `heap.cpp`, `memory_blocks.cpp`, `string_pool.cpp` | Excepciones del runtime; el montón; los bloques de `mem`; el barrido de cadenas |
| `formatting.cpp` | El texto de un valor (`print`, formatos, `hash`) |
| `host.cpp`, `host_text.cpp`, `host_system.cpp` | Llamadas al host y a C++; las de `text`; las de `sistema` |
| `frame.hpp`, `numeric.hpp`, `text.hpp`, `heap.hpp` | El marco, la aritmética, los puntos de código y el objeto del montón |
| `run.cpp` | La entrada `run()` |

## Construir (CMake)

El compilador (frontend, intérprete, target web) es Python y TypeScript y no
necesita CMake. CMake construye dos cosas opcionales:

| Objetivo | Qué es |
|---|---|
| `suriax-hir` | El ejecutable del backend C++ |
| `suriax_hir` | La librería estática con todo el backend (la enlaza el CLI) |
| `suriax-native` | Los módulos de Python en C++ (pybind11) de `runtime/*/` |
| `suriax-test` | Compila lo anterior y corre `test/main.py` |

### Compilar

```bash
cmake -S . -B build -DSURIAX_BUILD_NATIVE=OFF
cmake --build build --target suriax-hir
python test/main.py backend                       # busca build/bin/suriax-hir
SURIAX_HIR_BIN=/otra/ruta/suriax-hir python test/main.py backend
```

El backend solo necesita CMake 3.20+ y un compilador de C++20 (GCC 10+,
Clang 12+, Apple Clang 13+ o MSVC). `SURIAX_BUILD_NATIVE=OFF` apaga los
módulos de Python, que necesitan Python con pybind11; sin esa opción CMake
los busca y, si no están, lo dice y sigue.

En **Windows** la combinación que funciona es MSVC + Ninja desde un entorno
de Visual Studio (`vcvars64.bat` o la *Developer PowerShell*):

```bat
call "C:\Program Files\Microsoft Visual Studio\<versión>\Community\VC\Auxiliary\Build\vcvars64.bat"
cmake -S . -B build -G Ninja -DCMAKE_CXX_COMPILER=cl -DCMAKE_BUILD_TYPE=Release -DSURIAX_BUILD_NATIVE=OFF
cmake --build build --target suriax-hir
```

Trampas conocidas:

- Un `clang++` suelto en el `PATH` apunta por defecto a 32 bits y enlaza con
  el primer `link.exe` que encuentre, que puede ser el de Git. Usar `cl` desde
  `vcvars64`, o pasar `--target=x86_64-pc-windows-msvc`.
- La pila: un binario nuevo que ejecute código de suriaX necesita la misma
  opción que `suriax-hir` (`/STACK:16777216` en MSVC y en Clang con el ABI de
  MSVC, `-Wl,--stack,16777216` en MinGW).
- Crear un enlace simbólico exige un privilegio que un usuario normal no
  tiene (WinError 1314): las pruebas copian cuando no pueden enlazar.
- El código de salida de un proceso es de 32 bits en Windows y de 8 en POSIX.

| Opción | Por defecto | Qué hace |
|---|---|---|
| `SURIAX_BUILD_BACKEND` | `ON` | Construye el backend C++ |
| `SURIAX_BUILD_NATIVE` | `ON` | Construye los módulos de Python de `runtime/*/` |
| `SURIAX_SANITIZE` | — | `address`, `undefined` o `address;undefined` |
| `SURIAX_SANITIZE_TRAP` | `OFF` | UBSan sin su runtime (detiene sin decir la regla) |
| `SURIAX_SKIP_MODULES` | — | Carpetas de `runtime/` que no se construyen |
| `SURIAX_NATIVE_OUTPUT_IN_MODULE_DIR` | `ON` | Deja cada `.so`/`.pyd` en `runtime/<módulo>/build/`, donde lo busca `runtime/cxx_api.py` |
| `CMAKE_BUILD_TYPE` | `RelWithDebInfo` | Sin tipo CMake compila sin optimizar, así que se elige uno y se avisa |
| `Python3_EXECUTABLE` | el del venv | El Python de los módulos (el mismo que los importa) |

Al configurar, CMake imprime un resumen con lo que construye, lo que omitió y
por qué. Un build dentro del propio repositorio (`-B .`) se rechaza, y un
build tree viejo dentro de un módulo (con una caché que apunta a un
`CMakeLists.txt` que ya no existe) se avisa; borrar su `CMakeCache.txt` y su
`CMakeFiles/` no pierde nada. La configuración exporta
`compile_commands.json` para clangd (`--compile-commands-dir=build`); el
generador de Visual Studio no lo exporta.

### Sanitizadores

Un error de memoria en la VM puede dar la salida correcta por casualidad. Un
build instrumentado lo convierte en un aborto con la línea exacta:

```bash
cmake -S . -B build-asan -DCMAKE_BUILD_TYPE=Debug -DSURIAX_BUILD_NATIVE=OFF \
      -DSURIAX_SANITIZE="address;undefined"
cmake --build build-asan --target suriax-hir
SURIAX_HIR_BIN=build-asan/bin/suriax-hir python test/main.py backend
```

- UBSan aborta ante el primer hallazgo (`-fno-sanitize-recover=all`): un
  aviso en stderr con la prueba en verde no probó nada.
- MSVC tiene ASan pero no UBSan (se avisa al configurar); su Debug trae los
  iteradores verificados de la STL. `/RTC1` se quita porque no convive con
  ASan. La DLL de ASan solo está en el `PATH` dentro de `vcvars64`.
- UBSan en Windows se hace con Clang (`-DCMAKE_CXX_FLAGS=--target=x86_64-pc-windows-msvc
  -DCMAKE_LINKER_TYPE=MSVC -DSURIAX_SANITIZE=undefined -DSURIAX_SANITIZE_TRAP=ON`).
- ASan agranda cada marco: en Linux, `ulimit -s 65536` antes de correr, como
  la CI, que tiene un job `sanitizadores`.

### Reglas del build

**Un solo `CMakeLists.txt`.** Toda la lógica vive en `cmake/`
(`Options.cmake`, `Python.cmake`, `NativeModule.cmake`, `Discover.cmake`,
`Backend.cmake`) y la raíz los incluye. Un `CMakeLists.txt` por módulo serían
tantos sitios donde arreglar el mismo bug como módulos.

**Un solo estándar de C++, C++20.** Lo fija `CXX_STANDARD` en `version.py`
(que también da la versión del proyecto, leída con una regex porque CMake
corre antes de que haya un Python garantizado). El `CMakeLists.txt` raíz lo
aplica con `CMAKE_CXX_STANDARD_REQUIRED ON` y sin extensiones (`gnu++20` no es
C++20), y `runtime/extern_cpp/` lo pasa como `-std=c++20`. No es una opción:
`-DSURIAX_CXX_STANDARD=23` detiene la configuración. Dos estándares en el
mismo proceso es un conflicto que compila y falla después, lejos de su causa
(un `std::string` o un `std::optional` con otra disposición al cruzar de un
módulo a otro).

**Sin dependencias externas en el backend.** El modelo del HIR está generado
y guardado; si el `.proto` es más nuevo que el modelo, CMake avisa.

**Avisos a la vista.** GCC/Clang `-Wall -Wextra -Wswitch`; MSVC `/W4 /utf-8
/permissive-` (`/utf-8` porque las fuentes tienen comentarios en español y sin
él MSVC las lee en la página de códigos del sistema, C4819; `/permissive-`
para que rechace lo que GCC rechaza). Un aviso nuevo se arregla, no se apaga.

**Módulos de Python por convención.** Una carpeta de `runtime/` con `.cpp`
en su nivel superior es un módulo (`suriax_discover_native_modules`), y su
nombre se lee de `PYBIND11_MODULE(...)`, no de la carpeta (`runtime/logic_mem`
produce `memory_c`). No se toca ningún archivo de CMake para añadir uno. Se
compila con el mismo intérprete que lo importará, porque `cxx_api.py` carga un
`.so` compilado para una versión concreta de CPython y, si no coincide, el
intérprete cae al backend de Python puro.

### Añadir un binario o una librería al backend

Un ejecutable va en `backend/tools/<nombre>.cpp` y se registra en
`suriax_add_backend()` (`cmake/Backend.cmake`) junto a `suriax-hir`:

```cmake
add_executable(suriax-mi-herramienta "${ARG_ROOT}/tools/mi_herramienta.cpp")
target_link_libraries(suriax-mi-herramienta PRIVATE suriax_hir)
set_target_properties(suriax-mi-herramienta PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
```

Enlazar `suriax_hir` le da el estándar, los `include` y los avisos (la
librería los declara `PUBLIC`). Si ejecuta código de suriaX, copia la opción
de pila. Lleva su prueba, que se omite con `helpers.omitir` sin el binario.
Una pieza con entidad propia (el JIT) es una librería aparte que depende de
`suriax_hir`, con sus headers en `backend/include/<área>/`, su
`option(SURIAX_BUILD_...)` si puede no estar disponible y una línea en el
resumen de configuración: lo que no se construye se dice al configurar.

## Pendiente

- El JIT y los artefactos nativos: la VM interpreta el MIR. LLVM queda fuera
  del plan: el MIR ya es un IR de registros con CFG, y meterlo en medio añadía
  una dependencia enorme y un segundo modelo de máquina antes de tener el
  primero funcionando.
- Seguir los préstamos entre bloques en la verificación.
- Escribir el análisis de la decisión "sin SSA" (el porqué y las
  alternativas).
- Lo que el MIR rechaza con `VM001`–`VM005` y las diferencias con el
  intérprete: `c_errorstfix.md`, sección 1.
- Mostrar el CFG del MIR en el playground.
