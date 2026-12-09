# Errores conocidos de suriaX

[![Versión](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/samue1-pineda/suriaX/badges/version.json)](version.py)

La biblia de los errores de la **versión publicada** (la de
[`version.py`](version.py)): todo lo que se sabe que falla. Si algo está
roto y no aparece aquí, lo que está incompleto es este documento. Solo lista
lo que **sigue abierto**; cuando algo se corrige, sale de aquí y queda en
[CHANGELOG.md](CHANGELOG.md).

Cada versión lanzada al público puede traer errores; aquí van TODOS los
conocidos, no solo los grandes.

## Cómo reproducir un error

Cada entrada tiene un **id** estable (`[VM-3]`, `[WEB-1]`, `UB-2`…): es lo
que citan las pruebas y los commits.

**Las que ya son pruebas** viven en [`test/known_issues/`](test/known_issues/)
y corren con la suite (`python test/main.py known_issues`). Cada una afirma
lo CORRECTO —para la VM y el target web, lo mismo que el intérprete— y
lleva la marca `@known_issue("<id>", ...)`. El runner la cuenta como
**fallo conocido** mientras el error siga; el día que pase con la marca
puesta, la corrida falla, y así se sabe que hay que cerrar la entrada.

**Las demás** se reproducen a mano con su programa mínimo de
[`test/known_issues/programs/`](test/known_issues/programs/), desde la raíz:

```bash
bash test/known_issues/run.sh <programa> [i] [c] [w] [v1]
```

`i` es la V0 con el intérprete, `c` la V0 con la VM, `w` el target web
(WebAssembly) y `v1` la V1 compilando el programa; sin motores corre `i c`.
El programa se copia a una carpeta temporal, así que no deja nada en el
repositorio. La VM tiene que estar construida y node instalado: ver
[docs/source/getting_started.md](docs/source/getting_started.md). Cada entrada dice qué sale hoy; si sale otra
cosa, el error cambió o se corrigió.

## Estado general

La regla de la 0.4.1 es que **lo nuevo se construye primero en la V0 y en el
intérprete**; la VM, el target web y la V1 se ponen al día después. Por eso
casi todo lo de abajo es "el motor X todavía no tiene lo que la V0 ya tiene".

- **Frontend de la V0** (lexer → parser → AST tipado → Semántica) y **HIR**:
  completos. El compilador entero —incluida la ejecución— corre **solo con
  la biblioteca estándar de Python**.
- **Intérprete tree-walk**: completo y al día con el lenguaje. Es el target
  `interp` y el oráculo de las pruebas diferenciales.
- **Backend C++** (`backend/`): lowering a MIR, VM de registros y
  verificación de propiedad. Hasta la 0.3.0 daba la misma salida que el
  intérprete en todo el corpus y era unas 150 veces más rápida. Lo que la
  0.4.1 añadió al lenguaje lo **rechaza con su código** (sección 1); lo que
  cambió de comportamiento, en algunos casos lo hace distinto, sin aviso
  (también en la 1).
- **Target web** (`.phir` → WIR → JS/WASM): ejecuta un subconjunto declarado
  y rechaza lo demás con un código `WEB` (sección 2).
- **Bootstrap** (`src/`, la V1, y `selfhost/seed/`, la V2): la V1 se compiló a
  sí misma en la 0.4.0 (el punto fijo) y daba los mismos diagnósticos que la
  V0 de entonces. **Hoy está atrasada** respecto de la V0 de la 0.4.1, y la
  semilla está rota con la librería de hoy (sección 3).

Es una pre-alpha: hace lo que dice hacer, con los límites de abajo.

---

## 1. VM (backend C++)

**Lo que la 0.4.1 añadió y la VM rechaza** (con su posición, y
`python compiler/main.py prog.srcx --run compiler` cae entonces al intérprete con
un aviso):

- **[VM-1]** **`VM001`**: funciones como valores (`fn(A) -> R`).
  Reproducir: `bash test/known_issues/run.sh vm001_fn_valor c` → "la VM no cubre
  este programa (3:1 VM001 …): se ejecuta en el interprete" y `6`.
- **[VM-2]** **`VM002`**: `case v` sobre un `T?`, `??`, variantes sobre un `E?` y los
  enums genéricos. Un programa que importa una librería con un enum genérico
  se rechaza entero, aunque no lo use (por ejemplo, `#import result`).
  Reproducir: `vm002_opcional`, `vm002_enum_generico` y `lib_result_vm`,
  con `c`.
- **[VM-3]** **`VM003`**: lo que despacha una cota en ejecución (`print(x)` con
  `T: Print`, `x.metodo()` con `T: Contrato`). Una librería que lo usara haría
  rechazar el programa entero. Reproducir: `vm003_cota c`.
- **[VM-4]** **`VM004`**: lambdas. **`VM005`**: `print(x)` de un primitivo.
  Reproducir: `vm004_lambda c`, `vm005_print c`.
- **[VM-5]** **Las llamadas al host nuevas son `RT008`**: la entrada estándar,
  `borrar`, `renombrar`, `modificado`, `sistema.comandos`, `sistema.tiempo` y
  el `text` nuevo (`lower`, `upper`, `is_*`, `split`, `split_whitespace`,
  `lines`, `trim*`, `count`, `rfind`, `replace`): 31 llamadas. Qué motor
  tiene qué está en [stdlib/LLAMADAS_AL_HOST.md](stdlib/LLAMADAS_AL_HOST.md).
  Reproducir: `vm_host_text` (intérprete `HOLA`; VM `RT008 … '__mayusculas__'`,
  exit 70) y `vm_host_tiempo`.

**Lo que la VM hace DISTINTO del intérprete, sin aviso:**

- **[VM-6]** **No ejecuta un programa sin `main`.** El intérprete corre las sentencias
  sueltas (modo script) y un archivo con solo definiciones; la VM, que es el
  motor por defecto de `--run`, dice "el programa no declara 'main'" y sale
  con 70. `--check-mir` lo da por bueno, así que no cae al intérprete.
  Reproducir: `nuevo_vm_script` (intérprete `hola`, VM exit 70) y
  `nuevo_vm_solo_defs`.
- **[VM-7]** **No conoce `__cmp__` ni la igualdad por valor**: `a < b` entre structs
  compara los *handles* y `==` sin `__eq__` es identidad, también entre dos
  variantes sin datos de un enum con datos (`Nada == Nada` es `false`).
  Reproducir: `vm_cmp` (intérprete `false`, VM `true`) y `vm_igualdad` (el
  intérprete da `true` en las 7 líneas; la VM, `false` en 5).
- **[VM-8]** **No destruye las globales**, ni al terminar bien ni tras un error.
  Reproducir: `vm_global_destruye` (intérprete `fin de main` y `free 1`; VM
  solo `fin de main`).
- **[VM-9]** **Un programa que aborta por un `RT` o por `salir()` no cierra sus
  ámbitos**, y ningún aborto destruye las globales; con una excepción sin
  atrapar, la VM sí destruye los locales. Reproducir: `vm_aborta_rt` (la VM
  libera el local pero no la global) y `vm_aborta_pasos`, que se corre con
  `--emit-hir` y `build/bin/suriax-hir dumps/vm_aborta_pasos.srcx.phir --run
  --pasos 1000` (`RT010` sin `free 1`).
- **[VM-10]** **No corre las pruebas del lenguaje**: lee un `test` con `expect`, pero
  `--test` usa siempre el intérprete (la VM no tiene modo de pruebas).
- **[VM-11]** **Leer una celda que se sacó con `mem.take`** lee `0` (el intérprete da
  `RT001`): la VM no lleva el estado de cada celda de un bloque, tampoco el de
  una celda sin escribir. Reproducir: `vm_mem_take` (intérprete `RT001`,
  exit 70; VM `tomado=5 despues=0`, exit 0).
- **[VM-12]** **Sus errores de ejecución no dicen en qué archivo ocurrieron** (el
  intérprete sí). La posición de una excepción de la librería (`e.linea`) es
  la de DENTRO de la librería (0:0 en `Vector`), y un `IndiceFueraDeRango` sin
  atrapar sale como `RT020`; el intérprete da la llamada del programa y
  `EXC002`. Reproducir: `vm_indice` y `host_escribir`.
- **[VM-13]** **Un préstamo que se cruza con una transferencia en otra rama** da códigos
  distintos al ejecutar: el intérprete `RT001`, la VM `RT003`. (Que no se
  detecte al compilar está más abajo.) Reproducir: `vm_prestamo_ramas`.
- **[VM-14]** **17 pruebas de `backend` fallan** (`python test/main.py backend`: 106
  pasadas, 17 fallidas). Dos por la destrucción de las globales
  (`test_destruir_por_tipo_en_los_dos_motores`,
  `test_una_global_propia_y_un_null_copiado`). Las otras 15 no son de la VM:
  sus programas usan `sizeof` sin `__sizeof__` o `&xs[i]` de un escalar, que
  la 0.4.1 convirtió en errores de compilación; hay que actualizar las
  pruebas (el programa de referencia de
  `test/backend/backend_cpp_support.py`, `test_sizeof_sin_hook_es_rt011_…`
  y `test_lo_que_ningun_motor_ejecuta_falla_igual_en_la_VM`).

- **[VM-15]** **`test/backend/test_backend_cpp_reader` falla entero (6 de 6)**: es parte
  de las 15 de arriba; su programa de referencia usa `sizeof(p)` sin
  `__sizeof__`, que hoy es `SEM001`.
- **[VM-16]** **Un `.phir` del compilador de agosto (commit `8b8e65e`) dice
  `schema_version: 1`, igual que uno de `--hir-schema 1`, y se acepta**,
  aunque no es una entrada soportada: su `try` usa los tags 2 y 3, que
  después cambiaron, y los tres lectores lo verían como un `try` sin ramas,
  sin avisar (deducido del código; no hay un `.phir` real para comprobarlo,
  porque aquel compilador necesita `google.protobuf`). Decisión del
  mantenedor: dejarlo documentado. Ver `utils/diff/schema/README.md`.

**Construirla:** el binario de `build/bin/` está al día; `build-msvc/` es un
build viejo (anterior a la 0.4.1) que se puede borrar. En esta máquina el
build con MSVC necesita `-j 1`: en paralelo se queda sin memoria (`C1060`)
en varios archivos (`view.cpp`, `rutas.cpp`, `compiler.hir.cpp`).

**Límites que ya tenía:**

- **[VM-17]** **Sin JIT ni binario**: la VM interpreta el MIR; no genera `.exe` ni `.o`.
  Decidido: el target nativo será una VM con JIT, no LLVM (pospuesto para
  una versión posterior).
- **[VM-18]** **La verificación de préstamos es local a un bloque**: prestar en una rama
  y transferir en otra no se cruza; compila y `--mir` dice "0 problema(s) de
  propiedad". Reproducir: `vm_prestamo_ramas`.
- **[VM-19]** **El verificador de propiedad del MIR no bloquea nada**: `verify.cpp`
  solo corre con `--mir`. `--check-mir` (lo que usa el driver antes de
  `--run compiler`) y `--run` no lo llaman (`compiler.hir.cpp:323-346`), así
  que lo que SÍ encuentra se ejecuta igual. Con `move_bucle` y con
  `caza3/borrow_move_read`, `suriax-hir x.phir --mir` dice "1 problema(s)
  de propiedad" y `--check-mir` sale con 0. Las consecuencias están en la
  sección 3c.
- **[VM-20]** **`#extern cpp` en la VM** tiene tres límites que el intérprete no tiene
  igual:
  - hasta 6 parámetros por función. Reproducir: `vm_extern_7` (intérprete
    `28`; VM "tiene mas de 6 parametros" y `RT008`);
  - la llamada se arma con una firma de enteros de 64 bits y doubles, que es
    correcta en las ABI de 64 bits (x86-64 de Linux y de Windows, AArch64)
    y no en una de 32 (no verificable en una máquina de 64 bits);
  - `suriax-hir` no lee el `.suriaX_config.yaml`: el compilador y las
    banderas salen de `$CXX` y `SURIAX_CPP_FLAGS` (y de los `requires(...)`
    de los bloques).

  Una excepción de C++ que cruza la frontera termina el proceso: el
  contrato es `extern "C"`. En la VM sale con 127 y **sin ningún mensaje**,
  y en el intérprete es un ICE000 (el UB-2, abajo). Reproducir:
  `extern_excepcion`.
- **[VM-21]** **El recolector de cadenas de la VM es conservador**: un registro que
  todavía guarda el índice de una cadena vieja la mantiene viva un rato más.
  `--memoria-max` recoge antes de rendirse, pero puede cortar con algo más de
  memoria de la que el programa usa de verdad. (Es del diseño: no hay un
  programa corto que lo muestre.)
- **[VM-22]** **Con `main`, no ejecuta las sentencias de nivel superior**: el
  intérprete corre primero las sentencias sueltas del archivo y después
  `main`; la VM solo `main`. `test/web/fixtures/calc.srcx` imprime
  `suriaX en WebAssembly` en el intérprete y nada en la VM. (Lo encontró
  `utils/differential.py`.)
- **[VM-23]** **Structs genéricos anidados con dueño**: `test/bootstrap/v1/genericos_bordes.srcx`
  termina en el intérprete con 1 y en la VM con 70, "leer o escribir un campo
  de algo que no es un objeto". El `--check-mir` no lo rechaza, así que no
  cae al intérprete. (Lo encontró `utils/differential.py`.)

## 2. Target web

**Lo que el diferencial de tres targets
([`utils/diff/RESULTS.md`](utils/diff/RESULTS.md)) encontró distinto:**

- **[WEB-1]** **La división entera por cero no se traduce**: el WebAssembly hace un
  *trap* (`RuntimeError: divide by zero`, con la pila de node, exit 1); el
  intérprete y la VM dan `EXC001`, exit 70. Reproducir: `web_div_cero i w`.
- **[WEB-2]** **`MIN / -1` no envuelve**: `RuntimeError: divide result unrepresentable`
  (exit 1), cuando `int` envuelve a 64 bits y el intérprete y la VM dan
  `-9223372036854775808`. Todo lo demás del desbordamiento (`max + 1`,
  `max * max`, `-min`, `min % -1`) envuelve igual en los tres. Reproducir:
  `web_min_div_menos_uno i w`.
- **[WEB-3]** **Rechaza comparar un enum sin datos** (`c == Color.AZUL`, `WEB101`),
  aunque su propio mensaje dice que esos enums se representan. Reproducir:
  `web_enum_igual i w`.
- **[WEB-4]** **Rechaza `Vector` y los structs** (`WEB002`, `WEB003`, `WEB006`,
  `WEB103`; `WEB100`/`WEB101`), y el primer diagnóstico apunta a
  `<stdlib>/array/vector.libsrx`, no al programa.
- **[WEB-5]** **Su salida no es igual byte a byte en Windows** aunque el resultado sí lo
  sea: node escribe `\n` donde el intérprete y la VM escriben `\r\n`, y el
  CLI añade `[wasm] main() -> N` en la salida de error (no tiene `--quiet`).

**Lo demás:**

- **[WEB-6]** **Rechaza lo nuevo de la 0.4.1** con su código: funciones como valores
  (`WEB103`), lambdas (`WEB104`), `T?` y `??` (`WEB101`, `WEB100`), enums con
  payload y valores de un parámetro de tipo (`WEB100`–`WEB102`), y `sistema`
  entero. Reproducir: `vm001_fn_valor w`, `vm004_lambda w`,
  `vm002_opcional w`, `web_enum_payload w`, `web_sistema w`.
- **[WEB-7]** **No tiene `CMP` en su esquema** (`web/src/hir/schema.ts`): no ordena con
  `__cmp__`. No se llega a ejecutar: un `__cmp__` recibe punteros, que el web
  rechaza antes con `WEB002`.
- **[WEB-8]** **`byte`, el formato de un f-string (`!r`, `:08b`), los operadores de bits
  y `hash(x)`** no bajan: se rechazan con un `WEB` explícito, no se ignoran.
  Reproducir: `web_bits_formato w`, `web_byte w`.
- **[WEB-9]** **Lee las pruebas del lenguaje (`test`, `expect`) pero no las ejecuta**: las
  quita y baja el programa, así que una prueba que falla desaparece sin aviso.
  Reproducir: `web_test w` → `main`, exit 0.
- **[WEB-10]** **`encodeModule` escribe `payloadTypeIds` con los índices del pool
  original** mientras numera uno nuevo (`web/src/hir/encode.ts`). Hoy no se
  nota: solo se usa la longitud.
- **[WEB-11]** **`tsc --noEmit` no se ha corrido** sobre los cambios de la 0.4.1 (no hay
  `tsc` en esta máquina); las pruebas de node sí pasan.
- **[WEB-12]** **El eliminador de código muerto no cuenta lo que se usa dentro de un
  `finally`** de un `try`: `collectUses` y `blockNames` de `web/src/opt/dce.ts`
  recorren `tryBlock` y `catches`, no `finallyBlock`. No se puede ejecutar:
  el target rechaza `try` (`web_try_finally w` → `WEB100`).
- **[WEB-13]** **Un módulo con datos y sin memoria no instancia**:
  `test/bootstrap/v1/recursion.srcx` termina en node con `CompileError:
  WebAssembly.instantiate(): invalid memory index 0 for data section (having
  0 memories)`; el intérprete sale con 35. El emisor escribe una sección de
  datos sin declarar la memoria. (Lo encontró `utils/differential.py`.)

## 3. La V1 y la semilla (bootstrap)

La V1 se pone al día con la V0 en un lote propio, después de cerrar el
lenguaje de la 0.4.1 (decisión del mantenedor). Hasta entonces:

- **[V1-1]** **Las pruebas `bootstrap` dan 33 pasadas, 20 fallidas y 2 omitidas**
  (`python test/main.py bootstrap`): el parser (7), la V1 (5), la V2 (3), la
  semilla (2), el lexer (1), los diagnósticos (64 de 251 programas) y el
  punto fijo (`'dumps\main.srcx.phir' no se compila a sí mismo`). Todo por
  lo de abajo.
- **[V1-2]** **La V1 ya no se compila a sí misma ni la semilla compila nada que importe
  `array.vector`**: `vector.libsrx` usa `T: Ord` y tipos `fn(...)`, que la
  V1 no lee (`PAR003 … COLON`, `PAR023 … FUNCTION`); `test_semilla` falla
  también porque `sistema.archivos` cambió. Rodeo: la V2 funciona con
  `--stdlib` apuntando a la librería del último commit
  (`git archive HEAD lib`). Reproducir: `v2_vector v1`.
- **[V1-3]** **La V1 no conoce lo que añadió la 0.4.1**:
  - **léxico y sintaxis**: literales con exponente, la regla nueva de la
    interpolación (literales sin escapar dentro de `{}`), las posiciones
    reales de las expresiones de una interpolación, las cascadas quitadas, la
    declaración que empieza por `(tipo)?`, `fn(...)` como tipo, `lambda`, `??`,
    `case v`, los enums genéricos, las cotas, los métodos genéricos y los
    métodos llanos en un trait. Las posiciones se ven en el HIR: con
    `f"{a + 2}"`, el `2` lleva la columna 25 con la V0 y la 21 (la del
    comienzo de la interpolación) con la V1, así que los dos `.phir`
    difieren solo en campos `col` (`v1_columnas_fstring`; comparar
    `python runtime/interpreter/main.py x.phir --text` de los dos). Reproducir:
    `v1_exponente v1`
    (`PAR003 … IDENTIFIER`), `vm001_fn_valor v1`, `vm004_lambda v1`,
    `vm002_opcional v1`;
  - **pruebas del lenguaje**: todavía no compila un bloque `test` (lo dice y
    sale con 1). Reproducir: `v1_expect v1`;
  - **semántica**: la deducción nueva, las funciones como valores, los
    diagnósticos nuevos (`SEM040`–`SEM051`) y las ampliaciones de `SEM003`,
    `SEM013`, `SEM015`, `SEM025`, `SEM031` y `AST007`, el `SEM032` de
    `return g;`/`throw g;` y `sizeof` sin `__sizeof__` como error;
  - **enlazador**: todavía se encuentra a sí misma en un `#import` con su
    propio nombre. Reproducir: `v1_enlazador/text v1` (la V0 imprime `true`;
    la V1, `SEM010 'text.srcx' no termina en '#export …'`).
- **[V1-4]** Las pruebas de la V0 que usan sintaxis nueva van por `analyze` a
  propósito, para no entrar en el corpus del diferencial compiler/V1.

## 3b. Segunda caza de fallos (lo que sigue abierto)

De la caza con 17 programas grandes (`audit/caza2/`) se corrigió todo lo que
daba una salida incorrecta o un fallo interno (ver el CHANGELOG). Queda:

- **[C2-1]** **Mensajes del host, en los dos motores**: `parse_float("3\n")` y
  `parse_int` escriben el salto crudo en el mensaje; "no se pudo escribir"
  no dice que falta la carpeta; ejecutar una carpeta dice "no existe el
  programa" (`runtime/interpreter/intrinsics/`, `backend/src/vm/host*.cpp`).
  Reproducir: `host_parse_float`, `host_escribir`, `host_ejecutar_carpeta`.
- **[C2-2]** **Un `?` suelto sin `:`** (`a ? 0`) da `PAR003` con el nombre interno
  `NULLABLE`; la pista del ternario solo sale con la forma `c ? a : b`.
  Reproducir: `par_ternario i`.
- **[C2-3]** **Un índice no entero sobre un puntero crudo** (`p[1.0]`) no se comprueba
  al compilar: es `EXC002: índice 1.0 fuera de rango` al ejecutar.
  Reproducir: `ptr_indice_float i`.
- **[C2-4]** **En un genérico, `{x!r}` de un `T` primitivo no distingue `str` de
  `char`** (el intérprete los representa igual): sale sin comillas.
  Reproducir: `generico_repr i`.
- **[C2-5]** **`print(e)` con `e` de un `catch` sin filtro** (tipo desconocido) es
  `RT006` al ejecutar, no un error al compilar. Reproducir: `print_catch i`.

## 3c. Tercera caza de fallos (2026-11-07)

Tres cazas en paralelo sobre la 0.4.1: una que leyó la documentación, una de
caja negra (solo una hoja de sintaxis y el compilador) y una que leyó el
código pero no la documentación. Lo de abajo se volvió a ejecutar con los
programas de [`test/known_issues/programs/caza3/`](test/known_issues/programs/caza3/), y cada entrada
incluye la salida de ese día. Lo que coincidía con una entrada que ya
existía no se repite aquí. Los ICE000 nuevos están en la tabla de UB del
final (UB-3 a UB-9).

**La VM corrompe o lee memoria (lo más grave):**

- **[C3-1]** **Un programa puede declarar una primitiva del host con otra firma, y la
  VM revienta.** Un prototipo `fn __nombre__(...);` sin cuerpo se liga por
  su NOMBRE al intrínseco, también en el programa del usuario y no solo en
  `lib/`. Nadie compara su firma con la de verdad: el intérprete usa
  `intrinsics.lookup(decl.name)` en `call_function` (`runtime/interpreter/evaluator/calls.py`) y la VM guarda
  la firma del usuario en `Lowering::host` (`backend/src/mir/program_tables.cpp`). Las primitivas de
  la VM suponen los tipos de la librería: `copy_blocks`
  (`Machine::copy_blocks`, `backend/src/vm/memory_blocks.cpp`) y `__unir__` (`Machine::text_call`, `backend/src/vm/host_text.cpp`) indexan
  `campos[i]` sobre un bloque de bytes, que no tiene campos, y eso es una
  lectura o escritura fuera de límites en el montón de C++. La VM también
  entrega el handle interno de un objeto como un `int`
  (`gen << 32 | índice`), y con eso se pueden fabricar handles. Lo que
  debería pasar: la Semántica rechaza un prototipo `__x__` que coincide con
  una primitiva y tiene otra firma (o los reserva a `lib/`), y la VM valida
  el tipo de bloque de cada argumento. Reproducir:
  - `caza3/host_signature`: intérprete `copied`; VM **exit 139**
    (segfault, sin mensaje).
  - `caza3/host_handle`: intérprete ICE000 (UB-7); VM `4294967297`, exit 0.
- **[C3-2]** **La VM lee y escribe por un préstamo que ya no vale**, sin avisar. El
  intérprete lo detecta al ejecutar, y ninguno de los dos lo ve al compilar:
  ningún verificador sigue los préstamos. `memory_check.py` solo rastrea
  nombres movidos o liberados, y `verify.cpp` el estado de cada slot. Ni
  siquiera hace falta otra rama: todo pasa en el mismo bloque.
  - `caza3/borrow_move_write`: `r = &p`, `q = move p`, `r.x = 99`.
    Intérprete `RT001`, exit 70. VM `q.x=99`, exit 0: **escribe en el valor
    de otro dueño**.
  - `caza3/borrow_move_read`: lo mismo, pero leyendo. Intérprete `RT001`;
    VM `1`, exit 0.
  - `caza3/borrow_grow`: `p = xs.at(0)` y el vector crece. Intérprete
    `RT003`; VM `1`, exit 0 (con `v.data()` la VM sí da `RT003`).
  - `caza3/borrow_take`: `p = xs.at(0)` y luego `xs.take(0)`. Intérprete
    `RT001`; VM `1`, exit 0.
  - `caza3/borrow_reassign`: `r = &p`, y luego `p` recibe otro valor. Aquí
    los papeles se invierten: el intérprete da `r.x=50` con exit 0 y la VM
    `RT003`, exit 70.

  Lo que debería pasar: no se puede mover, reasignar ni hacer crecer al
  dueño mientras un préstamo suyo sigue vivo. Como mínimo, los dos motores
  tienen que dar el mismo error.
- **[C3-3]** **Doble `free` por dos alias** (`free p; free q;` con `p` y `q` apuntando
  a lo mismo): compila. El intérprete da `RT003: doble 'free'`; la VM llama
  al destructor una vez y sale con 0. Reproducir: `caza3/double_free_alias`.
- **[C3-4]** **`main` con parámetros: la VM lee slots sin inicializar.** El parámetro
  `str s` vale el texto de un literal del propio programa (`s=[a=]`), y el
  intérprete da `RT006`. La Semántica no exige que `main` no lleve
  parámetros. Reproducir: `caza3/main_params`.
- **[C3-5]** **`mem.reserve` con un tamaño enorme mata la VM sin mensaje** (exit 127).
  La excepción de `obj.campos.assign(n, …)` (`Machine::new_object`, `backend/src/vm/heap.cpp`) no la atrapa
  nadie, y el límite de memoria se mira después de reservar. El intérprete
  da `RT023`. Reproducir: `caza3/reserve_huge`.

**El intérprete y la VM dan resultados distintos:**

- **[C3-6]** **Orden de evaluación de `v[i] = f(...)`**: el intérprete evalúa primero
  el lado derecho y la VM el índice. Con `v[i] = inc(&i)`, el intérprete da
  `0 7` y la VM `7 0`. **Decidido** (tanda 0): primero el valor, después el
  lugar, para todos los tipos y también en `x op= e`; lo que hace el
  intérprete. La VM es la que tiene que cambiar.
  Reproducir: `caza3/eval_order_index`.
- **[C3-7]** **`cast<int>` de un float que no cabe en 64 bits**: el intérprete da un
  entero de Python sin límite (`1e30` → `1000000000000000019884624838656`;
  `x > INT_MAX` es `true` y `x * x` es `0`). La VM satura
  (`9223372036854775807`; `Machine::execute_inst`, `backend/src/vm/dispatch.cpp`). Con `inf` o `nan` el
  intérprete da ICE000 (UB-3). Reproducir: `caza3/cast_int_big`.
- **[C3-8]** **`cast<char>` de un código inválido**: el intérprete lanza `EXC004`; la
  VM fabrica UTF-8 inválido (`[����]`) y sale con 0. Reproducir:
  `caza3/char_cast_vm`.
- **[C3-9]** **La VM corta en el primer `\0`** lo que imprime: `__write__` y
  `__escribir_error__` usan `fputs(c_str())` (`Machine::host_call` en `backend/src/vm/host.cpp` y `Machine::system_call` en `backend/src/vm/host_system.cpp`). El
  intérprete escribe `5 [ab\0cd]` y la VM `5 [ab`. Reproducir:
  `caza3/nul_print`.
- **[C3-10]** **La VM recibe mal los argumentos que no son ASCII**: `"ñ"` llega como
  `�` y no es igual a `"ñ"`. Reproducir (fuera de `run.sh`, que no pasa
  argumentos):
  `python compiler/main.py test/known_issues/programs/caza3/argv_utf8.srcx --run compiler -- "ñ"`
  da `1 [�] false`; con `interpreter`, `1 [ñ] true`.
- **[C3-11]** **La pila aguanta distinto**: el intérprete da `RT019` a las ~1249
  llamadas anidadas y la VM llega a 4096 (la sección 9 da solo la del
  intérprete).

**Llamadas al host y `#extern cpp`:**

- **[C3-12]** **Una ruta con `\0`**: el intérprete da ICE000 (UB-5), y un `catch (e)` no
  lo atrapa. La VM corta la ruta en el NUL: `escribir("allowed.txt\0.cfg")`
  crea `allowed.txt`, así que **un filtro por extensión se salta**, y
  `existe("x\0zzz")` mira `x`. Las dos deberían lanzar `ErrorDeArchivo`.
  Reproducir: `caza3/nul_path`.
- **[C3-13]** **`proc.salir(n)` con un `n` que no cabe en 32 bits**: el intérprete da
  ICE000 (UB-8) y la VM lo trunca y sale con 0, aunque el programa pidió
  salir con otro código. `tiempo.dormir(huge)` también es un ICE en el
  intérprete. Reproducir: `caza3/exit_huge`.
- **[C3-14]** **El prototipo de `#extern cpp` no se compara con la firma de C++**: con
  `fn f(int a) -> int;` frente a `f(int64_t a, int64_t b)`, la llamada lee
  un registro basura y el resultado cambia en cada corrida, en los dos
  motores. Reproducir: `caza3/extern_signature`.
- **[C3-15]** **Un error al compilar el C++ de `#extern cpp`** (por ejemplo, un
  `int64_t` sin `#include <cstdint>`) sale como `RT008` en ejecución (exit
  70), en vez de un error de compilación (exit 1).

**Propiedad: compila lo que no debería, o al revés:**

- **[C3-16]** **`move x;` como sentencia suelta pierde el recurso**: el destructor de
  `x` no corre nunca, ni en ese momento ni al cerrar el ámbito, en los dos
  motores. Lo esperable sería destruirlo ahí, como un temporal que nadie
  recibe. **Decidido** (tanda 0): `move x;` sin receptor destruye `x` en
  ese punto. Prueba: `test_known_decisions.py`. Reproducir:
  `caza3/move_statement_leak` (solo `after`, sin `free 1`).

- **[C3-17]** **`free` a través de un préstamo de LECTURA**:
  `fn kill(R ptr r) { free r; }` compila y destruye el valor de quien llama.
  Los dos motores dan `RT003` en la siguiente lectura. **Pendiente**: se
  decide junto con el verificador de préstamos (un préstamo no es dueño y
  no debería poder terminar la vida de lo prestado). Reproducir:
  `caza3/free_through_borrow`.
- **[C3-18]** **Una lambda modifica, sin escribirlo, el contenedor que se recorre**: si
  la lambda de `g.count_if` llama a una función que hace `g.pop()` sobre una
  global, compila. Con `pop` el recorrido se acorta en silencio (`2 2`); con
  `push` no termina. La regla de `SEM003` solo mira lo que la lambda escribe
  directamente. Reproducir: `caza3/lambda_mutates_iter`.
- **[C3-19]** **Falso `SEM004`**: si un `case Box.Full(pp)` liga un nombre que coincide
  con un local ya movido, se rechaza el programa, que es válido. El patrón
  se revisa como una expresión y los nombres que liga no se reviven
  (la rama de `MatchStmt` en `compiler/sema/memory_check/statements.py`). Reproducir: `caza3/sem004_case_rebind`.
- **[C3-20]** **`v[0] = P{ ... }` con `P` con destructor es `SEM038`**, aunque el lado
  derecho es un temporal nuevo (`v.set(0, P{ ... })` sí compila).
  Reproducir: `caza3/index_set_temp`.
- **[C3-21]** **Pendiente de decidir**: dos `ptr mutable` al mismo valor a la vez
  (`both(&x, &x)`) compilan y corren. **Decidido** (tanda 0): un verificador
  de préstamos con regiones lo rechazará al compilar; va al final, con el
  resto del modelo de memoria. Prueba: `test_known_decisions.py`. Reproducir:
  `caza3/two_mut_borrows`.

**Costes patológicos:**

- **[C3-22]** **La recursión polimórfica cuelga el compilador.** Con `Pair<T, T>`, el
  frontend no termina (más de 30 s con 6 líneas): `_propagar` da hasta 32
  rondas (`_propagate`, en `compiler/sema/resolution/generics/propagation.py`) con un tipo que se duplica en cada una.
  En el playground eso retiene el candado del compilador y nadie más
  compila. Reproducir: `timeout 30 bash test/known_issues/run.sh
  caza3/polyrec_frontend i`.
- **[C3-23]** **Con `Box<T>`, el frontend sí termina, pero `--run compiler` no**: la
  bajada a MIR instancia sin tope (`Instances::instance_for`, en `backend/src/mir/instances.cpp`), y el driver
  llama a la VM sin tiempo límite. El intérprete da 3 al momento.
  Reproducir: `caza3/polyrec_vm i`, y `c` con `timeout`.
- **[C3-24]** **El ancho y la precisión de un f-string no tienen tope**: la VM los
  acumula en un `int32` con desbordamiento con signo
  (`Lowering::format_index`, en `backend/src/mir/strings.cpp`). `f"{x:99999999999d}"` en la VM escribe sin fin
  (1,2 GB en 15 s); en el intérprete es ICE000 (UB-4). `{x:.99999999f}` da
  100 MB en los dos. Reproducir: `python compiler/main.py
  test/known_issues/programs/caza3/fmt_width.srcx --run interpreter`. No se corre con
  `run.sh`, porque la VM llena la terminal.
- **[C3-25]** **`text.repeat("ab", 2^62)`**: el intérprete da MemoryError (UB-9) tras
  ~47 s, y la VM pasa de 60 s.
- **[C3-26]** **Internar las cadenas del MIR es cuadrático**: `interna`
  (`Lowering::intern`, en `backend/src/mir/program_tables.cpp`) busca cada literal de forma lineal. 80 000
  literales tardan 16 s en `--check-mir`.

**Diagnósticos:**

- **[C3-27]** **`cast<E>(k)` con un entero fuera de las variantes** no se comprueba, y
  un `match` exhaustivo no ejecuta ninguna rama: se imprime solo `7`, en los
  dos motores. Reproducir: `caza3/enum_cast_range`.
- **[C3-28]** **`__min__` mayor que `__max__`** se acepta; luego un literal da "rango
  [127, -128]". Reproducir: `caza3/min_max_inverted`.
- **[C3-29]** **`type` como valor**: `const type Chosen = pick(1);` no liga `Chosen` al
  tipo calculado: declara otro opaco, sin relación (`SEM016`). Y `print(t)`
  de un `type` compila y es `RT006`. Reproducir: `caza3/type_value` y
  `caza3/type_print`. **Pospuesto** en la tanda 0: queda fuera del núcleo formal.
- **[C3-30]** **`E.A(3)` sobre una variante sin datos** dice `SEM001: 'E' no está
  declarado`; con `case E.A(x)` pasa lo mismo. Reproducir:
  `caza3/variant_args`.
- **[C3-31]** **Más nombres internos de tokens en los mensajes** (además del
  `NULLABLE` de la 3b): `R_BRACE`, `EOF`, `ARROW`, `SEMICOLON`, `GREATER`,
  `DECREMENT` (`---1`). Y `int???…` (3000 `?`) da un `PAR025` que habla
  de "llamadas, índices o accesos".
- **[C3-32]** **Se aceptan sin aviso** un `struct {} V;` vacío, un `enum E { };` vacío,
  un `match (1) { }` vacío y dos `test` con el mismo nombre o con el nombre
  vacío.
- **[C3-33]** **El lector de `.phir` del intérprete no lo valida**: 7 de 600 mutaciones
  estructurales de un `.phir` dan una traza de Python. La VM rechazó las
  7000 que se le probaron.

## 3d. Seguridad de tipos (auditoría de la tercera tanda)

Lo que la auditoría de tipos encontró y no estaba arriba. El informe
completo, con lo que sí se cumple, es del mantenedor (`audit/`).

- **[TYP-1]** **`catch (e)` liga el valor a una variable de cualquier tipo sin
  comprobarlo.** `try { throw 7; } catch (e) { var str t = e; ... }` compila;
  `t` vale el entero 7, se imprime, y el primer uso como texto (`len(t)`)
  es ICE000 (`TypeError` de Python en el intérprete). La referencia dice que
  el error "sale al ejecutar", pero no sale al ligarlo. Hoy: ICE000 al usar
  `t`. **Decidido** (tanda 0): `error` es opaco; ligarlo a otro tipo es
  `AST006` al compilar. Prueba: `test_known_decisions.py`
  (`typ1_catch_binds_any`).
- **[TYP-2]** **Un `enum` sin datos se convierte solo en `int`**
  (`var int n = Color.BLUE;` compila), y la referencia se contradice: dice
  que la única conversión implícita es el literal con rango, y en la sección
  de enums enseña ese ejemplo como válido. Decisión pendiente: pedir
  `cast<int>(c)` o escribirlo como segunda excepción.
- **[TYP-4]** **Un `match` sobre un enum que no cubre todas sus variantes
  compila**: es un aviso (`SEM030`), no un error, y la variante que falta no
  hace nada al ejecutar. **Decidido** (tanda 0): sigue siendo un aviso, y si
  al ejecutar ninguna rama encaja se lanza una excepción `EXC` (como OCaml).
  Prueba de lo decidido: `test_known_decisions.py` (`typ4_match_no_arm`). Prueba del aviso:
  `test/regression/sema/types/match_not_exhaustive.srcx` (afirma el aviso de hoy).
## 4. Propiedad y memoria (intérprete y V0)

- **[MEM-1]** **Un puntero a un local sin destructor que escapa** (a un vector, a un
  campo de salida) no se detecta: se lee el local muerto. Con destructor sí
  es `RT003`. Reproducir: `ptr_local_escapa i` (`r.p.v = 42`, exit 0) y
  `ptr_local_escapa_free i`.
- **[MEM-2]** **La verificación de `move` no ve los bucles ni el paso de `try` a
  `catch`**: compila y es `RT001` al ejecutar. Reproducir: `move_bucle i`,
  `move_try i`.
- **[MEM-3]** **Un puntero al campo de un elemento** (`&b[i].campo`) no detecta que su
  elemento fue reemplazado: lee el valor viejo. El de `Vector.at` sí
  (`RT003`). Reproducir: `ptr_campo_elemento i` → `1`.
- **[MEM-4]** **`free` sobre un bloque crudo de `mem` compila**
  (`var int ptr mutable q = mem.reserve<int>(1); free q;`): el intérprete
  da `RT005` ("'free' sobre un valor que no es puntero") y la VM termina con
  0 sin decir nada. Un bloque se devuelve con `mem.release<int>(q)`.
  Reproducir: `free_bloque_mem`.
- **[MEM-5]** **La destrucción de las globales no se ve en `--hir-pretty`**: la decide el
  intérprete mirando el valor, no viaja en el HIR (añadirla obliga a tocar el
  modelo C++ de la VM). Sí sale en `--trace-memory` (`[mem] drop global 'g'`).
  Reproducir: `vm_global_destruye` con `--hir-pretty`.
- **[MEM-6]** **Un `__cmp__` que lanza a mitad de `v.sort()`** deja el vector en un
  estado no especificado: leerlo después da `RT001`. Reproducir:
  `cmp_lanza_sort i`.

## 5. Diagnósticos que faltan (análisis de flujo)

Todo lo de esta sección necesita seguir los caminos de una función, que la
Semántica de hoy no hace (quedó fuera de la 0.4.1 por decisión).

- **[DIAG-1]** **Que falte un `return` solo se ve al ejecutar** (`RT017`).
  Reproducir: `falta_return i`.
- **[DIAG-2]** **Un `SEM045` falso** si el parámetro de una lambda escrita en el valor de
  una global se llama igual que una global declarada después (caso extremo).
  Reproducir: `sem045_lambda i`.
- **[DIAG-3]** **Una global que lee otra declarada después A TRAVÉS de una función**
  llamada en su valor inicial sigue siendo `RT006` (el uso directo ya es
  `SEM045`). Reproducir: `global_por_funcion i`.
- **[DIAG-4]** **El aviso de código inalcanzable (`SEM048`) solo mira el mismo bloque**:
  un `if` cuyas dos ramas devuelven no hace inalcanzable lo que sigue.
  Reproducir: `sem048_ramas i` (sin aviso).

## 6. Librería y llamadas al host

- **[LIB-1]** **`v.at(i)`/`at_mut(i)` no sirven con elementos escalares** (`SEM013` al
  compilar): se lee con `get`/`v[i]` y se escribe con `set`/`v[i] = x`.
  Prestar un escalar exige punteros al interior de un bloque, que ningún
  motor tiene; por eso `func.map`/`func.fold` le pasan a `f` un puntero a
  una COPIA (`SEM038` con un `T` con destructor). Reproducir:
  `lib_at_escalar i`.
- **[LIB-2]** **Los predicados de `Vector`, `Dictionary.get_or`/`items` y
  `Result.unwrap_or` copian**: con un tipo con destructor son `SEM038` (se
  recorre con `at`, se abre con `match`). Reproducir: `lib_predicado_copia i`.
- **[LIB-3]** **`result.Result` es del intérprete**: la VM rechaza todo programa que
  importe `result` (`VM002`), aunque no lo use. Reproducir:
  `lib_result_vm c`.
- **[LIB-4]** **`text.is_digit` acepta dígitos de cualquier escritura (`'٣'`) y
  `text.parse_int` solo los ASCII**: un texto que pasa `is_digit` carácter a
  carácter puede no convertirse. Reproducir: `lib_digito i` → `true` y
  `EXC004`.
- **[LIB-5]** **`pad_left`/`pad_right` cuentan caracteres, no columnas**: con emoji o
  ideogramas no alinean en una terminal. Reproducir: `lib_pad i`.
- **[LIB-6]** **Lanzar un programa espera sin límite** a que termine, y lo que escribe se
  guarda entero en memoria (`subprocess.run` sin `timeout` en
  `runtime/interpreter/intrinsics/`).

## 7. Playground

El detalle está en [docs/source/internals/playground.md](docs/source/internals/playground.md).

- **[PG-1]** **La página no tiene prueba automática**: se comprobó a mano en Chrome sin
  ventana. Su accesibilidad (WCAG 2.2) está hecha solo en lo básico
  (pestañas, estado, nombres de botones); contraste y lector de pantalla, sin
  evaluar. `app.js` sigue siendo un solo archivo de más de mil líneas.
- **[PG-2]** **Un hook de una librería importada se reporta en el archivo del usuario**
  (`WEB005` en la línea 175 de un programa de siete, y seis `WEB007` sin
  posición): la posición es la de la librería y el archivo, el del programa.
  Reproducir: compilar `test/known_issues/programs/web_sistema.srcx` en la página.
- **[PG-3]** **Mermaid viene de un CDN** (versión fija, sin comprobación de integridad).
- **[PG-4]** **El `Dockerfile` no se ha construido nunca.**
- **[PG-5]** **El caso más hondo que el lenguaje admite es caro**: una cadena de ~496
  operadores tarda unos 2 s y responde unos 9 MB, porque la vista de texto
  del HIR (el formato de protobuf, indentado) crece con el cuadrado de la
  profundidad.
- **[PG-6]** **Una compilación que no termine bloquea a las demás**: el compilador corre
  en el proceso del servidor, de uno en uno. Lo acota el tamaño del fuente.
- **[PG-7]** **Sin límite de peticiones por cliente**: se delega en la plataforma.

## 8. Editor y depurador

- **[ED-1]** **La extensión de VS Code no se ha probado dentro del editor**: los colores
  se comprobaron con su motor (el tokenizador que trae VS Code) y el
  depurador hablándole el protocolo, pero ni una cosa ni la otra en una
  ventana de verdad. No está publicada: le falta un icono, y el publicador
  `suriax` es provisional.
- **[ED-2]** **El depurador solo depura el intérprete**, no la VM, y bajo él la entrada
  estándar del programa está vacía (es el canal del protocolo).
- **[ED-3]** **Solo se pueden mirar nombres**, no expresiones (`a + 1`, `p.x`).
  Reproducir: `python test/known_issues/tools/dap.py test/known_issues/programs/dap_prog.srcx 4` →
  `'a + 1' no es un nombre a la vista`.
- **[ED-4]** **"Sin atrapar" es una aproximación**: si hay un `try` con algún `catch`
  alrededor, se da por hecho que lo recibirá, aunque el `catch` filtre por
  un tipo que no coincide. Con el filtro "todos" se detiene siempre.
  Reproducir: `python test/known_issues/tools/dap2.py test/known_issues/programs/dap_sin_atrapar.srcx`
  (no se detiene).
- **[ED-5]** **Depurando con `--test`, el marco de una prueba se llama `<módulo>`**, no
  con el nombre de la prueba. Reproducir: `python test/known_issues/tools/dap.py
  test/known_issues/programs/dap_prog.srcx 9 --test`.
- **[ED-6]** **No hay puntos de parada con condición** (se ignora la condición) ni se
  pueden cambiar valores (`setVariable` no está soportado).
- **[ED-7]** **El servidor de lenguaje reanaliza el archivo entero en cada cambio**:
  `selfhost/semantica/resolver.libsrx` (4447 líneas) tarda 1,3–1,4 s por
  análisis en esta máquina, y mientras tanto no contesta hover ni
  definición. El remedio está en el compilador: una caché de librerías entre
  análisis (`nueva_compilacion()` la vacía en cada uno) o análisis
  incremental. Medir: `python test/known_issues/tools/lsp_t.py selfhost/semantica/resolver.libsrx`.
- **[ED-8]** **El servidor de lenguaje solo analiza los documentos abiertos**, y un
  importador no se vuelve a analizar cuando cambia una librería abierta sin
  guardar. Sin referencias, renombrar, tokens semánticos ni acciones de código.

## 9. Rendimiento (medido en el intérprete)

- **[PERF-1]** Unas 37 000 vueltas de bucle y 21 000 llamadas por segundo (según el
  cuerpo; `perf_bucle`): contar palabras en 71 KB tarda 40 s, y en 896 KB,
  ordenando las más frecuentes, 3 minutos; un diff de 200×200 líneas, 18 s;
  `Dictionary`, unas 4 000 operaciones por segundo. La pila admite entre ~830
  y ~1250 llamadas anidadas (según el marco) antes de `RT019`, que no se
  puede atrapar (`pila i`).

## 10. Herramientas y CLI

- **[CLI-1]** **Con `target: wasm` en el yaml, `--run` ejecuta en el intérprete sin
  avisar** (`compiler/driver/pipeline/`), aunque el propio driver dice que
  ejecutar en otro motor del que se pidió no puede pasar en silencio.
- **[CLI-2]** **La ayuda de `python compiler/main.py --help` está desactualizada** (texto de
  `compiler/cli/args.py`; `docs/source/flags.md` está bien): `--emit-hir` dice que escribe un
  `.phir.txt` y que requiere protobuf (ninguna de las dos); `--emit-stage` no
  lista `desugar`; `--stdin` no menciona `--emit-stage`; `--emit-ast-json`
  dice "JSONARCHIVO".
- **[CLI-3]** **`#test <fase desconocida>` sale con 0** (lista las fases), mientras que
  `--emit-stage` con una fase desconocida sale con 2.

## 11. Windows

- **[WIN-1]** **Imprimir caracteres fuera de cp1252 con la salida redirigida es un
  ICE000** (el UB-1, abajo). La suite no lo ve porque corre en modo UTF-8.
- **[WIN-2]** **El `linker` autodetectado puede ser el `link.EXE` de Git** (coreutils,
  no un enlazador); `--init-config` lo escribe en el yaml. El mismo problema
  aparece al construir el backend con un `clang++` suelto: la guía
  [`cmake/README.md`](cmake/README.md) explica cómo usar MSVC.
- **[WIN-3]** La suite solo corre en Ubuntu en la CI (el build sí corre en los tres
  sistemas): lo específico de Windows no lo ve un workflow. En esta máquina
  la suite pasa entera sin variables de entorno.
- **[WIN-4]** **El código de salida de `main` no se trunca a 8 bits en el
  intérprete**: con `return -2;`, en Windows el intérprete sale con
  4294967294 y el target web con 254 (la referencia dice que se toman los 8
  bits bajos, como en POSIX). Reproducir: `test/bootstrap/v1/bordes.srcx`.
  (Lo encontró `utils/differential.py`.)

## 12. Repositorio

- **[REPO-1]** **`backend.yml` y `bootstrap.yml` solo corren a mano** (Actions → "Run
  workflow") hasta que la VM y la V1 se pongan al día: fallan por las 17
  pruebas de `backend` de la sección 1 y las 20 de la sección 3, y en cada
  push salían rojos por algo ya sabido. Sus disparadores están comentados en
  el propio workflow, con la nota de restaurarlos. **No es que pasen**: siguen
  fallando si se lanzan, y `release.yml` (corre `python test/main.py --todo`,
  que incluye las dos categorías) no publicará la 0.4.1 hasta que pasen.
- **[REPO-2]** **`tests.yml` falla en GitHub y no en local, por archivos que no se
  versionan**: en el commit `130b528` la CI dio 1811 de 1858 pasadas, 38
  fallidas y 9 omitidas; en local, 1850 pasadas y 0 fallidas. Las 38 tienen
  la misma causa: ese commit añadió `tooling/` al `.gitignore` (y `Procfile`
  ya estaba), así que en un checkout limpio no existen, y dependen de ellos:
  - `test_extension_vscode` (14) y `test_paquete_vsix` (5): leen
    `tooling/vscode/` (`package.json`, la gramática, los fragmentos,
    `generar.py`, `empaquetar.py`, `lanzar.py`);
  - `test_lsp_consultas` (6) y `test_servidor_lsp` (11): importan
    `tooling.lsp`. **No es solo de las pruebas**: `python compiler/main.py --lsp`
    en un clon del repositorio termina en `ICE000` (`ModuleNotFoundError:
    No module named 'tooling'`, `compiler/cli/__init__.py:200`);
  - `test_depurador_dap` (1): lanza `tooling/vscode/depurar.py`;
  - `test_playground::test_el_procfile_publica_el_servidor` (1): lee el
    `Procfile`.

  Hay que elegir entre versionar `tooling/` (y el `Procfile`) o sacar del
  clon público lo que depende de ellos (la bandera `--lsp` y esas pruebas);
  hoy el repositorio publicado promete un `--lsp` que no tiene.
- **[REPO-3]** `docs.yml` fallaba en el commit `130b528` por tres advertencias que `-W`
  convierte en errores: un enlace de ROADMAP.md a `version.py` dentro de una
  medalla, que `conf.py` no reescribía, y dos bloques `code-block:: suriax`
  en `type_system.rst` (el lexer se registra como `srcx`). Corregido en el
  árbol de trabajo y verificado en local con las versiones de la CI
  (Sphinx 9.1.0, en un entorno aislado con Python 3.14: el build con `-W`
  sale con 0). Falta verlo en verde en el próximo push.
- **[REPO-4]** `ci.yml` y `docs-examples.yml` pasan en la CI.
- **[REPO-5]** **Aviso del compilador en el constructor de `Machine` (`backend/src/vm/machine.hpp`)**: el orden de
  inicialización de `limite_bytes_` y `traza_` (`-Wreorder-ctor` en Clang,
  `-Wreorder` en GCC). Inofensivo, pero ensucia el build.
- **[REPO-6]** **Falta un archivo que se cita**: `docs/propuesta_vm_bytecode.md` (lo citan
  `docs/source/internals/interpreter.md`, que lo llama "regla no negociable",
  `runtime/interpreter/readme.md` y el ROADMAP).
- **[REPO-7]** **`test/docs_examples.py` cita `test/e2e/test_docs_examples.py`, que no
  existe**: los ejemplos de la documentación solo los comprueba el workflow
  `docs-examples.yml`, no `python test/main.py`.
- **[REPO-8]** **`test_escalado_lineal_del_frontend` tiene un umbral frágil**: si su
  medición dura menos de 10 ms la declara no fiable y se omite; en una
  máquina más rápida puede pasar a menudo.
- **[REPO-9]** **`test/web/fixtures/IO.stdp.phir` no está en forma canónica** (mismos
  datos, otro orden de los maps), y **`compiler/hir/schema.py::_leer_campo`**
  descarta en silencio una línea del `.proto` que no entiende.
- **[REPO-10]** **`.suriaX_config.yaml` está en `.gitignore`** y una prueba habla de "la
  configuración que se distribuye": hoy se omite diciéndolo.

## 13. Límites del lenguaje que parecen errores

No son fallos: son cosas que el lenguaje todavía no tiene. Se listan porque
quien las encuentra suele pensar que algo se rompió. Cada uno se ve con
`bash test/known_issues/run.sh limites/<programa> i`.

- **[LIM-1]** **Las lambdas no escapan, y no hay clausuras que sí lo hagan**: una
  lambda solo es el argumento de un parámetro `fn(...) -> R`, y ese parámetro
  no se guarda ni se devuelve (`SEM051`); para guardar una función recibida
  se declara `(fn(...) -> R)?`, que no admite lambdas. Una función genérica,
  un prototipo o un método de un tipo genérico no pueden ser valores
  (`SEM044`). Un "modo no seguro" para escapar de estas reglas, como el
  `unsafe` de Rust, está anotado como idea para después
  ([ROADMAP](ROADMAP.md#después-de-la-041-ideas-y-lo-decidido)). (`l01_lambda_escapa`, `l02_generica_valor`)
- **[LIM-2]** **Una lambda que lee lo que la función que la recibe está modificando**
  (`v.sort_by` con una lambda que lee `v`) es `RT001` al ejecutar: no se
  detecta al compilar. (`l03_lambda_lee_v`)
- **[LIM-3]** **Un enum sin datos no cumple `Print`**: al ejecutar es un entero, y su
  `__print__` no se llamaría. (`l04_enum_print`)
- **[LIM-4]** No hay bucle `for` ni un concepto de recorrido (iterador o rango): todo
  bucle es un `while`. Van juntos en una versión posterior. (`l05_for`)
- **[LIM-5]** **No hay estrechamiento tras `if (x != null)`**: un `T?` se desenvuelve
  con `match` (`case null` / `case v`) o con `??`. (`l06_estrechar`)
- **[LIM-6]** **`??` no suelta `mutable`**: con `q: (int ptr mutable)?`, `q ?? &n` exige
  que `&n` sea `int ptr mutable` exactamente. (`l07_mutable`)
- **[LIM-7]** **Un `T? ptr` no es un sujeto opcional** para `match`: se desenvuelve el
  `T?` al que apunta; el mensaje (`SEM001: 'v' no está declarado`) no dice
  por qué. (`l08_opcional_ptr`)
- **[LIM-8]** **Un trait de otra librería no puede ser cota** (`SEM021`) ni escribirse
  en `@impl(lib.Contrato)`. (`l09_trait_otra_lib`)
- **[LIM-9]** `.name` de un enum solo vale sobre un item escrito (`TType.PLUS.name`), no
  sobre una variable. (`l10_name_variable`)
- **[LIM-10]** No hay tablas Unicode en la V1 (ver `docs/source/internals/selfhost.md`); las
  subcadenas sí existen (`text.slice`).
- **[LIM-11]** **Un bloque de `mem` guardado en un campo es del struct que lo guarda**
  (se copia y se libera con él, como el buffer de un `std::vector`). Un
  struct no puede PRESTAR un bloque ajeno en un campo: para prestar está un
  parámetro `ptr`. (`l11_bloque_en_campo`)
- **[LIM-12]** **Copiar un struct copia todo lo suyo**, incluido el almacenamiento de sus
  vectores. `var vec.Vector<int> b = a;` cuesta O(n); para no copiar se usa
  `move` o un `ptr`. (`l19_copia_vector`)
- **[LIM-13]** No hay literales de arreglo (`[1, 2, 3]`) ni arreglos nativos
  (`int xs[3]`); `int vec.Vector v[5];` sí existe. (`l13_literal_arreglo`,
  `l13b_literal_arreglo`, `l18_vector_decl`)
- **[LIM-14]** Un `-/` dentro de un comentario de bloque lo cierra (no se anidan).
  (`l14_comentario`)
- **[LIM-15]** Un tipo recursivo se enlaza por puntero (`struct { Node ptr? next; int v; }
  Node;` compila y corre), pero un puntero no posee: no hay un tipo que sea
  DUEÑO de sus hijos (lo que en Rust es `Box<T>`), así que los nodos viven
  en variables, en un bloque de `mem` o en un `Vector` enlazado por índices.
  Tampoco hay una forma de sacar un valor de un campo dejando otro en su
  lugar (lo que en Rust es `mem::replace`). (`l15_recursivo`)
- **[LIM-16]** Agotar la pila (`RT019`) no se puede atrapar: un programa recursivo no
  puede recuperarse de un anidamiento demasiado profundo en su entrada.
  (`l16_rt019`)

## 14. Decisiones tomadas y sin implementar

Lo que la tanda 0 decidió y el compilador todavía no hace, cuando no tenía
ya una entrada arriba. Cada una tiene su prueba en
[`test/known_issues/test_known_decisions.py`](test/known_issues/test_known_decisions.py),
que afirma lo decidido.

- **[DEC-1]** **La asignación es una sentencia**: `x = y = 3` y `print(x = 3)`
  no deben compilar. Hoy compilan (`3 3`). Reproducir: `chained_assignment i`.
- **[DEC-2]** **Una lambda que captura `x` no puede ir en la misma llamada que
  un préstamo mutable de `x`**: `apply(&x, lambda (int a) -> int: a + x)`
  debe rechazarse al compilar. Hoy compila y da `6`. Reproducir:
  `lambda_captures_mut_borrow i`.

## Comportamiento indefinido conocido (UB → ICE000)

Un **ICE000** (error interno del compilador, exit 6) es un comportamiento
indefinido: el compilador no sabía qué hacer con ese programa. Cada caso
conocido se anota aquí con el programa que lo provoca y lo que DEBERÍA
pasar. Cuando recibe su propio error, o deja de fallar, sale de la tabla. La
meta es que se vacíe.

| UB | Programa que lo provoca | Hoy | Debería |
|---|---|---|---|
| UB-1 | En Windows, con la salida redirigida y sin `PYTHONUTF8`: `python compiler/main.py test/known_issues/programs/ub1_unicode.srcx --run interpreter > out.txt` (`stdp.println("listo ✓");`, cualquier carácter fuera de cp1252) | ICE000: `UnicodeEncodeError` en el intrínseco `__write__` (`runtime/interpreter/intrinsics/`). La VM no lo tiene | Escribir el texto (UTF-8), sin error |
| UB-2 | En Windows, una función de `#extern cpp` que lanza una excepción de C++, llamada desde el intérprete (`test/known_issues/programs/extern_excepcion.srcx`) | ICE000: `OSError: Windows Error 0xe06d7363` en `runtime/extern_cpp/`. En la VM, exit 127 sin mensaje | Terminar con un error de ejecución que nombre la función de C++ (el contrato es `extern "C"`: no se atrapa) |
| UB-3 | `cast<int>(f)` con `f` infinito o NaN (`caza3/cast_int_inf`) | ICE000: `OverflowError` / `ValueError` en `int(value)` (`_expr_cast`, en `runtime/interpreter/evaluator/types.py`, y también `calls.py`). La VM satura a `9223372036854775807` o da `0` | El mismo resultado en los dos motores: saturar o un `EXC` explícito |
| UB-4 | Un ancho o una precisión enormes en un f-string: `f"{x:99999999999d}"` (`caza3/fmt_width`) | ICE000: `MemoryError` (u `OverflowError`/`ValueError`, según el número). La VM escribe sin fin (ver 3c) | Un tope al compilar, con su error |
| UB-5 | Una ruta con `\0` en `sistema.archivos` (`caza3/nul_path`) | ICE000: `ValueError: embedded null character`, porque solo se atrapa `OSError`. Un `catch (e)` no lo ve | `ErrorDeArchivo` (EXC003), y la VM igual (hoy corta la ruta) |
| UB-6 | Leer una celda de `mem.reserve<int>` que nunca se escribió y operar con ella (`caza3/uninit_cell`) | ICE000: `TypeError: … 'NoneType' and 'int'`; si solo se imprime, sale `null` para un `int`. La VM lee `0` | Un `RT` que diga que la celda no está inicializada |
| UB-7 | Un prototipo `__x__` del usuario con otra firma que la primitiva (`caza3/host_handle`) | ICE000: `TypeError` sobre un `Block`. En la VM, un handle crudo o un segfault (ver 3c) | Rechazarlo al compilar |
| UB-8 | `proc.salir(n)` o `tiempo.dormir(n)` con `n` fuera de 32 bits (`caza3/exit_huge`) | ICE000: `OverflowError: Python int too large to convert to C int`. La VM trunca y sale con 0 | `ValorInvalido`, o un código de salida definido |
| UB-9 | `text.repeat("ab", 2^62)` | ICE000: `MemoryError`, tras ~47 s | `RT023` (sin memoria), como `mem.reserve`, y comprobar el tamaño antes de construir |

Si encuentras un ICE000 que no está aquí, es un UB nuevo: anótalo con el
programa mínimo que lo reproduce.
