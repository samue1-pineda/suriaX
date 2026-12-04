# Arquitectura del intérprete tree-walk de suriaX (sobre el HIR)

> Documento de diseño. **No contiene código**: define qué ejecuta el
> intérprete, con qué contrato, la responsabilidad de cada módulo, el modelo
> de valores/memoria en runtime y el **orden de implementación** por fases
> testeables. Mismo rigor y objetivo que
> [`semantic/ARQUITECTURA.md`](../../compiler/suriax_sema/ARQUITECTURA.md)
> y [`parser/ARQUITECTURA.md`](../../compiler/suriax_parse/ARQUITECTURA.md):
> **modularidad y sostenibilidad**, con el **rendimiento** como restricción
> explícita (aquí, secundaria — ver secc. 11).

---

## 0. Para qué existe (y para qué NO)

Hoy nada de suriaX se **ejecuta**: el frontend llega hasta la Semántica y se
detiene. Este intérprete cierra ese ciclo ejecutando el **HIR** — la IR
serializada en protobuf que ya es el contrato del compilador. Es la ruta del
target `interp` (`.suriaX_config.yaml`), alternativa al backend C++/LLVM.

**Objetivos**

- Ejecutar el HIR de un `.srcx` y sus `.libsrx` importadas de punta a punta.
- Que `IO.print.print("hola")` **escriba en la terminal** — sin `#extern
  cpp{}` (secc. 3).
- **Hacer cumplir en runtime** el modelo de memoria (propiedad, use-after-move,
  use-after-free): es justo la visualización educativa que busca el lenguaje
  y el terreno donde el diseño falla de formas que el análisis estático no ve.
- Ser un **oráculo de referencia**: correr el mismo HIR aquí y en el backend
  nativo y comparar la salida (*differential testing*).

**No-objetivos** (secc. 12): rendimiento, ser el runtime de producción,
implementar `#extern cpp{}`, reimplementar reglas semánticas.

---

## 1. Por qué sobre el HIR (no sobre el AST)

El intérprete consume **HIR, no AST**. Es la regla no negociable de
`docs/propuesta_vm_bytecode.md`, y las
razones son estructurales:

1. **El HIR es la costura de desacople.** El MISMO HIR lo ejecuta este
   intérprete (Python) y lo baja el backend nativo (C++ → MIR → VM/JIT). Todo lo
   que el intérprete valide empíricamente sobre el HIR — modelo de memoria,
   despacho de hooks, propiedad — vale para **ambos** consumidores.
   Ejecutar sobre el AST no daría esa garantía.
2. **Construye el puente que se necesita igual.** Hacer el intérprete sobre el
   HIR *obliga* a terminar el generador AST→HIR (Fase 5), que es trabajo
   necesario para la arquitectura original de todos modos. Sobre el AST, ese
   puente seguiría sin construirse y el trabajo se tiraría al llegar el backend.
3. **Un solo lugar decide las reglas.** El HIR trae ya resueltas las decisiones
   de la Semántica (tipos, despacho de hooks vía `HookRef`, propiedad). El
   intérprete las **ejecuta**, no las redefine — cero riesgo de divergencia
   semántica entre la ruta interpretada y la nativa (propuesta, costos #2).

> **Prerrequisito duro**: este intérprete NO puede empezar antes que el
> generador AST→HIR (Fase 5). El orden de implementación (secc. 11) lo asume y
> lista además las extensiones que el esquema HIR necesita para ejecutarse.

Relación con [`runtime/interpreter/`](../../runtime/interpreter/) (readme: "tree-walk
sobre el HIR"): esa nota reflejaba esta misma intención. La implementación vive
aquí, en `runtime/interpreter/`.

---

## 2. Entrada y salida

```
   archivo .srcx / .libsrx
        │
        ▼   frontend [YA EXISTE]
  source_reader → Lexer → Parser → AST → AST-tipado → Semántica
        │                                     │
        │                                     ▼   Fase 5 [POR HACER]
        │                            generador AST validado → HIR
        │                                     │
        ▼                                     ▼
   (una unidad HIR por .srcx / .libsrx)  →  Module (protobuf)
        │
        ▼   module linker (secc. 10.1)
   imagen HIR ligada (N unidades + tabla de símbolos combinada)
        │
        ▼   INTÉRPRETE  [este documento]
  deserializar → Environment global → ejecutar entry (main)
        │
        ▼
  efectos (stdout) + código de salida
```

El intérprete consume un **`Module`** protobuf (ver
[`compiler/suriax_hir/proto/hir.proto`](../../compiler/suriax_hir/proto/hir.proto)):

- `Module.items` — `repeated Decl`, el `Program` validado en orden.
- `Module.symbols` — la `SymbolTable` (tipos, valores, `hooks`).
- Anotaciones ya resueltas que el intérprete **ejecuta sin re-decidir**:
  - `Call.hook` / `FreeStmt.hook` / `SizeofExpr.hook` son
    `HookRef` (owner + kind): el intérprete los re-enlaza contra
    `Module.symbols.hooks` en O(1) — el mismo mecanismo que usará el lector
    C++.
  - `Expr.restype` / `FunctionDecl.return_type` — tipos resueltos.
  - `FunctionDecl.dunder` — nombre del hook si la función lo es.

> **Precondición dura**: el HIR solo se genera si la Semántica no reportó
> errores. Un HIR de un programa con errores es indefinido; `main.py` aborta
> antes (secc. 10.2).

Deserializar el protobuf a objetos Python es la primera cosa que hace el
intérprete. A partir de ahí recorre el árbol de mensajes (`Decl`/`Stmt`/`Expr`)
igual que un tree-walk recorre un AST — el HIR es estructuralmente cercano al
AST, con todo resuelto y explícito.

---

## 3. La respuesta a `#extern`: la interfaz del host (intrínsecos)

**`#extern cpp{}` NO hace falta para el intérprete.** Es el puente del backend
LLVM: incrusta C++ que ese backend compila e integra vía pybind11. Un
tree-walk en Python no compila C++ ni lo necesita — el `ExternBlock` viaja en
el HIR (`raw`) y el intérprete simplemente **lo ignora**.

Lo que el compilador necesita para que `print` escriba en consola **sin esa
directiva** es un mecanismo de **intrínsecos** (funciones del host):

1. La librería declara la primitiva como **PROTOTIPO** (sin cuerpo):
   `fn __write__(str s) -> void;`. El HIR la transporta como una
   `FunctionDecl` sin cuerpo (secc. 11: el esquema necesita marcar esto).
2. El intérprete mantiene un **registro de intrínsecos**: nombre → función
   Python nativa. `__write__` → escribir a `stdout`.
3. Al ejecutar una llamada a una función **sin cuerpo**, el intérprete busca su
   nombre en el registro:
   - **está** → ejecuta la función Python (el efecto real, p. ej. escribir);
   - **no está** → error de runtime *"prototipo sin implementación en el
     host"*.

Así `stdlib/io/stdp.libsrx` no usa `#extern`: toda su impresión pasa por
`__write__`, y `print`/`println`/`__print__` son suriaX normal encima de esa
única primitiva. Ver el archivo y su comentario de cabecera.

**El HIR es lo que hace esto un desacople y no un parche.** La MISMA primitiva
`__write__` la resuelve cada consumidor del HIR a su manera:

- el **intérprete** la liga a un builtin Python (`intrinsics/`);
- la **VM** del backend nativo la liga a su propia implementación en C++
  (`Machine::system_call`, en `backend/src/vm/host_system.cpp`);

sin que la librería ni el HIR cambien. Es la *"host interface pequeña que ambos
backends implementan"* de la propuesta (costos #1). La superficie nativa se
mantiene **mínima**: `__write__` y las llamadas al host de `stdlib/sistema`
(archivos, entrada estándar, procesos, tiempo, salida con código), y todo lo
demás es suriaX sobre ellas. La lista completa y qué motor tiene cada una
está en [`stdlib/LLAMADAS_AL_HOST.md`](../../lib/LLAMADAS_AL_HOST.md).

> Regla de diseño: **una `.libsrx` no debería incrustar `#extern cpp{}` para
> algo que pueda expresarse como prototipo + intrínseco.** `#extern` queda para
> C++ genuino y específico del backend nativo, no para las primitivas de la
> stdlib.

---

## 4. Árbol de módulos

Respeta el esqueleto ya presente (`enviroment/`, `hook/`, `memory/`) y añade lo
que falta. Un archivo por responsabilidad, mismo criterio que el parser y la
Semántica. El árbol sale del disco (primera línea del docstring de cada
archivo): desde el refactor de modularidad los módulos grandes son paquetes con el mismo nombre
de import, y el `Evaluator` compone un mixin por área (llamadas, destrucción,
sentencias, `match`, memoria, excepciones, expresiones, aritmética...), igual
que el `ScopeResolver` de la Semántica.

```
runtime/interpreter/
├── ARQUITECTURA.md                   # este documento
├── __init__.py                       # API pública: run(module, config) -> exit_code
├── main.py                           # CLI del intérprete de suriaX — hoy: lector/validador de ``.phir``.
├── dap/                              # El depurador, hablado en DAP (Debug Adapter Protocol).
│   ├── adapter.py                    # El adaptador DAP: estado y bucle de peticiones (una petición = un método _p...
│   ├── breakpoints.py                # Puntos de parada y parada en errores.
│   ├── channel.py                    # El canal con el editor: el fin pedido y la salida del programa hacia la con...
│   ├── entry.py                      # Arrancar el adaptador sobre stdin/stdout.
│   ├── execution.py                  # Compilar y ejecutar el programa en su hilo, y avisar al editor cuando se de...
│   ├── inspection.py                 # Lo que el editor pregunta con el programa detenido: hilos, pila, ámbitos, v...
│   ├── narrator.py                   # Lo que el compilador cuenta mientras compila, convertido en eventos de salida.
│   ├── session.py                    # Arranque y fin de la sesión: initialize, launch, configurationDone, termina...
│   ├── stepping.py                   # Reanudar, pasos y pausa.
│   └── transport.py                  # Leer y escribir mensajes DAP (cabecera Content-Length + JSON).
├── depurador/                        # El depurador del intérprete: parar, mirar y seguir.
│   ├── control.py                    # Lo que pide el editor: puntos de parada, seguir, paso, pausa, parar en erro...
│   ├── debugger.py                   # El depurador: el estado compartido entre el hilo del programa y el del editor.
│   ├── events.py                     # Lo que avisa el evaluador al ejecutar: entrar/salir de funciones y de try,...
│   ├── inspection.py                 # Lo que se puede mirar con el programa detenido: marcos, locales, globales,...
│   ├── kinds.py                      # El vocabulario del depurador: por qué se detuvo, cuándo parar en errores, e...
│   ├── location.py                   # La ruta del fuente que se está ejecutando.
│   ├── model.py                      # Lo que el depurador enseña: marcos y variables (con sus hijos).
│   ├── paths.py                      # Rutas de fuente: comparar dos rutas y saber de qué fuente viene una declara...
│   └── sources.py                    # De qué fuente viene un nodo del HIR.
├── enviroment/                       # Scopes de ejecución del intérprete (cadena de frames nombre -> Cell).
│   └── environment.py                # Environment de ejecución: cadena de frames ``nombre -> Cell`` (secc. 6).
├── errors/                           # Errores de RUNTIME del intérprete (``ARQUITECTURA.md`` — módulo ``errors/...
│   ├── base.py                       # Las dos raíces: SuriaXRuntimeError (RTxxx, no se atrapa) y ExcepcionDelProg...
│   ├── limits.py                     # Los límites de la máquina: pasos, memoria y pila.
│   ├── lookup.py                     # Nombres, llamadas y nodos: lo que el intérprete no encuentra o no sabe ejec...
│   ├── memory.py                     # Memoria y propiedad: usar tras move, doble move, usar tras free, null, free...
│   ├── operations.py                 # Operaciones sin resultado posible (EXCxxx): cast, índice, archivo, conversi...
│   └── unwinding.py                  # Excepciones que escapan: sin atrapar, desde un destructor, desde un finally.
├── evaluator/                        # El tree-walk: ``exec_stmt`` / ``eval_expr`` por despacho O(1) (secc. 4).
│   ├── access.py                     # Índices, miembros y miembros de un módulo.
│   ├── arithmetic.py                 # Aritmética de 64 bits y operadores binarios.
│   ├── assignment.py                 # La asignación.
│   ├── call_exprs.py                 # La expresión de llamada: a funciones, métodos y valores.
│   ├── calls.py                      # Llamar a una función o a una lambda: argumentos, préstamos y retorno.
│   ├── cells.py                      # Celdas: la celda de una ruta, de un local, de un elemento o de un campo.
│   ├── destruction.py                # Destruir: cerrar un ámbito, temporales, destructores, globales.
│   ├── equality.py                   # Igualdad, orden y hash, con sus hooks.
│   ├── evaluator/                  # El Evaluator: compone un mixin por responsabilidad.
│   ├── exceptions.py                 # throw, try/catch/finally y expect.
│   ├── expressions.py                # Expresiones simples: despacho, literales, nombres, unarios, &, lambdas, lit...
│   ├── formatting.py                 # El texto de un valor: representación de cadenas y el formato de una f-string.
│   ├── hashing.py                    # El hash nativo (splitmix64 y FNV-1a).
│   ├── kinds.py                      # Constantes: los tipos y símbolos del esquema del HIR tal como los lee el in...
│   ├── matching.py                   # match/case: qué rama encaja.
│   ├── memory_ops.py                 # move y free.
│   ├── signals.py                    # Las señales de control de flujo (return, break, continue), un expect fallid...
│   ├── statements.py                 # Sentencias: despacho, declaraciones, if, while, return.
│   ├── text.py                       # El texto de un valor y la interpolación de f-strings.
│   └── types.py                      # Tipos en ejecución: cast, enums, byte, el struct o enum de un valor.
├── hook/                             # Despacho de hooks de tipo en runtime (índices O(1) sobre el HIR).
│   └── dispatch.py                   # Re-enlace de hooks y casts en runtime (secc. 7).
├── interpreter/                      # ORQUESTADOR del intérprete: monta la imagen y ejecuta la entrada (secc. 4).
│   ├── module_level.py               # El nivel de módulo: los globales de una unidad, sus sentencias sueltas y su...
│   ├── running.py                    # Ejecutar un programa: run().
│   ├── testing.py                    # Ejecutar las pruebas (test fn): run_tests() y el fallo de cada una.
│   └── uncaught.py                   # Las excepciones del programa que nadie atrapó: reconocerlas y describirlas.
├── intrinsics/                       # Interfaz del host: intrínsecos ``nombre -> callable`` (secc. 3).
│   ├── casts.py                      # Conversiones de ancho fijo (d_types) que pone el host.
│   ├── clock.py                      # El reloj y esperar.
│   ├── commands.py                   # Lanzar otro programa.
│   ├── files.py                      # Archivos y carpetas: leer, escribir, listar, borrar, renombrar, fecha.
│   ├── io.py                         # Escribir en la salida estándar.
│   ├── memory.py                     # Bloques de mem: reservar, copiar, sacar, mover, soltar; bits de un float.
│   ├── paths.py                      # Rutas y variables de entorno (como os.path).
│   ├── process.py                    # Argumentos del programa, salir y la salida de errores.
│   ├── registry.py                   # El registro: nombre de cada llamada al host -> su implementación.
│   ├── stdin.py                      # La entrada estándar del programa.
│   └── text.py                       # Las primitivas de text: trozos, búsqueda, unión, conversión, UTF-8, partes...
├── loader/                           # Loader del intérprete: deserializa y VALIDA un ``.phir`` (Module protobuf).
│   ├── image.py                      # La imagen del programa: la unidad principal y las de sus librerías.
│   ├── module.py                     # Leer un .phir: bytes -> Module, con el esquema comprobado (y el 1 normaliza...
│   ├── summary.py                    # Resumen legible (CLI): qué trae el módulo, sin ejecutarlo.
│   └── unit.py                       # Una unidad cargada e indexada (funciones, tipos, hooks, enums).
├── memory/                           # Modelo de memoria en runtime (secc. 8): celdas, punteros, move y free.
│   ├── block.py                      # Bloque de memoria: N celdas contiguas (base de los vectores).
│   ├── native.py                     # Celdas respaldadas por el backend de memoria NATIVO (``memory_c``, C++).
│   └── pointer.py                    # Celdas y punteros: las INSTRUCCIONES DE MEMORIA del runtime (secc. 8.2/8.3).
└── values/                           # Modelo de valores en runtime (secc. 5).
    ├── callables.py                  # Valores invocables: funciones y lambdas.
    ├── enums.py                      # Enums: su namespace, el constructor de una variante, sus items y sus valores.
    ├── formatting.py                 # Cómo se escribe un valor (repr del intérprete).
    ├── namespaces.py                 # Nombres que agrupan otros: un namespace y un tipo usado como valor.
    └── structs.py                    # Structs y la copia al ligar un valor (copy_on_bind).
```

Flujo unidireccional: `loader` → `interpreter` → `evaluator` →
(`environment`, `hook`, `memory`, `intrinsics`). `values` y `errors` son hojas
que todos usan. Ningún módulo importa `config/` (igual que el frontend):
`main.py` pasa lo que haga falta.

---

## 5. Modelo de valores (`values/`)

Representación en Python de cada valor de suriaX. Criterio: **lo más directo
que preserve la semántica**, sin boxing innecesario. El HIR trae el `TypeKind`
resuelto, así que construir el valor correcto es directo.

| Tipo (`TypeKind` del HIR) | Valor Python | Nota |
|---------------------------|--------------|------|
| `INT` | `int` | — |
| `FLOAT` | `float` | — |
| `BOOL` | `bool` | — |
| `CHAR` | `str` de longitud 1 | un code point |
| `STR` | `str` | — |
| `VOID` | singleton `UNIT` | retorno de funciones sin valor |
| `null` (literal) | singleton `NULL` | unifica con cualquier `NULLABLE` |
| `NULLABLE` | el valor de `inner`, o `NULL` | el `?` no cambia la representación |
| `STRUCT` (`NOMINAL`) | `StructValue`: nombre + dict campo→`Cell` | campos como celdas para permitir `&s.campo` |
| `ENUM` item | el nombre del item (o su valor asignado) | modelo C: items pelados |
| `POINTER` | `Pointer` → la `Cell` apuntada (secc. 8) | la forma no cambia la representación |
| `FUNCTION` | `FunctionValue`: la `FunctionDecl` y su unidad | sin capturas; `==` compara la declaración (identidad), un f-string escribe `<fn nombre>` |

`UNIT`, `NULL` son singletons (comparaciones por identidad). Los valores son
Python planos siempre que se pueda: el intérprete es educativo, no un runtime
optimizado, pero no hay razón para envolver un `int`.

> El esquema HIR v0 aún no representa el metatipo `type` ni los tipos opacos
> (`const type int8;`); requieren extensión del esquema antes de poder
> ejecutarlos (secc. 9, 11).

---

## 6. Environment: scopes de ejecución (`enviroment/`)

Un `Environment` es una **cadena de frames** (`parent` como en `Scope` de la
Semántica), cada frame un dict `nombre -> Cell`. Una `Cell` es un contenedor
mutable de un valor (necesario para punteros y `move`, secc. 8).

- **Frame global**: funciones (propias + de librerías, secc. 10), variables
  globales, tipos. Se monta una vez desde la imagen HIR ligada.
- **Frame de función**: se crea por llamada; contiene los parámetros ligados a
  los valores de los argumentos. NO ve los locales del llamador (scope léxico,
  no dinámico) — solo el global y el suyo.
- **Frame de bloque**: cada `Block` (if/while/región/bloque suelto) anida su
  frame; se descarta al cerrarse.

> **Paralelo con la Semántica, no reutilización.** `Module.symbols` es estática
> (existencia y tipo de los nombres); el `Environment` es dinámica (su **valor**
> en esta ejecución). Misma forma de cadena, estructuras distintas. La
> Semántica ya garantizó que todo nombre resuelve, así que el intérprete **no
> re-valida**: si un `Identifier` del HIR no está en el environment, es un bug
> del intérprete, no del programa.

Resolución de nombres: O(profundidad de anidamiento), idéntico a
`Scope.resolve_value`. Para funciones y globales termina en el frame global.

---

## 7. Despacho de hooks en runtime (`hook/`)

El HIR ya trae **a qué hook despacha cada sitio** como un `HookRef` (owner +
kind); el intérprete lo re-enlaza contra `Module.symbols.hooks` en O(1) — el
mismo mecanismo del lector C++ — y ejecuta. Cero re-decisión.

| Construcción HIR | Anotación | Qué hace el intérprete |
|------------------|-----------|------------------------|
| `Call` con `hook`=PRINT | `__print__` de `T` | llama al `FunctionDecl` del hook con `&x` |
| `Call` con `hook`=LEN | `__len__` de `T` | íd., devuelve el `int` |
| `FreeStmt.hook`=FREE | `__free__` de `T` | llama al hook (si hay) y libera la celda |
| `SizeofExpr.hook`=SIZEOF | `__sizeof__` de `T` | si hay hook lo llama; si no, un tamaño por defecto del modelo |

Un hook es una `FunctionDecl` normal: ejecutarlo es una llamada corriente
(nuevo frame, ligar el `T ptr` de la instancia, correr el cuerpo). Si el
`Call.hook` está ausente (`HookRef` vacío), es una llamada normal — se resuelve
el `callee` como cualquier función. El fallback `print(str)` de la stdlib es
una función normal (no hook) que llama a `__write__`.

---

## 8. Modelo de memoria en runtime (`memory/`) — el núcleo educativo

Aquí es donde el intérprete gana su sueldo: **ejecuta** la propiedad —`move`,
`free`, préstamos— y falla en runtime cuando el programa la viola. La Semántica
ya rechazó lo que pudo estáticamente; esto es la red de la que caen los casos
que solo se ven ejecutando.

### 8.1 Celdas con estado

No hay pila de arenas ni contenedores con nombre: el modelo por regiones se
retiró en v0.2.0 (ver `docs/source/memory_decision.rst`). Lo que el
intérprete mantiene es una **celda por binding**, y la celda tiene estado:

| Estado  | Se llega por                | Leerla        | Volver a operarla |
|---------|-----------------------------|---------------|-------------------|
| `LIVE`  | declarar / asignar          | ✅            | ✅                |
| `MOVED` | `move x`                    | ⛔ `RT001`    | ⛔ `RT002`        |
| `FREED` | `free x`                    | ⛔ `RT003`    | ⛔ `RT005`        |

Que el estado viva en la celda —y no en una tabla aparte— es lo que hace que un
`Pointer` hacia ella vea la invalidación: un puntero a una celda liberada es
colgante y desreferenciarlo es `RT003`, sin que haga falta rastrear quién
apuntaba a qué.

**Drop automático**: al cerrar un bloque, `_exec_block` recorre `Block.drops`
—la lista que la Semántica decidió y el HIR transporta— y destruye lo que siga
`LIVE`. El reparto es deliberado: **qué** puede necesitar destruirse lo dice el
TIPO (estático, lo sabe el compilador); **si** hace falta lo dice el ESTADO de
la celda (dinámico, ya lo llevaba). Por eso un `move` dentro de un `if` sale
correcto sin análisis de flujo en el frontend ni un bit nuevo aquí.

Va en un `finally`: el bloque también se cierra por `return`, `break`,
`continue` y `throw`, y un drop que solo corriera en la salida normal sería una
fuga en cuanto hubiera un `return` temprano. Los bloques sin drops —la inmensa
mayoría— toman un camino rápido que no paga ni el `try`.

Devolver un nombre LOCAL transfiere su propiedad (la celda queda `MOVED`), o el
drop destruiría lo que el llamador acaba de recibir. Una global devuelta no se
toca: se presta, no se entrega.

**Arenas**: liberar mucho de una vez sigue siendo posible, pero como **tipo de
librería** —un valor con dueño que reserva un bloque y lo devuelve entero al
destruirse—, no como construcción del intérprete. No requiere nada nuevo aquí:
requiere structs ejecutables.

### 8.2 Punteros (`pointer.py`)

- `&x` (`UnaryOp` op `&`): produce un `Pointer` a la **celda** de `x` (por eso
  variables y campos son celdas, no valores pelados). `&` es un operador de
  expresión; nunca un modificador de tipo.
- `POINTER` con `mut=false` (solo lectura a través) vs `mut=true`
  (`ptr mutable`): la Semántica ya rechazó las escrituras a través de un `ptr`
  no-mutable (`SEM015`), así que el intérprete **no re-chequea** —
  desreferencia y lee/escribe la celda.
- desreferencia implícita en `MemberAccess` sobre un puntero (`s.text` con `s:
  String ptr`), como ya hace la stdlib.

### 8.3 Move (`MoveStmt`)

- ejecutar `move x`: transfiere el valor de la celda de `x` y **marca la celda
  como movida**.
- usar `x` después: la Semántica ya reporta el use-after-move y double-move que
  ve estáticamente (`SEM004`/`SEM005`); en runtime, una celda movida a la que
  se accede lanza un error — cierra los caminos que el análisis estático
  conservador no cubre (p. ej. a través de ramas).

> **Todo lo que este módulo hace cumplir ya es doctrina de la Semántica** (su
> `ARQUITECTURA.md`, secc. 4 y 13): el intérprete no inventa reglas, las
> **ejecuta**. Si aquí salta un error que la Semántica debió atrapar, es una
> brecha del análisis estático — y encontrarla es para lo que sirve esto.
> `interpreter.trace_memory` (config) vuelca las operaciones de arena/move para
> la visualización educativa.

---

## 9. El metatipo `type` y los tipos opacos

`type` es un tipo de primera clase (`const type int8;`, `fn f() -> type`); un
valor de tipo `type` es un `TypeValue` que envuelve un `Type`.

El esquema v2 ya los cruza: `TypeDecl` viaja como declaración propia
(`Decl.type_decl`), el metatipo es `TypeKind.META` y el símbolo del tipo
opaco es `SymbolKind.TYPE`. Es lo que hace ejecutables a los tipos de
`stdlib/d_types` (`dt.int8`, `dt.int16`...).

Un tipo opaco sin `__sizeof__` sigue siendo un valor inerte para el modelo
de memoria: se pasa y se devuelve, pero no se puede medir.

---

## 10. Integración: unidades múltiples y CLI

### 10.1 Module linker: N unidades HIR → una imagen

Cada `.srcx` y cada `.libsrx` compila a **su propio `Module` HIR**. El
intérprete necesita todas las unidades del programa (main + librerías
importadas) ligadas en una sola imagen ejecutable.

**Module linker** (propuesta, paso 2; reutiliza la resolución de
[`src/linker_p/`](../../compiler/suriax_linker/)): toma los `Module` de main y de cada
`.libsrx` importada, y produce:

- un frame global que liga cada función bajo su nombre calificado
  (`IO.print.print` → su `FunctionDecl`), reutilizando el mapeo alias→miembros
  que el linker ya construye;
- una tabla de hooks combinada (los `HookEntry` de todas las unidades).

**Identidad de una unidad: el nombre CALIFICADO.** Una unidad se identifica
por `<paquete>.<submódulo>` (`IO.stdp`), no por el alias suelto del
`#export`: es la clave de `Image.units`, el nombre de su `.phir` y el
`LibraryRef.alias` del HIR. Sin calificar, dos paquetes que publiquen un
submódulo homónimo (`alpha.util` y `beta.util`) compartirían archivo y
entrada, y el segundo ganaría en silencio. Un paquete se materializa como
**varias** unidades hermanas —el padre (`IO`) y una por submódulo
(`IO.stdp`)—; el padre NO importa a sus hijos, así que `Namespace('IO')`
resuelve el miembro `stdp` buscando la unidad hermana `IO.stdp` (una consulta
en dict, secc. 7 de `evaluator._namespace_member`).

**El intérprete no re-resuelve imports.** `ImportDirective` trae del HIR los
tres nombres que la Semántica ya decidió — `lib` (lo escrito), `unit` (la
unidad a cargar) y `binding` (el nombre local) — porque ninguno se deriva de
otro sin rehacer el trabajo de `linker_p` (`#import io` sobre un `#export
package as IO` liga `io` y carga la unidad `IO`). Es D3 aplicado a los
imports: el backend C++ ligará exactamente lo mismo sin reimplementar el
linker de librerías.

Diferencia con el linker de hoy: `src/linker_p/` resuelve **símbolos** entre
`.libsrx`; el module linker liga **unidades HIR** (con cuerpos ejecutables).
Son la misma resolución de imports en dos niveles — la capa de símbolos se
conserva; se añade el acceso a los cuerpos vía HIR. El **linker nativo**
(`ld.lld`, objetos `.o`) no interviene aquí: no hay objetos que enlazar.

### 10.2 CLI y `compilerconfig`

- `target: interp` en `.suriaX_config.yaml` selecciona la ruta HIR →
  intérprete. Los knobs viven en la sección `interpreter:` (`entry`,
  `trace_memory`, `max_steps`).
- atajo: `python compiler/main.py archivo.srcx --run` fuerza el target `interp` para
  esa corrida.
- `main.py` es el único puente: tras la Semántica (**si no hubo errores**)
  corre Fase 5 (AST→HIR), el module linker y `interpreter.run(module, config)`;
  enruta stdout y el código de salida. El intérprete no conoce `config/` ni la
  CLI. `compilerconfig` conserva su rol de seleccionar el target.

---

## 11. Prerrequisitos de HIR + orden de implementación

El intérprete consume HIR, así que **Fase 5 es su prerrequisito**. Además, el
esquema HIR v0 va un poco por detrás del frontend y necesita cerrar estas
brechas antes de poder ejecutar todo:

- **P0. Generador AST→HIR (Fase 5).** Sin él no hay nada que ejecutar.
- **P1. Marcar prototipos.** `FunctionDecl.body` en proto3 no distingue
  "sin cuerpo" de "cuerpo vacío"; añadir un `bool is_prototype` (o
  `optional Block body`) para que los intrínsecos se reconozcan (secc. 3).
- **P2. `TypeDecl` y metatipo.** Añadir el nodo de `const type int8;` al
  `oneof` de `Decl`/`Stmt` y un `TypeKind.META` (secc. 9).
- **P3. `#test hir`.** Volcado del HIR para depurar el generador y el
  intérprete contra la misma entrada.

Con eso, las fases del intérprete — cada una deja algo **ejecutable y
verificable**:

1. **Loader + núcleo de expresiones.** `loader/` deserializa el `Module`;
   `evaluator.eval_expr` para `Literal`/`BinaryOp`/`UnaryOp`/`Identifier`
   contra un environment plano. *Test*: evaluar `2 + 3 * 4` desde un HIR mínimo.
2. **Sentencias y control de flujo.** `exec_stmt` para `VarDecl`/`Assignment`/
   `IfStmt`/`WhileStmt`/`MatchStmt`/`ReturnStmt`/`Break`/`Continue`; frames de
   bloque. *Test*: un `main()` con un bucle que acumula y retorna un `int`.
3. **Llamadas + intrínsecos.** Frames de función; `Call` a funciones propias;
   `intrinsics/` con `__write__`; ejecución de prototipos vía el registro.
   *Test*: un HIR cuyo `main` llama a `__write__("hola\n")` **imprime en la
   terminal**. Primer "hola mundo" real.
4. **Hooks.** `hook/dispatch.py` re-enlaza `HookRef` y ejecuta `__print__`/
   `__len__`. *Test*: un `struct String` con `__print__` que llama a
   `__write__`; `print(x)` escribe. Cierra el objetivo del usuario.
5. **Module linker.** Ligar N unidades HIR (main + `IO`); resolver
   `IO.print.*` en el frame global (secc. 10.1). *Test*: `#import IO;` +
   `IO.print.println("hola mundo")` **imprime**.
6. **Memoria.** `memory/` completo: celdas con estado, `&`/deref,
   `free`, `move` con invalidación. *Test*: los ejemplos de
   [`docs/examples/ownership.md`](../../docs/examples/ownership.md) corren; un
   use-after-move a través de una rama lanza error de runtime.
7. **CLI + config.** `target: interp` / `--run` en `main.py` (secc. 10.2).
   *Test*: `python compiler/main.py test.srcx --run`.
8. **Metatipo y opacos.** Tras P2: `TypeValue`, `type` como valor,
   `sizeof`/`make` con y sin hook.

Milestone de valor máximo por esfuerzo: **P0 + fases 1–4** dan "hola mundo"
real con hooks; **fase 5** lo da desde la librería `IO` de verdad.

---

## 12. No-objetivos (explícitos)

- **Rendimiento.** Es Python y es educativo; corrección y claridad antes que
  velocidad (propuesta: "no optimices la VM"). Tree-walk directo sobre el HIR
  deserializado — sin bytecode, sin JIT.
- **`#extern cpp{}`.** No se ejecuta; el intérprete ignora el `ExternBlock` del
  HIR (o lo rechaza con un error claro si un programa depende de él). Las
  primitivas van por intrínsecos (secc. 3).
- **Ser el runtime definitivo.** El backend C++ consume el mismo HIR; el
  intérprete queda como oráculo de *differential testing* y target de
  depuración/visualización (propuesta, "la vuelta a la arquitectura original").
- **Reimplementar reglas semánticas.** Todo lo que valida ya lo decidió la
  Semántica y viaja resuelto en el HIR; aquí solo se ejecuta (secc. 1, 7, 8).
- **Concurrencia, FFI real, GC sofisticado.** Fuera de alcance; ownership + move
  es determinista y no los necesita para el objetivo de prueba.

---

## 13. Resumen de decisiones

| # | Decisión | Porqué |
|---|----------|--------|
| D1 | Consume **HIR** (`Module` protobuf), no AST | El HIR es la costura de desacople: mismo contrato para el intérprete y el backend nativo. Construirlo sobre HIR termina el puente Fase 5 que se necesita igual (secc. 1). |
| D2 | `print` sin `#extern`, vía **intrínseco** `__write__` (prototipo + registro del host) | `#extern` es del backend LLVM; el intérprete provee la primitiva en Python. Es la "host interface" que ambos consumidores del HIR implementan (secc. 3). |
| D3 | **Ejecuta** las anotaciones del HIR (`HookRef`, propiedad), no las re-decide | Cero divergencia semántica entre la ruta interpretada y la nativa (secc. 7). |
| D4 | Variables y campos son **celdas** (`Cell`), no valores pelados | Habilita `&`, deref y `move` con invalidación (secc. 8). |
| D5 | Celdas con estado (`LIVE`/`MOVED`/`FREED`) | Ejecuta la propiedad y expone los punteros colgantes en runtime, sin rastrear quién apunta a qué (secc. 8.1). |
| D6 | Vive en `runtime/interpreter/` (realiza la intención "sobre el HIR" de `compiler/src/intepreter/`) | Una sola implementación; el esqueleto `enviroment`/`hook`/`memory` ya está aquí (secc. 1, 4). |
| D7 | **Module linker** liga N unidades HIR (main + `.libsrx`) | Cada unidad compila a su propio `Module`; ejecutar el programa entero necesita ligarlas (secc. 10.1). |
| D8 | Target seleccionable `interp` en `compilerconfig` (+ `--run`) | Sin romper `native`/`wasm`: los tres parten del mismo HIR; el campo `target` elige la ruta (secc. 10.2). |
