# Backend web

Target **WebAssembly**, con un módulo **JS** como host. A diferencia del
backend C++ —que baja el HIR a MIR y lo ejecuta en una VM de registros— este
consume el **mismo `.phir`** y baja a WASM por su propio IR, el WIR. No hay
LLVM en medio: el HIR es la única frontera compartida.

```
  frontend Python              backend web (web/)
 ┌────────────────┐   .phir   ┌──────────────────────────────────────────┐
 │ lexer → parser │ ────────▶ │ decodificar   src/hir/decode/            │
 │ → AST tipado   │ protobuf  │ ligar         src/hir/link.ts            │
 │ → semántica    │           │ contener      src/target/    WEB0xx      │
 │ → HIR          │ ◀──────── │ optimizar     src/opt/                   │
 └────────────────┘ re-serial │ bajar a WIR   src/wir/       WEB1xx      │
                              │ emitir        src/codegen/               │
                              └───────┬──────────┬───────────┬───────────┘
                                    .wasm      host.js      .wat
```

## Piezas

| Pieza | Archivo | Qué hace |
|---|---|---|
| Lector de wire-format | `web/src/hir/wire.ts` | Decodifica protobuf sin dependencias: varint, 64 bits, UTF-8, campos desconocidos, tope de anidamiento. |
| Escritor de wire-format | `web/src/hir/write.ts` | La contraparte: omite defectos de proto3, conserva los `oneof`. |
| Modelo del HIR | `web/src/hir/schema.ts` | Espejo 1:1 de `hir.proto`; cada `oneof` es una unión discriminada. |
| Deserializador | `web/src/hir/decode.ts` (fachada) y `web/src/hir/decode/` | `.phir` → `Module`, con fail-fast de `schema_version`. Una parte por familia: `symbols`, `literals`, `pools`, `expressions`, `statements`, `declarations` y `module` (las entradas). |
| Re-serializador | `web/src/hir/encode.ts` | `Module` → `.phir`, siempre en el esquema 2. |
| Linker de unidades | `web/src/hir/link.ts` | `Unit`/`Image` e índices de hooks, casts y dunders. |
| Política del target | `web/src/target/policy.ts` | **Qué** no puede correr el web, como datos. |
| Contención | `web/src/target/restrictions.ts` | La hace cumplir sobre el HIR, con diagnósticos `WEB0xx` posicionados. |
| DCE | `web/src/opt/dce.ts` (fachada) y `web/src/opt/dce/` | Elimina código muerto. Una parte por paso: `purity`, `uses`, `cleaning`, `reachability`, `pass` (un módulo) e `image` (la imagen entera). |
| WIR | `web/src/wir/wir.ts`, `web/src/wir/lower.ts` | El IR de WebAssembly y el lowering HIR → WIR. |
| Emisores | `web/src/codegen/` | `wasm.ts` (binario), `js.ts` (JS puro y módulo host), `wat.ts` (texto), `pretty.ts` (vista legible), `runtime.ts` (formateo compartido). |
| Diagnósticos | `web/src/diagnostics.ts` | Códigos `WEBxxx` y su acumulador. |
| Pipeline | `web/src/index.ts` | `prepare()` y `compile()`: de bytes a artefactos. |
| CLI | `web/main.ts` | Inspeccionar, emitir y ejecutar desde la terminal. |

## Uso

```bash
node web/main.ts dumps/a.srcx.phir              # resumen + contención + DCE + codegen
node web/main.ts dumps/a.srcx.phir --run        # ejecuta el WebAssembly generado
node web/main.ts dumps/a.srcx.phir --run-js     # ejecuta el backend JS puro
node web/main.ts prog.phir --emit-wasm out.wasm --emit-wat out.wat --emit-js out.mjs
node web/main.ts prog.phir --reencode copia.phir     # re-serializa el HIR
node web/main.ts prog.phir --json                    # para otra herramienta
node web/main.ts prog.phir --no-dce --unrestricted   # sin optimizar, sin contener
node web/main.ts prog.phir --json --policy playground
```

`--run` respeta el mismo contrato que `python compiler/main.py --run`: por
stdout sale solo lo que el programa imprime y el valor de `main` es el código
de salida; lo que el ejecutor tenga que contar va por stderr. Por eso las dos
ejecuciones se pueden comparar byte a byte, que es lo que hace
`test/e2e/test_web_wasm.py`. `runGenerated` importa el módulo generado tal
cual, no una versión adaptada: si funciona ahí, el archivo de `--emit-js`
funciona igual en cualquier sitio. Con `--json` la salida estándar es para una
herramienta, así que los avisos ("generado en …") van a stderr: mezclarlos
obligaría a quien lee a adivinar dónde empieza el dato.

Desde código (navegador o node):

```ts
import { prepare, WEB_V1_POLICY } from "./web/src/index.ts";

const result = prepare(bytes, "programa.phir", resolver, { policy: WEB_V1_POLICY });
if (result.image === null) {
  for (const d of result.diagnostics) console.error(d.code, d.message, d.line);
} else {
  // ...codegen
}
```

`resolver` es cómo se consiguen las unidades `.libsrx` referenciadas
(`fetch`, IndexedDB, un `Map`, `fs`…): `src/` **no toca el sistema de
archivos**, para que el mismo código corra en el navegador. El único archivo
que usa `node:fs` es el CLI.

`prepare` devuelve `image: null` cuando hay diagnósticos críticos: nada de HIR
parcial cruza al codegen, la misma regla que aplica el emisor del frontend al
no serializar un programa con errores. `compile` no intenta el codegen si la
contención rechazó el programa: "no puedo ejecutar esto" y "no sé traducir
esto" son problemas distintos, y mezclarlos confunde a quien lee el error. La
misma política que contuvo la imagen decide qué unidades aporta el host: si
las dos discreparan, el codegen intentaría bajar el cuerpo de una librería que
la contención dio por confiable.

## Restricciones del paquete

- **Cero dependencias.** Sin `package.json` ni `npm install`. `node` ejecuta
  los `.ts` borrando los tipos; `tsc` solo verifica (`cd web && tsc --noEmit`).
- **`src/` no importa nada de node**: tiene que poder correr en el navegador.
  Lo vigila `test_el_backend_web_no_depende_de_node_en_src`.
- **Solo sintaxis borrable**: sin `enum`, sin `namespace`, sin *parameter
  properties*; `erasableSyntaxOnly` lo impone. Por eso los enums del esquema
  (`TypeKind`, `WirType`…) son objetos `as const`, y `DiagnosticBag` asigna sus
  campos en el constructor.
- `web/node.d.ts` declara a mano lo poco que el CLI y las pruebas usan de node
  (y de `WebAssembly`/`TextDecoder`, que solo usan las pruebas), en vez de
  arrastrar `@types/node` y con él un `package.json`. Si crece mucho, es la
  señal para instalar los tipos de verdad.
- `.web/` (en la raíz, ignorada por git) es para dumps y caché, no para código.

## El lector y el escritor del HIR

### Por qué un lector de protobuf propio

El backend web no usa `protobufjs` ni stubs generados: el `.phir` llega como
bytes y se decodifica con `wire.ts`. Las razones:

- **cero pasos de build**: no hay que correr `protoc` ni publicar stubs para
  compilar en el navegador; el esquema vive en `schema.ts` y se comprueba
  contra `hir.proto` como cualquier otro espejo del proyecto;
- **cero peso muerto**: un runtime genérico de protobuf pesa más que todo este
  backend, y casi toda su superficie (Any, extensiones, grupos, JSON,
  reflexión) este esquema no la usa;
- **fail-fast real**: cada error de bytes (`WireError`) trae el offset donde
  ocurrió.

`Reader` es de un solo sentido y sin copias: los mensajes anidados se leen
moviendo un límite (`#limit`) sobre el mismo buffer, no cortando sub-arrays;
solo las cadenas materializan memoria nueva. Su invariante es
`#pos <= #limit <= buf.length`, con `#limit` el final del mensaje en curso, así
que `eof` significa "se acabó este mensaje", que es la condición del bucle de
cada decoder. `readMessage` deja el cursor al final exacto del submensaje
aunque el decoder deje campos sin consumir. `skip` salta lo desconocido (un
campo de un esquema más nuevo, compatible): se ignora, nunca se malinterpreta.

Detalles:

- **`MAX_NESTING_DEPTH`**: un `.phir` puede venir de un archivo que el usuario
  soltó en el navegador, y sin tope un buffer con cien mil mensajes anidados
  desborda la pila de JS. El valor sale del límite del lenguaje: el parser
  rechaza (`PAR025`) más de 500 niveles (`MAX_NESTING` en
  `compiler/parse/grammar/program.py`) y cada nivel del árbol son como mucho dos
  mensajes en el HIR (el envoltorio y su variante). Si el frontend sube su
  límite, este sube con él; un tope más bajo rechazaba programas legítimos
  (una suma de cien términos).
- **Varint en dos mitades de 32 bits**: JS no tiene enteros de 64 bits nativos
  y un `BigInt` por byte sería un orden de magnitud más lento; solo los campos
  que de verdad son de 64 bits (`Literal.int_value`) pagan la conversión.
- **UTF-8**: los nombres del HIR son cortos y casi siempre ASCII, y ahí un bucle
  es más barato que `TextDecoder`. `TextDecoder` se busca en `globalThis` (no se
  declara como dependencia de tipos, `types: []`) y, si no está, hay un
  decodificador manual: el paquete corre igual en un runtime pelado.

### El modelo (`schema.ts`)

Reglas del espejo de `hir.proto`:

- **un tipo por message**, con el mismo nombre. Única excepción: `message
  Symbol` → `SymbolInfo`, porque `Symbol` ya es un global de JS;
- **`oneof` → unión discriminada** por la propiedad `case`, cuyo valor es el
  nombre del campo en el `.proto`. Es el equivalente de `WhichOneof("node")` en
  Python y de `node_case()` en C++: el consumidor despacha con un `switch`
  exhaustivo que `tsc` verifica, así que si el esquema gana una variante todo
  `switch` sin ella deja de compilar;
- **`null` = campo ausente** (presencia explícita de proto3 para los
  `message`), nunca `undefined`: un solo valor para "no está";
- los escalares ausentes traen su **defecto** de proto3 (`""`, `0`, `false`),
  igual que los vería el lector C++ o Python;
- todo es **`readonly`**: las pasadas (el DCE) devuelven un módulo nuevo que
  comparte los subárboles que no tocaron.

Las variantes `{ case: "none" }` no existen en el `.proto`: son lo que el
lector produce cuando un `oneof` llega sin variante (HIR malformado o de un
frontend más nuevo). No se adivina nada: la contención lo reporta como
`WEB901`. Igual con un submensaje obligatorio que no llegó: se sustituye por
`MISSING_EXPR`/`MISSING_STMT` y el resto del árbol se sigue leyendo, para que
el usuario reciba todos los problemas de una vez en lugar de un `null` que
revienta tres fases más adelante.

Dos campos que el lector tiene que leer aunque parezcan accesorios, porque
participan de la identidad:

- `Type.args` (los argumentos de un genérico): `Vector<int>` y `Vector<str>`
  son tipos distintos. Sin ellos en `typeKey` compartirían entrada en el índice
  de conversiones y en el pool del re-serializador.
- `EnumItem.payloadTypeIds`: vacío, el item es una constante entera; no vacío,
  el enum es un tipo suma. Sin el campo, `Numero(int)` y `ROJO` llegarían
  idénticos y un backend los traduciría igual.

`typeKey` es espejo de `runtime/interpreter/hook/dispatch.type_key`, la misma
identidad con que la Semántica registró los `__cast__`, así que el índice de
conversiones del web coincide con el del intérprete. `formatType` es espejo de
`pretty.format_type`: escribe `fn(int) -> int`, y entre paréntesis cuando va
envuelto (`(fn(int) -> int)?`), porque un sufijo se pegaría al retorno.

`HookKind` copia los números del `.proto`, incluidos los huecos: el 2
(`__make__`) es `reserved` y un número retirado no se reutiliza nunca, porque
los dos lados leerían el mismo byte como cosas distintas. Lo comprueba
`test_el_espejo_del_backend_web_coincide_con_el_proto`.

### El deserializador (`decode/`)

Mismo contrato que el loader del intérprete (`runtime/interpreter/loader/`):
parsear los bytes como `Module`; **fail-fast de esquema** (`loadModule`
rechaza una `schema_version` desconocida antes de mirar el contenido, con un
mensaje accionable); y dejar el árbol listo para indexar, sin ejecutar nada.
`decodeModule` no valida la versión: es la vía explícita para inspeccionar un
archivo sospechoso.

Hay **un decoder explícito por message**, con `switch` sobre el tag completo
`(campo << 3) | wire`. Es la misma decisión que el emisor Python al descartar
la reflexión: el mapeo tiene casos especiales (`oneof`, `map`, presencia) que
un decoder genérico complica más de lo que ahorra. Basta con despachar el tag
completo porque casi ningún campo es *packed* (los `repeated` del HIR son de
`message` o de `string`); la excepción es `payload_type_ids`, un `repeated
uint32` que se acepta empaquetado (tag 26) y campo a campo (tag 24), las dos
formas legales.

**El pool de tipos** (esquema 2) vive en una variable del módulo `pools.ts` y
no como parámetro de las ~40 funciones del lector: es una propiedad del
`Module` que se está leyendo, no de cada nodo, y pasarlo a mano habría tocado
toda la superficie sin cambiar ninguna forma de salida. `decodeModule` lo
instala y lo restaura, así que anidar decodificados es seguro. El pool no sale
del lector: `Expr.restype` es un `Type | null` ya resuelto, y el DCE, el
lowering y los emisores no saben que el HIR los pliega. Como el pool (campo 6)
va en el wire después de los `items` (campo 4), `scanHeader` hace una primera
pasada barata (de un campo delimitado solo se lee la longitud) para tenerlo
antes.

**El esquema 1** (tipos inline, sin pool; `--hir-schema 1`) se decodifica al
**mismo** `Module` que su versión 2, así que nada después del lector sabe cuál
llegó (`test/web/schema_v1.test.ts`). Lo único que el modelo expone como
índices son los `payloadTypeIds`; para que coincidan, los tipos inline entran
al pool del v1 en el orden del emisor: el de cada nodo antes que el de sus
hijos y, en una lambda, parámetros, retorno y cuerpo. Como en el wire el
retorno de la lambda va después del cuerpo, `prescanLambdaV1` lo mira antes
(`Reader.peekBytes`). Es la misma regla que `compiler/hir/schema_v1/` y
`backend/src/schema_v1.cpp`. Un archivo que mezcla los dos esquemas (un pool
con versión 1, un `type_id` dentro de un v1) se rechaza con `mixedSchemas`:
está mal formado, no es "casi un v2".

### El re-serializador (`encode.ts`, `write.ts`)

`Module` → `.phir`, espejo de `decode` campo a campo. Sirve para:

- **cachear** en `.web/` el HIR ya validado y optimizado;
- **verificar** el propio lector: `decode(encode(m))` tiene que ser `m`, y el
  `protobuf` de Python tiene que aceptar lo que este escritor produce
  (`test/unit/test_web_backend.py`). Allí el escritor y el lector son del
  mismo autor y podrían compartir un malentendido; el descriptor generado del
  `.proto`, no;
- devolver HIR a otra herramienta (`--reencode`).

Reglas de proto3 que respeta `Writer`: un escalar con su valor por defecto no
se escribe (escribirlo daría bytes distintos de los del emisor Python); un
campo dentro de un `oneof` se escribe siempre, aunque valga el defecto (es lo
único que distingue "un literal `0`" de "no hay literal"; equivale a
`SetInParent()`), y un submensaje vacío también, porque marca la variante
(`return;`, `break;`); los campos salen en orden ascendente. Con eso los bytes
coinciden con los del emisor Python en todo lo que el escritor controla; lo
único que puede diferir es el orden de las entradas de un `map`, que protobuf
no fija en ninguna implementación, y por eso las pruebas comparan el módulo
decodificado y no los bytes crudos. Un `repeated` no omite sus ceros: ahí "vale
cero" es un elemento más.

El escritor produce siempre el **esquema 2**. Un módulo leído de un v1 ya está
normalizado en memoria, y escribir su `1` junto a un pool daría un archivo que
mezcla los dos esquemas. Los ids del pool se asignan sobre la marcha al
escribir los nodos y el pool se vuelca al final: como es el campo 6 y los
`items` el 4, el orden ascendente se mantiene. La entrada 0 es el tipo vacío,
que es lo que significa `type_id = 0`.

El buffer crece duplicándose y los submensajes se arman en un escritor propio y
se copian con su longitud delante (no se conoce hasta el final). Para el tamaño
de un `.phir` es intrascendente y mantiene el código legible.

### El linker (`link.ts`)

Espejo de `runtime/interpreter/loader/` (`Unit`, `Image`) y de
`runtime/interpreter/hook/dispatch.py` (índices de hooks, casts y dunders).
Cada `.srcx`/`.libsrx` compila a su propio `.phir`, y un programa es la unidad
principal más las que referencia (`Module.libraries`), ligadas por alias. Lo
que cambia respecto al intérprete es el acceso al disco: en un navegador no
hay, así que las unidades llegan por un `PhirResolver` que aporta quien
hospeda el backend, y `resolveRelative` une rutas sin `path` de node.

- Un **método de `@impl` de nombre llano** no entra en `Unit.functions`: se
  despacha por (tipo, nombre), y por nombre pisaría a una `fn` homónima.
- En `indexHooks` la primera unidad que registra un `(owner, kind)` gana: el
  mismo orden determinista que la fusión de la Semántica.
- El par de un `__cast__` se deriva de su firma (`origen = paramTypes[0]`,
  `destino = type`): es contrato del esquema, no una convención del lector.

## La contención

### La política como datos

El target web no ejecuta todo suriaX. Esa lista no vive dispersa en `if`s del
codegen —cada construcción sin soporte se descubriría en el navegador, con un
error del generador y no del lenguaje—, sino **una sola vez, como datos**, en
`policy.ts`. `restrictions.ts` la hace cumplir sobre el HIR **antes** del
codegen; el día que una capacidad entre en soporte, se edita la política, no el
verificador.

La política deniega por **lista blanca**: una capacidad nueva del lenguaje nace
denegada en el web hasta que alguien la habilita a propósito, nunca al revés.
`allowAllUnits` es un campo propio y no "la lista vacía": una allowlist vacía
significa *ninguna librería*, una política legítima y muy distinta de *todas*.

| Código | Construcción | Por qué |
|---|---|---|
| `WEB001` | `#extern cpp { }` | No hay toolchain C++ en el navegador. |
| `WEB002` | `ptr T`, `ptr mutable T` | JS no tiene direcciones. |
| `WEB003` | `&x` | Produce un puntero. |
| `WEB004` | `free x;` | La memoria la gestiona el runtime de JS. |
| `WEB005` | `__free__`, `__sizeof__` | Dependen del runtime nativo. |
| `WEB006` | `move x;` y `move x` como expresión | Exige invalidar el origen en ejecución. |
| `WEB007` | Una librería fuera de la allowlist | Solo si la política declara una. |
| `WEB008` | `sizeof(T)` | Depende del layout nativo. |
| `WEB103` | Función usada como valor | Con cualquier política (ver abajo). |
| `WEB104` | `lambda` | Con cualquier política. |
| `WEB900`/`WEB901` | `.phir` ilegible / nodo malformado | Errores del lector. |

Los rangos significan cosas distintas, a propósito: un `WEB0xx` dice "el target
web no puede ejecutar esto" (una decisión de diseño); un `WEB1xx` dice
"todavía no lo traduzco" (trabajo pendiente del codegen); un `WEB9xx` es del
lector.

### Cómo se revisa

Tres decisiones heredadas del frontend:

- **acumula, no lanza** (como `semantic.analyze`): el usuario ve de una vez todo
  lo que su programa usa y el web no soporta, no el primer problema;
- **una tabla, no `if`s repartidos**: qué está denegado vive en `policy.ts`;
  `restrictions.ts` solo sabe dónde mirar;
- **posición siempre**: cada diagnóstico apunta a la línea y columna que anotó
  la Semántica, para que el editor lo subraye como un error de tipos. Un mismo
  diagnóstico en la misma posición no se repite (`#seen`).

Un `ptr T` se reporta en su **declaración** (parámetro, campo, `var`,
`cast<T>`), no en cada expresión cuyo `restype` sea puntero: un solo `int ptr
p` daría si no una decena de diagnósticos idénticos. De la tabla de símbolos
solo se revisan los hooks; los tipos de las firmas se revisan en sus
declaraciones, que tienen mejor posición. `checkImage` revisa la imagen entera
porque una librería denegada puede entrar por un import transitivo que el
`.srcx` nunca nombró; las referencias de `Module.libraries` que ya nombra un
`#import` del módulo se reportan en el `#import`, con su línea, y no otra vez.

**Unidades confiables.** Las de `policy.trustedUnits` (el paquete `IO`) no se
revisan por dentro ni se traducen: su implementación la aporta el host
(`__write__` es la salida del playground). Por eso `IO.stdp` puede declarar
`fn __print__(String ptr s)` —un puntero— sin violar `WEB002`. Lo que sí se
revisa de una unidad confiable son sus imports: es por donde una librería
permitida colaría una denegada. Una unidad **denegada** tampoco se revisa por
dentro: ya se reportó en su `#import`, y revisarla solo añadiría decenas de
diagnósticos en un archivo que el usuario no escribió.

**Las pruebas** (`test`) se leen enteras —cuerpo, `expect`, `errfinally` y
`finally`— y se revisan como cualquier otro código: un puntero dentro de una
cláusula es `WEB002`. Pero no se ejecutan: el DCE las quita y lo que baja a
WebAssembly es el programa. El informe de `--json` las cuenta en
`dce.<unidad>.tests`. Para correrlas está el intérprete
(`python compiler/main.py prog.srcx --test`).

### Funciones como valores: `WEB103` y `WEB104`

Una función usada como **valor** (tipo `fn(A) -> R`, `TypeKind.FUNCTION_TYPE`:
guardarla en una variable, pasarla, devolverla, llamar a través de ella) solo
la ejecuta el intérprete. La contención la rechaza con `WEB103` en cada línea
que la usa —una declaración o cualquier expresión cuyo tipo la contenga,
también dentro de un `?` o de los argumentos de un genérico (`findFunctionType`)—,
a lo sumo una vez por línea, y el mensaje dice cómo ejecutarla
(`python compiler/main.py <fuente>.srcx --run interpreter`). Se mira el tipo de
toda expresión porque una función nombrada como valor (`aplica(doble, 2)`) o
una llamada a través de un valor (`f(3)`) no tienen una declaración propia que
las delate.

No es una capacidad de la política: ni `--unrestricted` la deja pasar, igual
que un `WEB901`. Un perfil puede habilitar lo que el codegen sabe traducir, y
esto no lo sabe. Sin esta regla, lo que salía era un `WEB101` ("tipo no
representable") y un `WEB100` ("'doble' no es una variable en alcance") que no
decían qué faltaba. Va en la contención y no en el codegen para que el rechazo
no dependa del DCE.

Una `lambda` da `WEB104`, también con cualquier política, y ocupa la clave de
`WEB103` de su línea: lo que no se ejecuta es la lambda entera (el valor y el
entorno que lee), no solo su tipo.

### Librerías: decide la capacidad

El lowering baja la **imagen entera** —la unidad principal y sus librerías—,
así que una librería de funciones corrientes (`math`) se traduce y se ejecuta
como cualquier otro código. Por eso `WEB_V1_POLICY` deja importar cualquier
librería y decide la **capacidad**, no la identidad: una librería que usa
punteros se rechaza por `WEB002` señalando la línea exacta, no por llamarse
como se llama. `stdlib/math` funciona; `stdlib/mem` y `array.vector` siguen
fuera porque usan punteros, y `d_types` porque declara `__sizeof__`.

### Perfiles

`--policy <nombre>` elige el perfil (`POLICIES`); el target no adivina dónde
corre.

| Perfil | Capacidades | Librerías |
|---|---|---|
| `web-v1` (por defecto) | ninguna habilitada | cualquiera; decide la capacidad |
| `playground` | ninguna habilitada | **lista blanca** (`PLAYGROUND_UNITS`): `IO`, `math`, `excepciones` |
| `unrestricted` (= `--unrestricted`) | todas | cualquiera |

El del playground existe porque decidir solo por capacidad, que es lo correcto
para el target, es ruidoso para quien escribe un programa en una página: un
`#import text` daba cuarenta `WEB002` dentro de una librería que no escribió.
Con la lista blanca es **un** `WEB007`, en su `#import`, que dice por qué, y
`deniedReasons` distingue dos casos:

- **nunca** — `sistema` (archivos, procesos, rutas): el playground no los
  tiene. No es una carencia del codegen;
- **todavía no** — `text`, `array`, `collections`, `d_types`, `mem`: el target
  no sabe bajarlas. Cuando sepa, se añaden a `PLAYGROUND_UNITS`.

La lista es unidad a unidad, sin comodines: una unidad nueva de un paquete
permitido nace denegada. Un nombre de perfil que no existe es un error (código
2), no el perfil por defecto (`chosenPolicy`): quien pidió `playground` y
recibe `web-v1` cree estar contenido. `unrestricted` existe para que las
pruebas del lector y del DCE trabajen con programas completos, no para
producción.

Para habilitar algo se deriva la política, sin editar el perfil base:

```ts
const conPunteros = withCapabilities(WEB_V1_POLICY, [Capability.POINTERS]);
const conMath = withUnits(WEB_V1_POLICY, [{ alias: "MATH", hostPrimitives: [] }]);
```

### Contención antes del DCE

La contención corre **antes** del DCE a propósito: si corriera después, el DCE
podría borrar la función que contenía la construcción no soportada, y el mismo
programa se aceptaría o se rechazaría según el nivel de optimización.

## El DCE

Corre sobre el HIR ya decodificado y contenido, antes del codegen, y devuelve
un módulo nuevo. Cuatro eliminaciones, todas conservadoras:

1. **declaraciones inalcanzables** desde las raíces (la entrada, las
   sentencias de módulo, los hooks, los nombres que usan otras unidades). En el
   web es lo que más pesa: una librería aporta su unidad entera y el programa
   usa tres funciones;
2. **código tras un terminador** (`return`/`break`/`continue`/`throw`);
3. **expresiones-sentencia sin efectos** (`x + 1;`);
4. **variables locales nunca leídas** con inicializador puro.

Se repite hasta punto fijo (con tope, `DEFAULT_MAX_ROUNDS`): borrar una
sentencia puede dejar muerta una variable, y borrar una función puede dejar
inalcanzable a otra; en la práctica converge en dos o tres rondas.

Lo que **no** hace: plegar condiciones constantes ni propagar copias (sería
otra pasada, con otras pruebas), ni **suponer pureza** (`isPure`). Toda llamada
es impura, y también todo lo que pueda despachar un hook de usuario: `v[i]` →
`__index__`, `a == b` entre nominales → `__eq__`, `cast<T>` con `__cast__`. Un
tipo ausente cuenta como no primitivo. Un DCE equivocado no "optimiza de más":
borra un `print`.

Otras decisiones conservadoras:

- **Raíces entre unidades por nombre** (`crossUnitRoots`): una llamada entre
  unidades es `stdp.println`, y saber a qué unidad pertenece exigiría rehacer
  el binding de imports que ya hizo la Semántica. Consecuencia asumida: dos
  funciones homónimas en unidades distintas (`__write__` está en `IO.stdp` y en
  `IO.stdpf`) se conservan juntas. Sobra código, no falta, que es el único lado
  por el que un DCE puede equivocarse.
- **Una librería sin raíces explícitas conserva todas sus funciones**: la
  visibilidad (`public`/`private`) no viaja en el HIR, y el único supuesto
  seguro es que cualquiera puede llamarse desde fuera.
- **Los hooks son raíces** (`keepHooks`): se despachan en runtime y la
  alcanzabilidad estática no los ve.
- **El destino de una asignación cuenta como lectura** (`collectUses`): borrar
  la variable y todas sus escrituras exigiría un análisis de flujo. Un nombre
  declarado en más de un scope del cuerpo tampoco se toca: sin resolución de
  scopes no se sabe a cuál pertenece cada lectura.
- **Anclas** (`isAnchor`): directivas, sentencias de módulo, `#extern` (lo
  revisa la política) y nodos malformados (que se reporten, no que
  desaparezcan) se conservan siempre.
- Una sentencia de módulo eliminada se va del árbol entera: un `Decl` con el
  nodo vacío la contención lo leería como `WEB901`. La tabla de símbolos
  acompaña al árbol (`pruneSymbols`): dejar el símbolo de una función borrada
  haría creer al codegen, o a un `--emit-hir` posterior, que existe.
- `cleanBlock` devuelve el mismo objeto si no hubo cambios, para no reconstruir
  árboles intactos.

## El WIR (y por qué no es el MIR)

El MIR es del backend **C++** (la VM de registros y, más adelante, el JIT): un
IR de **registros**, para una máquina de registros. WebAssembly es otra
máquina: una de **pila** con control de flujo **estructurado**. Dos objetivos
distintos piden dos IR distintos, y forzar uno solo habría dejado a los dos a
medias.

```
            HIR (protobuf)
           /              \
    MIR (C++)              WIR (TypeScript)
 registros, CFG            pila, control estructurado
      │                          │
 VM JIT / LLVM             wasm · js · wat
```

Que WASM sea de pila es la razón de la forma del WIR: una función no tiene
destinos, cada instrucción consume lo que hay encima y deja su resultado. Así
que `a + b * 2` **es** su recorrido en post-orden:

```wat
local.get $a   local.get $b   i64.const 2   i64.mul   i64.add
```

Por eso el WIR guarda las expresiones como **árbol tipado** (todo `WirExpr`
lleva su tipo; en el HIR `restype` puede faltar): emitir es recorrerlo, sin
registros, sin temporales y sin decidir nada. Aplanarlo a tripletas como haría
un MIR solo serviría para tener que reconstruirlo. Y por eso las sentencias son
también un árbol (`if`, `while` con `break`/`continue`), no bloques básicos:
WASM solo admite `block`/`loop`/`if` anidados con salidas a etiquetas, y un IR
de CFG obligaría a reconstruir la estructura al emitir (*relooping*). Los
bucles de suriaX son estructurados de origen, y esa forma se conserva de punta
a punta.

Lo que el lowering resuelve de una vez, para todos los emisores:

| HIR | WIR |
|---|---|
| nombres y scopes | índices de local (parámetros primero, como WASM) |
| tipos nominales | `i32` / `i64` / `f64` |
| llamadas por nombre | índices de función |
| librería `IO` | primitivas del host (`__write__`…) |
| `restype` opcional | tipo resuelto en **todo** nodo |

Después del lowering no queda nada que decidir: cada emisor es una traducción
mecánica. De ahí salen el **binario `.wasm`**, un **módulo JS host** que lo
embebe en base64 y lo instancia, el **WAT** legible y una vista legible del
WIR. El **backend JS puro** sale del mismo WIR, así que tiene que dar
exactamente el mismo resultado: la suite ejecuta los dos y compara.

Algunas variantes del WIR que existen por una razón concreta:

- `seq`: varias expresiones en orden, el valor es el de la última. Así se
  imprime un f-string (ver más abajo). En una máquina de pila es concatenar el
  código de cada una; en JS, el operador coma.
- `logical`: `and`/`or` de cortocircuito. No es un `binary`: el lado derecho
  solo se evalúa si hace falta, y eso en una máquina de pila no es una
  instrucción sino un `if` con resultado.
- `convert`: `cast<T>` entre numéricos. No es un `unary` (un unario devuelve el
  tipo de su operando) y lleva el tipo de origen porque la instrucción depende
  de los dos (`i64 -> f64` no es `f64 -> i64`); reconstruirlo en el emisor
  sería adivinar lo que el lowering ya sabía.
- `WirGlobal.mutable`: WebAssembly lo lleva en el binario y una global
  inmutable no admite `global.set`, así que un `const` del programa se vuelve un
  `const` del módulo y el validador lo hace cumplir.

## El lowering (`lower.ts`)

Es la única fase del target web que toma decisiones. Lo que no cabe en el
alcance del codegen no se traduce "como se pueda": se rechaza con un `WEB1xx`
en su línea y columna, y no se emite nada.

**Alcance**: variables (locales y de módulo), aritmética, comparaciones,
llamadas, `if`/`else`/`else if`, `while` con `break`/`continue`,
`and`/`or`/`not`, `match`, `cast` entre numéricos, `enum` sin payload, `str`
constante como valor, e impresión. Fuera, y por qué: `struct` y punteros (harían
falta memoria lineal y un asignador, y el target web se declaró sin gestión de
memoria), `try`/`catch`/`throw` (necesitan una representación del error), toda
cadena calculada (pide un runtime de cadenas), `byte` (sería un `i32`
enmascarado; se rechaza con su nombre) y un `__cast__` de usuario (es una
llamada, no un cambio de representación).

### Unidades, nombres y orden

- **Nivel de módulo**: suriaX permite código suelto fuera de `main`. El
  intérprete lo ejecuta antes de la entrada; aquí se agrupa en una función
  sintética `__module_init` que el host llama primero. Librerías primero y el
  main al final, el mismo orden que sigue el intérprete: que los dos
  inicialicen igual es lo que hace comparables sus salidas.
- **Bindings**: cómo un nombre local de una unidad llega a otra unidad o a una
  función es la resolución que la Semántica ya hizo y que viaja en el HIR
  (`ImportDirective.binding`/`unit`, `FromDirective`). Aquí se lee, no se
  re-decide: es la misma regla que `_run_module_level` del intérprete
  (nombre local = `binding || alias || lib`, unidad = `unit || lib`; un `#from`
  cuyo miembro es una unidad liga el submódulo). Dos consumidores que ligan
  nombres distintos ejecutan programas distintos.
- **Precedencia**: un nombre pelado se busca primero en la propia unidad (una
  función propia gana sobre lo importado, como en el frontend), luego en lo
  que trajo un `#from`. Una **variable** gana al import homónimo: en
  `var int stdp = 3; stdp.println(...)` hay un acceso a miembro sobre un
  entero, que el intérprete rechaza con `RT011`; resolver el módulo igual haría
  que el mismo programa hiciera cosas distintas según quién lo corriera.
- **Nombres cualificados**: las funciones de una librería van al WIR como
  `math.basic.add`. Dos unidades pueden declarar `max`, el nombre acaba siendo
  el de un export de WebAssembly y repetirlo produce un módulo inválido. Un
  identificador de suriaX no puede llevar `.`, así que cualificar basta para no
  chocar nunca con un nombre del usuario.
- El índice de funciones de **todas** las unidades se construye antes de bajar
  ningún cuerpo: una función puede llamar a otra declarada más abajo o en otra
  unidad. La entrada es siempre la `main` de la unidad principal: una librería
  puede traer la suya sin cambiar qué programa se ejecuta.

### Locales y globales

- Un solo marco (`#frame`) con parámetros primero y variables después, en un
  solo espacio de índices, que es como los numera WebAssembly (`local.get 0` es
  el primer parámetro): mantener dos listas y sumar el offset a mano es el
  desajuste clásico.
- WASM no tiene scopes: dos `var x` en bloques distintos son dos locales
  distintos (`#declareLocal`) y el scope decide cuál ve cada uso. El
  inicializador se baja antes de declarar el local: en `var int x = x` la `x`
  de la derecha es la de fuera.
- **Los locales se inicializan explícitamente.** WASM pone a cero los locales
  al entrar en la función, pero un `var` declarado dentro de un bucle se
  declara en cada vuelta: sin un `local.set` conservaría el valor de la
  iteración anterior. Una `str` sin inicializador interna `""` en vez de usar
  el índice 0, que es la primera constante del programa, no la vacía.
- **Una variable de módulo es una global de WASM**, no un local de
  `__module_init`: un local muere con su función y ninguna otra la vería. El
  valor inicial de una global tiene que ser una constante: si lo es, se pone
  ahí; si es una expresión (`const int DOBLE = BASE * 2`), la global arranca a
  cero, sale mutable, y `__module_init` le asigna el valor, que es lo que hace
  el intérprete al ejecutar esa sentencia. Un `const` con valor constante sale
  inmutable en el binario.

### Enums y `match`

Un `enum` **sin payload es un entero con nombre**: `Color.VERDE` es una
constante y el único acceso a miembro que se traduce (el acceso a un campo de
struct sería una lectura de memoria). El valor es el explícito (`ROJO = 10`) o
el siguiente al anterior empezando en cero, la regla de C que el lenguaje ya
documenta; recalcularla es inevitable porque el HIR solo guarda el `Expr` del
explícito. Un enum **con payload** (`Numero(int)`) es un tipo suma y no se
traduce: representarlo como entero perdería el dato.

`match` baja a una cadena de `if / else if`, no a un `br_table`: `br_table` es
denso —una entrada por cada valor entre el mínimo y el máximo— y
`ROJO = 1, AZUL = 400` generaría cuatrocientas entradas para tres casos. El
sujeto se evalúa **una vez** y se guarda en un local (`match$N`, no escribible
en suriaX porque `match` es palabra reservada): sin él, `match (siguiente())`
llamaría a `siguiente` una vez por caso. Es el único local que el lowering
inventa. No se añade caso por defecto: la exhaustividad la comprueba la
Semántica (`SEM030`), y un `match` no exhaustivo no hace nada, igual que en el
intérprete. Un `match` sobre `float` se rechaza: comparar floats por igualdad
es una trampa que ningún `match` del lenguaje necesita.

### Cadenas

Una **cadena constante es el índice de su constante**, no un puntero: así cabe
en una variable, en un parámetro y en un retorno sin memoria dinámica (un `i32`
más). Las constantes se internan por texto, de modo que `==` contesta bien; el
**orden** (`a < b`) no, porque los índices van por orden de aparición y no
alfabético, y por eso se rechaza. Concatenar (`a + b`) o fabricar una
(`cast<str>(7)`, que con índices daría la constante número 7) necesita un
runtime de cadenas —memoria dinámica y concatenación— y da `WEB102` con su
posición. Emitir una suma de índices habría dado un número que parece una
cadena y no lo es: un error mudo.

### Imprimir

`stdp.println("…")` no compila el cuerpo de la librería (esa unidad es del
host): se traduce con la tabla `IO_INTRINSICS`, la fuente única de esa
correspondencia (`newline` es toda la diferencia entre `print` y `println`).

`stdp.println(f"total {x}")` funciona sin construir una cadena: el f-string se
convierte en una **secuencia de escrituras** (`seq`) —texto literal, valor,
texto literal— y cada valor va a la primitiva del host de su **tipo de
suriaX** (`__write_int__`, `__write_float__`, `__write_bool__`,
`__write_char__`, `__write_str__`), que es quien lo formatea. Se mira el tipo
de suriaX y no el del WIR porque `bool` y `char` son los dos `i32`, y el host
tiene que escribir `true`, no `1`. Un `char` es un code point (`codePointAt`,
no la unidad UTF-16) y cabe entero en un `i32`. Un texto constante va al data
segment y se escribe con `__write__(offset, longitud)`, el contrato de
`stdlib/io/stdp.libsrx`; una cadena guardada en una variable se escribe por su
índice con `__write_str__`, porque una variable no puede llevar dos números.

Los textos contiguos se funden antes de emitir, así que `println("hola")` es
**una** escritura de `"hola\n"` y un f-string no paga una llamada por
segmento. La fusión va en el lowering y no en los emisores porque es una
propiedad del programa, no del target. Las primitivas del host se declaran solo
si se usan, en orden de primer uso (`#hostIndex`): un programa que solo imprime
literales importa una función, no cinco, y ningún embebedor tiene que aportar
cinco funciones para un `println("hola")`. El objeto de imports va por nombre,
así que el orden no le afecta.

### Formatear en el host

Formatear en WebAssembly habría exigido escribir a mano la conversión de
`double` a texto con las reglas de CPython (representación más corta que hace
round-trip, punto decimal siempre presente en notación fija, exponente de al
menos dos dígitos): mucho código en WASM crudo para reproducir algo que el host
ya sabe hacer, y una diferencia de un dígito rompe la comparación con el
intérprete. Con el formateo en el host hay **un solo sitio** que decide cómo se
ve un valor, `FORMAT_RUNTIME` en `runtime.ts`, compartido por el backend JS y
el host del WASM. Se incrusta como texto en los dos artefactos, y no como
funciones importables, para que los artefactos sean autocontenidos.

### Otras decisiones

- **`and`/`or` cortocircuitan de verdad**: traducirlos a `i32.and` evaluaría
  siempre los dos lados y `a() and b()` se comportaría distinto que en el
  intérprete. Por eso no están en `BINARY_OPS` y bajan a `logical`.
- **La condición de un `if`/`while` tiene que ser `i32`** o el binario no
  valida. La Semántica ya exige `bool`, así que es defensa en profundidad, pero
  un diagnóstico con posición es mucho mejor que un módulo que el navegador
  rechaza con un offset de bytes. Igual con `break`/`continue` fuera de un
  bucle: sin bucle no hay etiqueta a la que saltar.
- **`int` es `i64` de verdad** (y `BigInt` en el backend JS): `9007199254740992 + 1`
  da el valor exacto en los dos.
- **`float` → `int` satura** (`i64.trunc_sat_f64_s`): el `trunc` que trapea
  aborta el módulo entero ante un NaN o un valor fuera de rango, y un `cast` no
  debería poder matar al programa. El backend JS hace lo mismo a mano.
- Las regiones no aparecen porque se retiraron del lenguaje: el target web no
  conoce el modelo de memoria, recibe el HIR ya resuelto.

## Los emisores

### WASM (`wasm.ts`)

Escribe el módulo a mano, sección por sección: un ensamblador de WebAssembly de
terceros pesa más que todo este backend, y su superficie útil aquí cabe en un
archivo. El formato está fijado por la especificación.

```
  magic "\0asm" · versión 1
  1 type     · las firmas (deduplicadas)
  2 import   · las primitivas del host que se usan
  3 function · qué firma tiene cada función
  5 memory   · las páginas que ocupan las cadenas, si hay
  6 global   · las variables de módulo
  7 export   · "memory" y cada función
 10 code     · los cuerpos
 11 data     · las constantes de cadena
```

- Emitir una expresión es su post-orden: primero los operandos, luego el
  opcode.
- WASM no salta a nombres sino a **profundidades relativas**: `br 0` sale de la
  construcción más interna. Como `break` y `continue` pueden estar dentro de
  varios `if`, la profundidad no se escribe a mano: el emisor lleva una pila de
  etiquetas (`Label`) y la calcula (`depthTo`).
- **`while` usa `block` + `loop`**: el `block` externo es el destino de
  `break` y el `loop` el de `continue`.
- `a and b` es "si a, b; si no, 0" y `a or b` "si a, 1; si no, b", en un `if`
  con blocktype `i32`.
- Toda función deja en la pila su tipo de retorno: si el cuerpo no termina en
  `return` (`fn f() -> int { }`, que la Semántica permite), se añade el cero,
  como hace el intérprete.
- La negación entera es `0 - x`: WASM no tiene `i64.neg`.

Los tres emisores (`wasm.ts`, `js.ts`, `wat.ts`) y la vista legible llevan una
**guarda de exhaustividad** (`satisfies never` en el `default`): si el WIR gana
una variante y algún emisor no la traduce, no compila. Sin ella, un `switch` de
casos `void` la ignora en silencio y el binario sale mal formado, que es lo que
pasaría con una variante nueva como `logical`.

### JS (`js.ts`)

Dos motivos para tenerlo:

1. **es el oráculo del backend WASM**: los dos salen del mismo WIR, así que
   tienen que dar exactamente el mismo resultado; la suite ejecuta ambos y
   compara. Cuando difieren, el culpable es un emisor, no el lowering;
2. **cubre lo que WASM aún no**: JS ya trae GC y cadenas, así que el día que el
   subconjunto crezca con ellas el backend JS las tendrá antes.

Fidelidad: el `int` de suriaX es de 64 bits, en JS `BigInt`, y como WASM
envuelve al desbordar, cada operación entera se cierra con `BigInt.asIntN(64,
…)`. Sin eso, los dos backends discreparían en cuanto un programa desbordara,
el fallo clásico de los transpiladores a JS. Las comparaciones devuelven
`0`/`1` y las condiciones se comparan con `!== 0`, como en WASM, en vez de
depender de la veracidad de JS. `__truncSat` reproduce `i64.trunc_sat_f64_s`:
`BigInt(Infinity)` lanzaría y el programa moriría donde el WASM seguiría con
`INT64_MAX`.

En JS no hay memoria lineal: el texto de un `__write__(offset, len)` se
resuelve al generar, mirando el data segment (`hostText`). Las funciones se
nombran internamente con su índice (`funcName`), porque `jsName` colapsa los
puntos y podría sanear dos nombres distintos al mismo; se exportan por el
nombre saneado, como el WASM, para comparar función a función, y si dos se
sanean igual solo se exporta la primera. Un `const` del programa sale como
`let`: la reasignación ya la rechazó el compilador.

`emitHostModule` produce el artefacto final del target: un módulo ES que
embebe el WASM en base64 (`toBase64`, sin `btoa` ni `Buffer`) y lo ejecuta. Es
autosuficiente, así que vale igual en el navegador, en node o guardado en un
archivo.

### WAT y la vista legible

`wat.ts` es el artefacto **legible** del WebAssembly: responde "¿en qué se
convirtió mi programa?" y hace evidente el carácter de pila (cada línea empuja
o consume). Es WAT válido, pero no se ensambla: el binario que se ejecuta lo
produce `wasm.ts`, una sola fuente de verdad para la ejecución. Por eso el WAT
anota el destino de `break`/`continue` por nombre (`$salida`, `$cuerpo`) y no
por profundidad.

`pretty.ts` responde la otra pregunta: qué hace el programa. El `.wat` dice qué
instrucción va después de cuál, que es lo que uno mira cuando sospecha del
emisor, pero obliga a reconstruir cada expresión desde su post-orden. Esta
vista sale del mismo WIR, con las expresiones en línea y los operadores como se
escriben en suriaX; es el equivalente, para esta IR, de `compiler/hir/pretty/`
para el HIR.

## Diagnósticos

Cada regla tiene un código estable, un mensaje accionable y una posición.
Ninguna fase lanza por construcciones del programa: **acumulan** en un
`DiagnosticBag` y devuelven `(resultado | null, diagnósticos)`. Solo los bytes
corruptos lanzan (`HIRLoadError`, `LinkError`), porque ahí no hay programa del
que hablar. La forma del objeto es la misma que `CompilerError.to_dict()` del
frontend Python, así que el canal en vivo del LSP puede mezclar diagnósticos
del compilador y del target web sin traducir nada.

## Pruebas

```bash
node --test test/web/*.test.ts      # desde la raíz
cd web && tsc --noEmit               # verificación de tipos
python test/main.py unit/test_web_backend e2e/test_web_wasm e2e/test_playground
```

Tres niveles, y cada uno cubre lo que los otros no:

1. **`test/web/`**: el lector contra `.phir` reales, la ida y vuelta del
   re-serializador, la contención, el DCE y el codegen **ejecutando** lo que
   genera: el propio motor de WebAssembly es el mejor validador de un binario
   (si está mal formado, no instancia), y un `deepEqual` sobre bytes no
   distingue las mil formas de equivocarse. Cada programa se ejecuta por WASM y
   por JS y se comparan.
2. **`test/unit/test_web_backend.py`**: engancha la suite de TS a la del repo,
   valida el re-serializador contra el `google.protobuf` real y comprueba que
   los enums de `schema.ts` copian los del `.proto`.
3. **`test/e2e/test_web_wasm.py`**: prueba **diferencial**: el mismo programa
   ejecutado por el intérprete, por el WebAssembly y por el JS tiene que dar la
   misma salida y el mismo valor.

Los `.phir` de `test/web/fixtures/` son **bytes reales** emitidos por el
compilador a partir de los `.srcx` de la misma carpeta; se regeneran con
`python compiler/main.py <x>.srcx --emit-hir <x>.phir` (`calc_v1.phir`, con
`--hir-schema 1`, ver `schema_v1.test.ts`). Probar el lector solo contra un
codificador propio no demostraría nada: los fixtures son la prueba de que
entiende el formato de verdad. El `Writer` de `test/web/helpers.ts` sirve para
lo que el frontend no emite: un `oneof` vacío, bytes truncados, un
`schema_version` futuro, o casos que exigirían un `.libsrx` entero.
