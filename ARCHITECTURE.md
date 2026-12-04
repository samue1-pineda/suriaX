# Arquitectura de suriaX

Este documento describe el **pipeline interno** del compilador y cómo se
reparte entre los mundos del proyecto: el **frontend en Python**, el
**backend C++** y el **target web (WebAssembly)**. El objetivo educativo del
lenguaje —ver qué entrega cada etapa— hace que estas fronteras sean
explícitas.

> status: **arquitectura general definida**. El frontend, el HIR y el
> intérprete están completos; el target web ejecuta un subconjunto del
> lenguaje; el backend C++ (`backend/`) lee el HIR, lo baja a **MIR** y lo
> ejecuta en una **VM de registros** con verificación de propiedad. El
> compilador escrito en suriaX (la V1, `selfhost/`) se compiló a sí mismo con
> resultados idénticos a los de la V0 (el punto fijo, en la 0.4.0); hoy está
> atrasado respecto del lenguaje de la 0.4.1 y el punto fijo está roto hasta
> que se ponga al día. Falta el JIT y
> cualquier artefacto nativo. Lo que falla en la versión vigente está en
> [c_errorstfix.md](c_errorstfix.md).

## Mapa del repositorio

La organización sigue a rustc (un paquete por responsabilidad del
compilador) y a LLVM (documentación, herramientas y pruebas).

| Carpeta | Qué contiene |
|---|---|
| `compiler/` | El compilador de referencia (la V0, en Python), un paquete por responsabilidad: `suriax_lexer`, `suriax_parse`, `suriax_ast`, `suriax_sema`, `suriax_hir`, `suriax_linker`, `suriax_errors`, `suriax_htims`, `suriax_driver`, `suriax_cli` y `suriax_config`. La entrada es `compiler/main.py`. |
| `runtime/` | El intérprete del HIR, la memoria nativa y el puente a C++. |
| `backend/` | La VM en C++: lector del HIR, MIR (`src/mir/`), VM (`src/vm/`) y la herramienta `suriax-hir`. |
| `web/` | El target web (TypeScript): HIR → WIR → WebAssembly. |
| `stdlib/` | La librería estándar, escrita en suriaX. |
| `selfhost/` | La V1 (el compilador escrito en suriaX) y `selfhost/seed/`, la V2 en `.phir`. |
| `tools/` | Lo que usa quien programa en suriaX: el comando `suri` y el playground. |
| `utils/` | Herramientas internas: el diferencial, los bancos de medida, las sondas y el generador del modelo C++ del HIR. |
| `test/` | Las pruebas (`python test/main.py`), con los fallos conocidos en `test/known_issues/`. |
| `docs/` | La documentación (Sphinx): la referencia del lenguaje y de la librería, el uso y, en `docs/source/internals/`, cómo está hecho cada componente y la guía de desarrollo. |
| `cmake/` | Los módulos de CMake del lado nativo. |

## Visión general del pipeline

```mermaid
graph TD

subgraph Python_Frontend [Python: frontend]
direction TB
HTIMS-->SR
SR[source_reader]-->lexer;
lexer-->parser;
parser-->AST;
AST-->Typed_AST[AST-tipado];
Typed_AST-->semantic[semántica]
semantic-->HIR(HIR · protobuf)
end

subgraph HIR_consumers [consumidores del HIR]
HIR --> interpreter[intérprete tree-walk]
HIR --> HIR_cpp[lector C++]
HIR --> HIR_web[lector TypeScript]
end

subgraph Cpp_backend [backend C++]
HIR_cpp --> MIR[MIR · registros, CFG]
MIR --> lowering
lowering --> VM_JIT[VM de registros / JIT]
VM_JIT --> nativo[.o / .exe]
end

subgraph Web_target [target web · TypeScript]
HIR_web --> contencion[contención]
contencion --> DCE[OPT1]
DCE --> WIR[WIR · pila, estructurado]
WIR --> wasm[.wasm]
WIR --> js[módulo JS host]
WIR --> wat[.wat legible]
end

subgraph decoupled [sistemas transversales]
type_system[sistema de tipos] -.-> Typed_AST
type_system -.-> semantic
type_system -.-> HIR
runtime[runtime] --> memory_logic[logic_mem · C++]
memory_logic -.-> pybind11
pybind11 -.-> interpreter
memory_logic -.-> MIR
end
```

## La frontera: compilador y tooling (suriniX)

Dos productos conviven en este repositorio y conviene no mezclarlos: el
**compilador** —que convierte un `.srcx` en artefactos— y el **tooling**, que
es todo lo que rodea a esa operación (pedirla desde una terminal, decidir
dónde van los volcados, enseñarla en una página). El tooling se llama
**suriniX** y todavía no tiene repositorio propio.

| | qué es | quién |
|---|---|---|
| **Compilador** | fuente -> artefactos | `compiler/suriax_{lexer,parse,ast,sema,hir,linker,errors,htims,driver}/`, `runtime/`, `backend/`, `web/`, `stdlib/` |
| **suriniX** | todo lo que rodea a compilar | `tools/suri/` (el comando), `compiler/suriax_cli/` (argparse y formato de terminal), `compiler/suriax_config/` (el `.suriaX_config.yaml`, los logs, los volcados y la caché de build), `tools/playground/`, `tooling/` (el servidor de lenguaje y la extensión de VS Code, fuera del repositorio) |

**La dirección de la dependencia es una sola: suriniX conoce al compilador, y
el compilador no conoce a suriniX.** Un compilador que sabe formatear para una
terminal o que lee el yaml del proyecto no se puede embeber en un editor, en
un servidor ni en otra herramienta sin arrastrar esas decisiones. `compiler/suriax_driver/`
se queda del lado del compilador porque es su API —*el compilador como
librería*—, no una herramienta sobre él.

Hoy la frontera se cruza en **un solo sitio**, y está anotado como tal:
`compiler/suriax_driver/pipeline/tooling_bridge.py` importa `config/` (el resto del
paquete toma `compilerconfig` de ese archivo). Cerrarlo significa que el driver
reciba la configuración ya cargada y un destino para sus volcados en vez de ir
a buscarlos, que es el trabajo pendiente de la separación.

Que no se cruce en ningún sitio más lo comprueba
`test/unit/test_frontera_tooling.py` sobre el código fuente, igual que la
frontera de `compiler/suriax_htims/` (que no puede importar `compiler/`). La lista de cruces
conocidos solo puede ENCOGER: añadir uno nuevo rompe la prueba.

## El entrypoint: `cli/` y `driver/`

El compilador se invoca hoy por línea de comandos y mañana por suriniX
(`suri run --args`), así que **pedir** y **compilar** están separados:

| Paquete | Responsabilidad |
|---------|-----------------|
| [`compiler/suriax_cli/`](compiler/suriax_cli/) | Qué se pide (`argparse`), cómo se muestra (hechos a stdout, diagnósticos a stderr) y con qué código termina el proceso. |
| [`compiler/suriax_driver/`](compiler/suriax_driver/) | El compilador **como librería**: compila y ejecuta sin terminal. `compile_source()` devuelve un `CompileResult` (métricas, artefactos, diagnósticos, tiempos) y no imprime nada; lo que quiera contar sale por un `Reporter` que pasa el llamador. |

`compiler/main.py` solo prepara `sys.path` y cede el control. La frontera existe
para que suriniX reutilice el pipeline entero en vez de invocar al proceso o
reimplementarlo, y para que ejecutar sea una decisión del llamador: el driver
deja el `.phir` y dice si el target lo pide, pero no lo lanza.

El segundo consumidor de esa frontera ya existe: [`tools/playground/`](tools/playground/README.md),
la página que enseña **cada fase** sobre el código de quien la visita. Pide los
artefactos con `driver/artifacts.collect()` y no analiza nada por su cuenta —
reimplementar el frontend en TypeScript para que corriera en el navegador
habría sido un segundo compilador que mantener sincronizado con este.

## Frontend (Python)

| Fase | Entrada → Salida | Responsabilidad |
|------|------------------|-----------------|
| **HTIMS** | proyecto → `ExtensionSet` | Capa **previa al léxico**: descubre y valida las extensiones del proyecto (`extends.srcx` + `extensions:` del yaml) para que el vocabulario de hooks pueda declararlo el usuario. Vive en [compiler/suriax_htims/](compiler/suriax_htims/readme.md); no importa nada del frontend y nunca ejecuta el `.py` del usuario. |
| **source_reader** | bytes → `str` Unicode | Decodifica UTF-8 (una vez), normaliza saltos de línea. No tokeniza. |
| **Lexer** | `str` → `list[Token]` | Tokeniza en una pasada; salta comentarios; reconoce f-strings (`f"..."`, única forma con interpolación) y el bloque crudo `#extern cpp{}`. Termina en `EOF`. Recupera ante caracteres inválidos en vez de abortar. |
| **Parser** | `list[Token]` → AST | Descenso recursivo + Pratt para expresiones. Recuperación en modo pánico: ante un error anota y resincroniza, así un fallo no oculta los demás. |
| **AST-tipado** | AST → AST con tipos | Anota el `restype` de **toda** expresión (sistema **estático, fuerte y nominal**). |
| **Semántica** | AST-tipado → AST validado | Símbolos y scopes, visibilidad, reglas de punteros y `mutable`/`const`, move-semantics, enlace de hooks, resolución de librerías `.libsrx`. |
| **HIR (protobuf)** | AST validado → `.phir` | Representación intermedia **serializada**, frontera única hacia todos los backends. Ver [docs/source/internals/hir.md](docs/source/internals/hir.md) y [PROTOBUF_BRIDGE.md](compiler/suriax_hir/PROTOBUF_BRIDGE.md). |

El **linker de librerías** (`compiler/suriax_linker/`) resuelve `#import`/`#from`
contra archivos `.libsrx` y paquetes, con caché por ruta. Cada unidad compila
a **su propio `.phir`**; el módulo principal solo las referencia.

## El compilador escrito en suriaX (la V1)

[`src/`](selfhost/readme.md) es el MISMO frontend reescrito en suriaX: lexer,
parser, Semántica (tipos, símbolos, propiedad, genéricos, métodos,
excepciones), linker y emisor del HIR. La V0 lo compila a `.phir` y la VM lo
ejecuta. Su contrato es producir el MISMO `.phir`, byte a byte, que la V0:
qué emite la V0 y por qué está escrito regla por regla en
[`selfhost/hir/contrato.md`](selfhost/hir/contrato.md).

Se verifica en dos niveles: un corpus de programas y proyectos que la V0 y la
V1 compilan por igual (`test/bootstrap/test_bootstrap_v1.py`) y el **punto
fijo** (`test/bootstrap/test_punto_fijo.py`): la V1 compila su propio fuente
—30 unidades, ella y cada librería que importa— igual que la V0, y la V1
compilada por sí misma vuelve a dar lo mismo. Eso se alcanzó en la 0.4.0;
hoy la V1 no lee la sintaxis nueva que ya usa la librería estándar y las dos
pruebas fallan (ver [c_errorstfix.md](c_errorstfix.md), sección 3).

El plan de versiones: la **V1** no optimiza (su meta es la identidad con la
V0); la **V2** es la reproducción estable del autocompilado; la **V3**, el
compilador optimizado, que puede divergir porque las anteriores fijan la
referencia contra la que se compara.

## El sistema de tipos

No es una fase: es **transversal**. Opera sobre el AST, el AST-tipado y la
semántica, y enriquece una tabla de símbolos persistente que viaja serializada
dentro del HIR.

- **Estático y fuerte**: los tipos se resuelven en compilación y no hay
  coerciones implícitas. La **única** vía de conversión es `cast<T>(x)`:
  nativa entre primitivos, o el hook `__cast__` cuando hay un tipo nominal
  de por medio (un tipo puede declarar varias conversiones; viajan en
  `SymbolTable.casts`).
- **Nominal**: dos structs con los mismos campos son tipos distintos. La
  identidad es el nombre, no la forma.
- **Reglas de punteros en el tipo**: `ptr mutable T` (escribible a través del
  puntero) y `ptr T` (solo lectura) son tipos **distintos**; la única
  coerción segura es *soltar* mutabilidad, nunca ganarla.
- **Nullable** (`T?`) y **`error T`** (unión valor-o-error, transparente en la
  ruta de éxito: el fallo viaja por `throw`/`catch`).
- **`type` es un tipo de primera clase** (metatipo): una función puede
  devolver un tipo, y `const type int8;` declara un nominal opaco cuyo layout
  aportan sus hooks o el backend.

> **Sin inferencia, por decisión.** El paradigma declarado (ver
> [ROADMAP.md](ROADMAP.md)) es tipado estático, fuerte y nominal **sin
> inferencia**: variables, parámetros y retornos se anotan siempre. Se
> descartó Hindley-Milner por su complejidad, su choque con el modelo de
> memoria y su distancia del objetivo educativo.
> Lo que sí hay es la **deducción** de los argumentos de tipo de una llamada
> genérica (`mayor(3, 9)`), que lee el tipo ya escrito en el argumento, como
> los templates de C++.

## El puente: HIR en protobuf

La frontera hacia **todos** los backends es un HIR serializado en protobuf:

- mantiene el contexto semántico persistente (tabla de símbolos con tipos,
  mutabilidad, hooks y conversiones) a través de las IR;
- desacopla el frontend de los backends mediante `schema_version`, con
  **fail-fast**: un lector rechaza una versión que no conoce en vez de
  malinterpretarla;
- permite que cada consumidor reconstruya el contexto que necesita sin
  reimplementar el frontend.

**Alcance v1**: las construcciones de región (`region`, `new`/`delete`,
`in region`, `x at r`) nunca viajaron — se rechazaban con `HIR005` y sus tags
quedaron `reserved`. Retiradas del lenguaje en v0.2.0, los tags siguen
reservados. Move-semantics sí viaja (`MoveStmt`, `Symbol.moved_at`).

## Backend C++ (en construcción)

> El target nativo es una **VM con JIT**, no LLVM. La generación de LLVM IR
> está fuera del plan: el MIR ya es un IR de registros con CFG, y meter LLVM
> en medio añadía una dependencia enorme y un segundo modelo de máquina antes
> de tener el primero funcionando. Nada del compilador detecta ni usa LLVM.

Vive en [`backend/`](backend/README.md) y se construye con el mismo CMake de
la raíz (`cmake --build build --target suriax-hir`). Solo necesita CMake y un
compilador de C++20: lee el `.phir` con su propio decodificador, sin
protobuf. El frontend en Python no depende de este lado.

| Fase | Entrada → Salida | Responsabilidad |
|------|------------------|-----------------|
| **Lector HIR** ✅ | `.phir` → `Module` + índices | Valida `schema_version` fail-fast, reconstruye la tabla de símbolos, liga las N unidades y recorre el árbol con un `switch` exhaustivo por `oneof`. Sus dos vistas (`--pretty`, `--summary`) son **byte-idénticas** a las de Python: eso convierte `test/backend/test_backend_cpp_*.py` en un diferencial entre consumidores. |
| **Resolución** ✅ | `Image` → funciones resueltas | Cada función con sus slots, a qué se resuelve cada llamada y qué destruye cada bloque (`--resolve`). Falla si queda una llamada sin resolver. |
| **MIR lowering** ✅ | HIR → **MIR** | IR de **registros virtuales** con control de flujo explícito (bloques con terminador). Los locales viven en el marco (`LoadLocal`/`StoreLocal`), los structs son handles con campos por índice y un `throw` es una arista del grafo. Lo que no sabe bajar lo nombra con su posición (hoy: lo que añadió la 0.4.1, con `VM001`–`VM005`: ver [c_errorstfix.md](c_errorstfix.md), sección 1). Ver [docs/source/internals/mir.md](docs/source/internals/mir.md). |
| **Verificación de propiedad** ✅ | MIR → hallazgos | Análisis de flujo hacia adelante sobre el CFG: uso tras `move` por **todos** los caminos que llegan a un punto (`--mir`). Los préstamos se siguen dentro de un bloque; entre bloques, todavía no. |
| **VM** ✅ | MIR → ejecución | Intérprete de **registros** del MIR (`--run`), con la MISMA semántica que el intérprete de Python (enteros de 64 bits que envuelven, división que trunca). Lo comprueba un diferencial. Límites para máquinas modestas: `--pasos N` y `--memoria-max` (la memoria del programa; `RT023`). |
| **JIT** | MIR → código de máquina | Pendiente. La VM es su requisito, no su sustituto. |
| **Targets / Linker** | → `.exe` / `.o` | Pendiente. Según `compilerconfig`: `IS_WIN32` → `.exe`, `IS_LINUX` → `.o`. |

## Target web (WebAssembly)

Consume el **mismo `.phir`** y baja a WebAssembly **sin pasar por LLVM**. Vive
en [`web/`](web/), en TypeScript y sin dependencias. Ver
[web/README.md](web/README.md).

| Fase | Entrada → Salida | Responsabilidad |
|------|------------------|-----------------|
| **Lector / escritor** | `.phir` ↔ `Module` | Decodificador propio del wire-format de protobuf (y su inverso, para cachear el HIR ya optimizado). Mismo fail-fast de esquema. |
| **Linker de unidades** | `.phir` + librerías → `Image` | Espejo del module linker del intérprete: índices de hooks, casts y dunders. |
| **Contención** | `Image` → diagnósticos `WEB0xx` | Qué **no puede** ejecutar el web hoy (punteros, `free`, `#extern cpp`, hooks de memoria, `move`, librerías fuera de la allowlist). Es una política declarada, no `if`s dispersos. |
| **DCE** | `Image` → `Image` | Elimina declaraciones inalcanzables, código tras un terminador, expresiones sin efectos y variables muertas. |
| **Lowering a WIR** | HIR → **WIR** | Nombres→índices, tipos nominales→`i32`/`i64`/`f64`, librería `IO`→intrínsecos del host. Lo no traducible da `WEB1xx` con posición. |
| **Emisores** | WIR → artefactos | `.wasm` (binario escrito a mano), módulo **JS host** que lo embebe y ejecuta, y `.wat` legible. |

### Por qué el WIR no es el MIR

Son **dos máquinas objetivo distintas**:

- el **MIR** es de C++ y apunta a una máquina de **registros** (la VM/JIT):
  IR de registros con grafo de control de flujo;
- el **WIR** es de WebAssembly, que es una máquina de **pila** con control de
  flujo **estructurado** (`block`/`loop`/`if` anidados, sin saltos
  arbitrarios).

En una máquina de pila el código de una expresión **es su post-orden**, así
que el WIR guarda expresiones como árbol tipado y emitir es recorrerlo: sin
registros, sin temporales. Y como WASM no admite saltos arbitrarios, un IR de
bloques básicos obligaría a reconstruir la estructura al emitir (*relooping*).
Forzar un solo IR para las dos máquinas habría dejado a las dos a medias.

## Runtime

El **runtime** es independiente del target y lo comparten los backends:

- **`runtime/logic_mem/`** — administrador de memoria lógica en **C++ puro**
  (`include/mem_core.hpp`): celdas con máquina de estados `LIVE/MOVED/FREED`,
  handles monotónicos y **códigos de estado** en vez de excepciones (no acopla
  el ABI). Es lo que enlazará la VM/JIT directamente.
- **`runtime/logic_mem/cxx_entry.cpp`** — adaptador **pybind11** (módulo
  `memory_c`): convierte objetos de Python ↔ `Value` y guarda lo no primitivo
  en un *extern store* propio, para que el core siga siendo agnóstico.
- **`runtime/cxx_api.py`** — punto de entrada único del runtime hacia
  cualquier módulo nativo: los descubre, los carga y los cachea.
- **`runtime/interpreter/`** — intérprete tree-walk que ejecuta el `.phir`:
  loader, evaluator, entornos, despacho de hooks y memoria (nativa o Python
  puro, seleccionable con `SURIAX_NATIVE_MEM`).

Punteros, `&`, move-semantics y el **drop automático** (el `__free__` de cada
valor al cerrar su ámbito) funcionan de punta a punta por este runtime. Las
**arenas**, como tipo de librería, se construirán encima de estas primitivas.

El build del lado nativo es **único**: un `CMakeLists.txt` en la raíz y la
lógica reutilizable en [`cmake/`](cmake/), que descubre los módulos de
`runtime/*/` sin registro manual.

## Interoperabilidad C++: `#extern cpp{ ... }`

El bloque `#extern cpp{ ... }` incrusta código C++. El **lexer lo captura
crudo** (token `RAW_BLOCK`) sin tokenizarlo con las reglas de suriaX; el
contenido viaja intacto hasta el backend C++, que lo compila e integra vía los
*bindings*. La validación del C++ ocurre en el backend, no en el frontend.

El viaje ya está completo hasta el lado nativo: `suriax-hir --emit-cpp`
recoge los bloques de todas las unidades y los escribe como una unidad de
traducción de C++, con `#line` al `.srcx` para que los errores del compilador
apunten al archivo del usuario. Se ejecuta en los dos motores: en el
intérprete, [`runtime/extern_cpp/`](runtime/extern_cpp/) compila el
bloque con el compilador de C++ del sistema y liga sus prototipos al
ejecutar; en la VM, [`backend/src/externo.cpp`](backend/src/externo.cpp) lo
construye junto al `.phir`, lo carga y llama a cada prototipo con su firma
tipada. Falta el enlazado estático, que es del binario nativo. El target web
lo **rechaza** (`WEB001`): no hay toolchain C++ en el navegador.

## `compilerconfig` y la selección de target

`compiler/suriax_config/compilerconfig.py` es transversal a la compilación:

- detecta plataforma, dependencias opcionales (pyyaml, protobuf, pybind11) y
  el toolchain de C++ que usa `#extern cpp{}`. LLVM no se detecta: no forma
  parte del plan;
- lee/genera el formato de compilación `.suriaX_config.yaml`;
- expone los flags (`IS_WEB`, `IS_WIN32`, `IS_LINUX`) que el backend consulta
  para elegir el target y orquestar el linker.

## Manejo de errores

Cada fase tiene su familia de códigos estables (`CFGxxx`, `EXTxxx`,
`LEXxxx`, `PARxxx`, `ASTxxx`, `SEMxxx`, `HIRxxx`, `RTxxx`, `EXCxxx`,
`VMxxx`, `WEBxxx`, `ICE000`; el catálogo completo está en
[errors.rst](docs/source/errors.rst)). Los del frontend viven bajo
`compiler/suriax_errors/`, todos derivados de `CompilerError`. Ninguna fase lanza
por construcciones del programa: **acumulan** diagnósticos con posición y los
devuelven, de modo que una compilación reporta todo lo que está mal de una
vez. `--emit-diagnostics` los expone en JSON para el editor.

Un fallo **del compilador** —una excepción que ninguna fase esperaba— no es
un diagnóstico del programa y no se mezcla con ellos: es `ICE000`
([`InternalCompilerError`](compiler/suriax_errors/InternalCompilerError.py)). El
driver lo lanza con la fase en la que ocurrió y la excepción original
encadenada; la CLI lo muestra como un traceback de Python seguido de la fase y
el archivo, y termina con el código **6** (distinto del `1` de "el programa
tiene errores").
