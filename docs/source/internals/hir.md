# HIR (High-level Intermediate Representation)

El HIR es la **frontera entre el frontend (Python) y sus consumidores**: el
intérprete tree-walk (`runtime/interpreter/`), el backend C++ (lector, MIR y
VM, ver [vm.md](vm.md)) y el target web (TypeScript → WIR → JS/WASM, ver
[web.md](web.md)). Se serializa en **protobuf**: cada unidad compila a un
`.phir` ("protohir"), y el esquema vive en `compiler/hir/proto/hir.proto`.

Transporta dos cosas, las mismas que produce la Semántica:

1. el **AST-tipado validado**, con el tipo resuelto de cada expresión y lo
   que la Semántica decidió (hooks enlazados, destrucciones, transferencias);
2. la **`SymbolTable` global** (tipos, valores, hooks y conversiones).

```
  Python (frontend)                      consumidores
┌─────────────────────┐   .phir    ┌──────────────────────┐
│ Program (AST        │  protobuf  │ intérprete           │
│  validado + hooks   │ ─────────▶ │ backend C++ (MIR/VM) │
│  enlazados)         │            │ target web           │
│ SymbolTable         │            │                      │
└─────────────────────┘            └──────────────────────┘
```

Los **diagnósticos no viajan**: si la Semántica acumuló algo que bloquea, el
emisor no se ejecuta. La frontera no se cruza con un programa inválido, y un
HIR parcial tampoco: el emisor solo devuelve bytes con cero errores.

## Cómo se usa

```
python compiler/main.py programa.srcx --emit-hir
#   binario -> ./dumps/programa.srcx.phir   (+ un <alias>.phir por librería)
python compiler/main.py programa.srcx --emit-hir --hir-text    # + .phir.txt
python compiler/main.py programa.srcx --emit-hir --hir-pretty  # + .phir.pretty
python compiler/main.py programa.srcx --emit-hir --hir-schema 1
python compiler/main.py programa.srcx --emit-stage desugar

#test hir            # (en el fuente) el texto protobuf a consola

build/bin/suriax-hir dumps/programa.srcx.phir --pretty
build/bin/suriax-hir dumps/programa.srcx.phir --resolve
```

`--pretty` del lector C++ demuestra que el lector **recorre** todo lo que el
emisor escribe (su vista es byte a byte la de Python); `--resolve`
demuestra que lo **entiende**: a qué se resuelve cada llamada y qué destruye
cada bloque. Son preguntas distintas: imprimir `foo(2, 3)` no exige saber a
qué `foo` se llama.

## Mapa del paquete `compiler/hir/`

| Archivo | Responsabilidad |
|---|---|
| `proto/hir.proto` | el esquema, fuente única para los tres lenguajes |
| `schema.py` | lee el `.proto` (sin `protoc`) a un `Schema` |
| `wire/` | el codec protobuf propio: `Message`, serialización, formato de texto |
| `stubs.py` | `load_hir_pb2()`: un "módulo" con un constructor por mensaje y los enums |
| `emmit_IR/` | el emisor: `build_module`, `serialize`, `emit`, `module_to_text` |
| `schema_v1/` | el esquema 1: desplegar el pool (`to_schema_v1`) y plegarlo al leer (`normalize_v1`) |
| `pretty/` | la vista legible (`--hir-pretty`) |
| `desugar.py` | la vista de desugaring (`--emit-stage desugar`) |

## El esquema

### Un mensaje espejo por dataclass

Cada dataclass del AST y de la tabla de símbolos tiene un mensaje con el
mismo nombre y los mismos campos: quien lee los nodos del AST puede leer
`hir.proto` sin tabla de equivalencias. Las excepciones son deliberadas:

| Python | protobuf | Por qué |
|---|---|---|
| `SymbolTable.hooks: dict[(owner, kind, name)]` | `repeated HookEntry` | protobuf no admite claves compuestas en un `map`; una lista conserva la clave y cada lector reconstruye su índice en O(n) |
| `Expression` / `Statement` / `Declaration` | `Expr` / `Stmt` / `Decl` con `oneof node` | ver abajo |
| anotación `.hook` (Call, Sizeof, Free, Cast) | `HookRef {owner_type, kind, hook_name}` | referencia por **clave**, no el `Symbol`: evita duplicarlo N veces; el lector lo resuelve contra `SymbolTable.hooks` |
| `DecoratorDecl(target=fn)` | `FunctionDecl.decorator` | el wrapper se aplana a un string; un `struct`/`enum` decorado (`@impl(trait)`) viaja tal cual, porque la conformidad ya la verificó la Semántica |
| `AddrOf` (`&x`) | `AddrOf {operand, mut}` | nodo propio con la mutabilidad ya resuelta (`var` → `ptr mutable T`, `const` → `ptr T`); nadie compara strings de operadores |
| `CastExpr` | `CastExpr {type, value, hook}` | única vía de conversión; con un nominal, `hook` es su `__cast__` |
| `InterpolatedString.parts: [str \| Expr]` | `repeated Part` con `oneof` | un `Union` de Python es un `oneof` por elemento |
| `ImportBinding.source` | `lib` + `member` aplanados | `member` solo en `#from lib #import member` |
| `TraitDecl` | — | un trait es un contrato de la Semántica: no viaja |

Los **scopes de bloque no viajan**: cada lector los reconstruye al recorrer
los cuerpos; serializarlos sería redundancia. La tabla de símbolos viaja
solo con su scope global.

**`oneof` y no `google.protobuf.Any`.** `Any` obliga a reflexión y a un
registro de tipos en cada lector, y rompe el fail-fast del versionado. Con
`oneof` el lector C++ es un `switch (expr.node_case())` **sin rama
`default`**: añadir un caso al esquema rompe la compilación del lector, que
es la exhaustividad verificable por el compilador.

**`ln`/`col` en el contenedor.** Todos los nodos tienen posición; subirla a
`Expr`/`Stmt`/`Decl` evita repetir dos campos en cada variante.

### Qué viaja y qué no

- **move-semantics sí viaja** (`MoveStmt`, `MoveExpr`, `Symbol.moved_at`):
  el intérprete la hace cumplir en ejecución en los caminos que el análisis
  estático conservador deja pasar (`RT001`/`RT002`).
- **Las destrucciones viajan decididas.** `Block.drops` lleva lo que el
  compilador inserta al cerrar cada bloque, en orden inverso al de
  declaración, con la ruta ya aplanada (`["c", "b"]` es el campo `b` de un
  local `c`): "qué campos poseen recursos" es una pregunta sobre el tipo y
  el consumidor no tiene por qué rehacerla. La lista es estática, pero el
  consumidor destruye solo lo que siga vivo: si un valor se movió en una
  rama es estado de ejecución. `Drop.by_type` (el *drop glue*) cubre lo que
  el frontend no puede aplanar —un `T` genérico, un `catch (e)` sin tipo—,
  y cada consumidor aplica la misma regla cuando conoce el tipo concreto.
  Lo mismo para `Assignment.drops_old`, `ReturnStmt.transfers` y los
  temporales (`Call.temp_drop`, `StructLiteral.temp_drop`).
- **Reglas de punteros**: `Type.mut` distingue `ptr mutable T` de `ptr T` y
  forma parte de la identidad del tipo; `AddrOf.mut` llega resuelto.
- **Unidades separadas.** Cada `.srcx`/`.libsrx` emite su propio `.phir`;
  el módulo principal no re-embebe los exports de sus imports (el `Symbol`
  IMPORT viaja opaco) y solo lista `LibraryRef {alias, phir}` con rutas
  relativas. El `.phir` principal es más pequeño, se depura por unidad y
  una librería compartida no se re-serializa en cada consumidor. Cada
  consumidor liga las N unidades al cargar.
- **Tabla de conversiones.** `__cast__` no usa la clave `(owner, kind)`:
  un tipo declara varias conversiones. Viajan como `repeated Symbol casts`
  y la clave `(origen, destino)` se deriva de la firma
  (`param_types[0]` → `type`). El encadenamiento es explícito; nunca se
  buscan caminos intermedios.
- **Lo resuelto en compilación viaja como literal.** `min(T)`/`max(T)` y
  `Enum.ITEM.name` llegan como el `Literal` que son
  (`ExpressionsEmitMixin._expr_call`, `_expr_member`): ningún consumidor
  necesita saber que hubo una llamada o un acceso a miembro.
- **Hooks de usuario (HTIMS).** Un enum no puede nombrar un hook que nadie
  conoce al compilar el esquema: `HookKind.EXTENDED` marca "manda el
  nombre", `hook_name` lo lleva, y la clave pasa a ser `(owner, kind,
  name)` con `name == ""` en todo el vocabulario fijo. `HookEntry.extension`
  dice de qué extensión salió, solo para diagnósticos. El nombre del
  proyecto y la lista de extensiones **no viajan**: describen el proyecto,
  no la unidad, y mantenerlos fuera evita que el `.phir` pase de artefacto
  ejecutable a archivo de estado.
- **Lo retirado queda `reserved`.** Las regiones (`region`/`shrd`, `make T
  in r`, `x at r`) y `alloc` salieron del lenguaje; sus tags quedan
  reservados para que ningún número se reutilice con otro significado.

### Versionado

- `Module.schema_version` va por **2** y el lector lo valida antes que nada:
  rechaza lo que no conoce en vez de interpretar bytes con otro layout. Los
  lectores vivos aceptan `{1, 2}` y sus constantes se actualizan a la vez;
  un test lo recuerda si alguien cambia la del emisor.
- Un cambio **aditivo** (campo nuevo, tag nuevo) no sube la versión: proto3
  ignora lo desconocido al leer y deja en default lo ausente. Si un lector
  viejo pudiera malinterpretar el campo nuevo (`CaseArm.binds`,
  `EnumDecl.type_params`, el kind `FUNCTION_TYPE`), el contrato es que lo
  **rechace** con su código, nunca que ejecute otra cosa.
- Un cambio **incompatible** sube `schema_version` y deja los tags viejos
  `reserved`.
- El paquete es `suriax.hir.v0`: un rediseño total sería `suriax.hir.v1` en
  paralelo.

### Nombres del esquema

Los valores de un enum de protobuf comparten el ámbito del paquete (la
regla de C++). Por eso el `TypeKind.FUNCTION` de Python se llama
`FUNCTION_TYPE` en el `.proto` (`SymbolKind.FUNCTION` ya ocupa el nombre) y
el emisor traduce con `_PROTO_TYPE_KIND_NAMES`. `schema.parse` rechaza dos
valores iguales en el mismo ámbito aunque `protoc` no esté instalado.
`LambdaExpr` no se llama `Lambda` para que ningún lector tenga que esquivar
la palabra reservada de Python.

## El codec propio: sin `protoc` ni `google.protobuf`

El lado Python **no usa `protoc` ni el runtime `google.protobuf`**:
`schema.py` lee el propio `hir.proto` y `wire/` serializa a mano.

Generar stubs con `protoc` ataba la compilación a dos instalaciones que se
hacen por vías distintas —un binario del sistema y un paquete de pip— y que
tienen que ser compatibles entre sí: el stub lleva su versión de gencode y
el runtime se niega a cargar uno más nuevo. Un `protoc` 36 con un `protobuf`
7.35 rompía la compilación entera, con un `VersionError`, en cuanto alguien
tocaba el `.proto`. Con un codec propio el frontend no necesita nada
instalado, igual que el target web (`web/src/hir/wire.ts`), y el 90 % de un
runtime genérico (Any, extensiones, grupos, JSON, reflexión) no hacía falta.

El `.proto` sigue siendo la **fuente única**: no hay un esquema transcrito a
mano que sincronizar. `schema.parse` es deliberadamente literal —recorre
líneas, no construye un AST— porque el `.proto` es plano y estable; entiende
solo el subconjunto que usa (mensajes anidados, enums, `oneof`, `repeated`,
`map<string, M>`, escalares) y cualquier otra cosa es un `SchemaError`, nunca
un campo ignorado. Que los bytes sean protobuf de verdad lo comprueba
`test_hir_reproducible.test_el_codec_propio_coincide_con_google_protobuf`
cuando la librería está instalada. El backend C++ sí enlaza `libprotobuf`:
ahí es una dependencia de build, resuelta por CMake.

`stubs.load_hir_pb2()` expone solo la parte de la API de un stub que el
proyecto usa (`pb.Module()`, `pb.TypeKind.Value/Name`, los valores sueltos
como `pb.NOMINAL`), y `wire.Message` imita `HasField`, `WhichOneof`,
`SetInParent`, `add`, `extend`, `CopyFrom`, `ClearField`, `ParseFromString` y
`SerializeToString`, así que ni el emisor ni los lectores dependen de cuál
de los dos hay debajo.

### Presencia

En proto3 solo tienen presencia los submensajes y los miembros de un
`oneof`; un escalar ausente y uno con su default se codifican igual. De ahí
tres reglas que el codec y el emisor cumplen:

- **La presencia es perezosa.** Leer `msg.sub` devuelve un submensaje vacío
  sin marcarlo; escribir en él lo marca, y a su padre. Sin esa pereza, leer
  un campo opcional lo crearía y el `.phir` engordaría con mensajes que
  nadie escribió. Las colecciones (`wire/containers.py`) marcan a su dueño
  en cualquier mutación: si no, `msg.sub.lista.append(x)` no se
  serializaría nunca.
- **Un caso legítimo que no escribe nada llama a `SetInParent()`**:
  `return;`, `break`, un bloque `{}`, una lambda sin parámetros. Sin eso el
  `oneof` queda sin marcar y el lector recibe una sentencia sin nodo. En
  `FunctionDecl.body` es más grave: un cuerpo vacío sería indistinguible de
  un **prototipo** (cuerpo ausente) y fallaría al ejecutar con un error que
  no tiene nada que ver.
- **Un escalar con su default no se escribe, salvo en un `oneof`.** Un
  literal `0` se leería como "ningún caso presente", que en `Literal`
  significa `null`. El formato de texto aplica la misma regla.

## El emisor (`emmit_IR/`)

`build_module(program, table, ...)` construye el `Module` en **un solo
recorrido** del árbol, con despacho por `type(node)` (`_expr_dispatch`,
`_stmt_dispatch`) y cada hijo escrito dentro del mensaje de su padre. Es un
emisor **explícito por clase**, no reflexivo: el mapeo tiene casos
especiales (el decorador aplanado, `HookRef`, el `oneof` de `Literal`) que la
reflexión complicaría más de lo que ahorra. Cada parte del HIR es un mixin
(`symbols`, `types`, `declarations`, `statements`, `expressions`,
`unsupported`) que `_Emitter` compone.

- **No lanza** por construcciones del programa: acumula `HIRError` y
  devuelve `(Module, [])` o `(None, errores)`, el mismo contrato que la
  Semántica.
- **Lo que no sabe serializar se rechaza** con `HIR005`
  (`_error_unsupported`), con su posición. Es el fail-fast que garantiza
  que todo lo que la Semántica acepta, o viaja, o dice por qué no; nunca se
  degrada en silencio.
- `emit` (bytes) y `module_to_text` (`.phir.txt`, `#test hir`) derivan del
  **mismo** `Module`: un solo recorrido aunque se pidan los dos.
- `serialize` es el **único** sitio que llama a `SerializeToString`, y la
  salida es determinista: campos por número y entradas de cada `map` por
  clave. Sin eso, el mismo programa compilado dos veces daba bytes
  distintos y se invalidaban los golden `.phir`, cualquier caché por hash y
  el diferencial que demuestra que un cambio del emisor no alteró la
  salida. `test/unit/test_hir_reproducible.py` compila en tres procesos y
  compara hashes.
- `emit_module` lee `node.restype` directamente, sin `getattr` defensivo:
  toda `Expression` lo declara y lo que no está en la tabla sale antes por
  `_error_unsupported`. Medido, el `getattr` costaba un 5 % de la emisión.
- `sizeof` emite el tipo **medido** que dejó la Semántica en
  `SizeofExpr.medido`: solo ella sabe si `sizeof(a)` nombraba un tipo o un
  valor.

## El pool de tipos (esquema 2)

En el esquema 2 cada tipo viaja **una vez** en `Module.types` y los nodos
guardan un índice (`Expr.type_id`, `VarDecl.type_id`, `Parameter.type_id`,
`FunctionDecl.return_type_id`, `Field.type_id`, `LambdaExpr.return_type_id`,
`EnumItem.payload_type_ids`). La entrada 0 es el tipo vacío: `type_id = 0`
significa "sin tipo", que es justo el default de proto3, así que la ausencia
no necesita presencia y un nodo sin tipo no ocupa ni un byte. La
`SymbolTable` conserva sus tipos inline: es el 4 % de los bytes y la parte
que una persona lee al depurar.

### Por qué (medido)

Las cifras salen de `python utils/bench/bench_hir.py` sobre programas del
repositorio y sintéticos (structs y funciones con bucles, condicionales,
llamadas encadenadas, literales de struct y acceso a campos). La escala es
lineal (≈0,2 ms por item emitido):

| programa | tokens | items | emitir | serializar | leer | texto | `.phir` |
|---|---:|---:|---:|---:|---:|---:|---:|
| `a.srcx` | 19 | 3 | 0,10 ms | 0,01 ms | — | 2,2 ms | 330 B |
| sintético 10/50 | 6 496 | 62 | 11,6 ms | 0,6 ms | — | 87 ms | 60 KB |
| sintético 40/400 | 47 256 | 442 | 87 ms | 4,8 ms | 3,9 ms | 724 ms | 429 KB |
| sintético 100/1500 | 174 776 | 1 602 | 321 ms | 16,5 ms | — | 2 610 ms | 1,6 MB |

Leer es barato; el coste está en **construir** el mensaje. Y el artefacto
repetía mucho (sintético 40/400):

| partida | ocurrencias | bytes | % | distintos | repetición |
|---|---:|---:|---:|---:|---:|
| cadenas (`name`, `op`, `kind`…) | 47 957 | ~147 KB | 33,5 % | 47 | 1 020x |
| `ln`/`col` | 49 404 | ~123 KB | 28,0 % | — | — |
| mensajes `Type` | 21 067 | ~88 KB | 20,1 % | 45 | 468x |
| `SymbolTable` | — | 19 KB | 4,4 % | — | — |

El conjunto de cosas distintas crece mucho más despacio que el de nodos:
es el perfil que justifica un pool. `Expr.type_id` solo son el 93 % de los
`Type` del artefacto, y ningún consumidor leía el tipo inline (el intérprete
no lo usa; el web lo resuelve al decodificar), así que plegarlo no movió
trabajo a nadie.

**Llamar menos, no más rápido.** Las optimizaciones que señalaba el perfil
de `cProfile` resultaron pérdidas al cronometrarlas (memoizar `_emit_type`
por valor −14 %, por identidad −7,5 %, una tabla de enums por `.value`
−4,8 %): escribir dos campos en un mensaje era código C, mientras que el
`dict.get` y el `CopyFrom` eran llamadas desde Python, y el perfil inflaba
justo eso. La cota la daba vaciar `_emit_type` (+21 %), y el camino para
acercarse era llamarlo menos: el pool.

**El índice doble** (`TypesEmitMixin._type_id`). La clave natural sería el
valor (`Type` es un dataclass frozen que hashea recursivo), pero cuesta
472 ns por aparición frente a 115 ns de `id()`, y el frontend **reutiliza**
sus objetos `Type`: 19 666 apariciones sobre 805 instancias que colapsan a
43 formas. La ruta caliente va por identidad y solo el primer encuentro de
cada objeto paga el hash estructural, que es lo que deduplica dos `int`
construidos por separado. `_anclas` mantiene vivos los objetos que llegaron
por la ruta de valor: si uno se recolectara, su `id()` podría reutilizarse
para otro `Type` y `_pool_por_id` devolvería el índice equivocado, un
artefacto con un tipo falso y ningún error.

No hizo falta partir el emisor en fases: el pool vive en el `Module` y el id
se asigna al escribir el nodo, así que se llena en la misma pasada.

**Resultado** (`gen_40_400.srcx`, 47 k tokens):

| métrica | esquema 1 | esquema 2 | |
|---|---:|---:|---:|
| emitir | 84,67 ms | 70,90 ms | −16,3 % |
| `.phir` | 439 083 B | 394 607 B | −10,1 % |
| `Type` en el artefacto | 88 250 B (20,1 %) | 6 158 B (1,6 %) | −93 % |
| vista de texto | 658,7 ms | 499,4 ms | −24 % |
| re-parseo (lector) | 3,44 ms | 3,43 ms | igual |

El lector no paga nada: resolver un índice es un acceso a lista.

### El esquema 1 sigue vivo (`schema_v1/`)

Los campos inline del esquema 1 conservan su tag original (reutilizar un tag
reservado con su significado original es seguro: nadie lo leyó nunca como
otra cosa); los de `LambdaExpr` y `EnumItem`, que nacieron después, tienen un
tag nuevo para que el esquema 1 exprese todo el lenguaje. `TYPE_FIELDS` es
la única lista de esos pares.

- `to_schema_v1` (`--hir-schema 1`) despliega el pool del `Module` del 2 en
  una **copia**: el emisor tiene un solo camino y el 1 se deriva de él, así
  que no hay dos emisores que puedan divergir.
- `normalize_v1` hace lo contrario al cargar: construye el pool desde los
  tipos inline y rellena los índices, y desde ahí el consumidor sigue el
  mismo camino que con un `.phir` del 2.
- El recorrido es genérico sobre el esquema (`plans._build_plans`): solo
  baja por los mensajes que pueden contener un campo de tipo, y visita el
  campo de tipo en la posición del menor de sus dos tags. Con esa regla el
  pool sale en el **mismo orden** que en el emisor, y normalizar el `.phir`
  v1 de un programa da byte a byte el v2 (salvo `schema_version`), que es
  lo que lo hace comprobable (`test/unit/test_hir_schema_v1.py`).
- `type_key` coincide carácter a carácter con `backend/src/view.cpp`.
- Un `.phir` que mezcla los dos esquemas (un v1 con pool o con índices) está
  mal formado y se rechaza con `SchemaV1Error`, no se trata como "casi un v2".

## Las vistas

**`--hir-text`** es el `text_format` de protobuf (`wire/text_format.py`,
con los bytes no imprimibles en octal, como la librería): la herramienta para
depurar el **formato**, qué tag lleva qué. Es la vista más cara de la fase
—724 ms y 6,6 MB para 47 k tokens— y por eso solo se escribe si se pide.

**`--hir-pretty`** (`pretty/`) describe el **programa tal como el HIR lo
dejó**, que es lo que se quiere ver al preguntarse "¿qué le llegó al
intérprete?": una línea por sentencia, las expresiones con su tipo resuelto
como sufijo (solo donde aporta) y la posición del fuente a la derecha:

```
unit programa.srcx   schema 2 · 4 items · 12 símbolos · 5 tipos

types
  #1 int      #2 bool     #3 Punto    #4 Punto ptr

fn suma(int a, int b) -> int                              @14:1
  return (a:int + b:int):int                              @15:5
```

También muestra lo que **nadie escribió**: los `drop` al cerrar un bloque,
`⟨transfiere⟩` en un retorno que cede la propiedad, `⟨destruye el viejo⟩` y
el `⟨temporal …⟩` de un valor que nadie recibe. En un lenguaje cuyo modelo de
memoria es la característica principal, "¿qué decidió el compilador que hay
que destruir aquí?" es la pregunta que se le hace a esta vista. El pool no se
ve: los índices se imprimen como el tipo (`Punto ptr mutable`, no `#7`).
Escribe en streaming (`write_pretty`): nunca arma la cadena en memoria.
`format_type` es la notación de tipos de todos los lectores del HIR;
`web/src/hir/schema.formatType` y `backend/src/view.cpp` la copian.

**`--emit-stage desugar`** (`desugar.py`) es la vista legible con el azúcar
que produjo cada nodo (`x += v`, `with`, `.campo`, el `move` implícito de
`throw`, el `cast` de un literal...). La marca `azucar` la dejan el parser y
la Semántica en el AST y **no viaja** en el HIR —ningún consumidor la
necesita—: esta vista la recoge del árbol y cita la línea del fuente encima
de cada sentencia.

## Pendiente

- Round-trip golden tests por cada ejemplo de `docs/examples/`.
- Un pool de cadenas y posiciones compactas: son el 33 % y el 28 % del
  artefacto, y el mismo argumento del pool de tipos parece aplicar.
