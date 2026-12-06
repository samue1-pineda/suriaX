# La suite de pruebas

Cómo está organizada la suite de suriaX, cómo se agrega una prueba y por qué
tiene la forma que tiene. El runner es `test/main.py`; las utilidades que
comparten las pruebas están en `test/helpers.py`.

## Un solo comando, sin framework

Todas las pruebas del repositorio viven bajo `test/` y se corren con un solo
comando, desde la raíz:

```
python test/main.py                  # las categorías de siempre
python test/main.py unit fuzz        # solo esas categorías
python test/main.py backend/test_vm  # solo los módulos que empiezan así
python test/main.py --todo           # todas, también las de a pedido
python test/main.py --json out.json  # además, un resumen para la CI
```

El runner es propio y no usa un framework externo: una prueba es una función
`test_*` sin argumentos, en un módulo `test_*.py` dentro de la carpeta de su
categoría, que lanza `AssertionError` al fallar. Así la suite corre con una
instalación pelada de Python, que es la misma promesa que hace el compilador
(`e2e/test_stdlib_only.py` lo comprueba bloqueando `yaml` y
`google.protobuf`).

Cuando una aserción falla, el runner dice dónde (archivo y línea de la
prueba, no del runner), qué (la línea de la aserción) y por qué (los valores
locales, recortados a unos cientos de caracteres). Un módulo que no se puede
importar, o una prueba que termina el proceso (`SystemExit`), es un fallo
reportado y la corrida sigue: un runner caído ocultaría el resultado de todos
los demás. Una categoría desconocida es un error, no una corrida de cero
pruebas que sale con 0. `unit/test_runner.py` fija todo esto dándole al runner
real módulos de prueba falsos.

## Las categorías

| Categoría | Qué cubre | Cuándo corre |
|---|---|---|
| `unit` | Una pieza del compilador o del tooling, sin pasar por la CLI cuando no hace falta: lexer, parser, tipos, HIR, HTIMS, canales del LSP, la frontera entre compilador y tooling, la documentación. | siempre |
| `grammar` | La gramática regla a regla, en tres niveles: forma del AST (`test_grammar_ast.py`), código de error exacto (`test_grammar_errors.py`) y ejecución (`test_grammar_exec.py`). | siempre |
| `negative_tests` | Cada diagnóstico se dispara en su caso y no en otros, y un programa válido no produce ninguno. | siempre |
| `snapshot` | Golden de los contratos entre fases (AST-tipado en JSON, HIR en texto). | siempre |
| `e2e` | Programas compilados y ejecutados de punta a punta, la CLI, el depurador, el servidor de lenguaje, el playground y el diferencial con el target web. | siempre |
| `fuzz` | Entradas adversariales y escala. | siempre |
| `known_issues` | Un programa mínimo por cada error abierto de `c_errorstfix.md`, marcado como fallo conocido. | siempre |
| `regression` | Pruebas escritas como un `.srcx` con sus expectativas dentro (estilo lit). | siempre |
| `backend` | La VM de C++ contra el intérprete. | a pedido |
| `bootstrap` | El compilador escrito en suriaX (V1) contra el de Python (V0). | a pedido |

`backend` y `bootstrap` **comparan dos implementaciones**, son las más lentas
y no hace falta correrlas en cada cambio: se piden por nombre o con `--todo`
cuando se toca lo que prueban. En la CI cada una tiene su workflow con filtro
de rutas, y el release corre todo.

Junto a las categorías hay dos carpetas que no se descubren solas:

- `test/web/` es la suite del backend web (TypeScript), con el test runner de
  node. La engancha `unit/test_web_backend.py`, que la ejecuta con
  `node --test`: sigue habiendo un solo comando.
- `test/manual/` son utilidades que se corren a mano, como el volcado de
  tokens de `test/manual/lexer/run_lexer.py`.

## Los cuatro resultados

Cada prueba termina en uno de cuatro estados, y ninguno se disfraza de otro:

| | Resultado | Significa |
|---|---|---|
| ✓ | pasada | se ejecutó y no lanzó nada |
| ✗ | fallida | lanzó una aserción o cualquier otra excepción |
| ○ | omitida | llamó a `helpers.omitir(motivo)`: no se ejecutó, y se dice por qué |
| ◇ | conocida | lleva `@helpers.known_issue(id, motivo)` y su aserción falla |

Una omisión o un fallo conocido no hacen fallar la corrida (el código de
salida depende solo de los fallos), pero se listan con su motivo en la
consola, en `--json` y en el resumen de la CI. `--json` escribe el recuento,
la lista de fallos (con archivo y línea) y la de omitidas (con motivo): es lo
que el workflow convierte en la medalla y en el informe del job.

### Omitir: `helpers.omitir`

Una prueba que depende de algo que no es del compilador —node, el binario
`suriax-hir` de la VM, el módulo nativo `memory_c`, un compilador de C++,
`pyyaml`, `protoc`, git— llama a `omitir(motivo)` cuando falta. El motivo dice
qué falta y, si aplica, cómo conseguirlo: es lo único que verá quien lea el
resumen.

`omitir` lanza `Omitida`, y el runner la cuenta aparte. La alternativa, salir
de la prueba con `return`, la contaría como PASADA: una suite corrida sin
node, sin la VM o sin `memory_c` daría el mismo verde que una que lo ejecutó
todo, y la medalla sumaría como probado lo que nadie probó. Por la misma
razón:

- una prueba que regenera su golden (`SURIAX_UPDATE_GOLDEN=1`) queda omitida,
  no pasada (`snapshot/test_golden.py`);
- una prueba que valida la configuración del repositorio se omite si el
  repositorio no trae una (`.suriaX_config.yaml` está en `.gitignore`), en vez
  de validar los valores por defecto sin haber leído ningún archivo;
- una prueba cuya premisa dejó de cumplirse (por ejemplo, que `array.vector`
  declare algún tipo función) se omite diciéndolo, en vez de pasar sin medir
  nada.

### Fallos conocidos: `@known_issue`

Un error abierto de `c_errorstfix.md` se prueba con una prueba que afirma el
comportamiento **correcto**, nunca el de hoy por ser el de hoy, marcada con
`@known_issue(id, motivo)` (como el `XFAIL` de LLVM). El runner la trata así:

- falla con `AssertionError`: es un fallo conocido, se lista con su id;
- PASA: la corrida **falla**, porque el error se arregló y hay que quitar la
  marca y cerrar la entrada (si no, el arreglo pasaría sin que nadie lo sepa);
- falla con otra excepción: es un fallo normal, porque un crash distinto no se
  esconde detrás de la marca;
- el id no existe en `c_errorstfix.md`: es un fallo, porque la marca no puede
  apuntar a nada.

La categoría `known_issues` reproduce cada entrada abierta con el programa
mínimo de `known_issues/programs/`. El oráculo es el intérprete: una entrada
de la VM o del target web se prueba ejecutando el mismo `.phir` directo en el
motor y comparando con él. No se usa `--run compiler`, porque cuando la VM
rechaza un programa cae al intérprete con un aviso, y la comparación pasaría
sin probar nada.

## Cómo se agrega una prueba

- **Una prueba de Python**: una función `test_<lo_que_comprueba>` en el
  módulo de su tema, dentro de la categoría que le toca. El nombre dice qué
  comprueba; el docstring, solo si agrega lo que el nombre no dice (la regla
  del lenguaje que se prueba, por qué un caso límite importa). Los módulos
  importan de `helpers` (`run_source`, `run_program`, `run_project`,
  `assert_output`, `analyze`, `error_codes`, `omitir`, `known_issue`...).
- **Un diagnóstico**: en `negative_tests/`, comprobando el CÓDIGO (y, cuando
  importa, la línea y la columna), nunca el texto del mensaje: los mensajes se
  reescriben y los códigos son el contrato estable con el editor y la CI. El
  texto solo se mira cuando el arreglo ES el mensaje. Junto al caso que
  dispara el diagnóstico va la forma válida que no lo dispara: un aviso que se
  disparara siempre tendría razón siempre y acabaría ignorándose.
- **Una prueba de regresión**: un `.srcx` en `test/regression/` con sus
  directivas (ver abajo). No hace falta escribir Python.
- **Un programa de la serie de excepciones**: un `.srcx` junto a su
  `.salida` en `test/e2e/excepciones/`; `test_excepciones.py` genera sola su
  función `test_<nombre>`. Un programa que debe terminar con error lo dice en
  su cabecera con `codigo: <salida> <diagnóstico>` (p. ej. `codigo: 70 RT020`).
- **Un error abierto**: una prueba que afirma lo correcto, con
  `@known_issue(id, motivo)` y la entrada correspondiente en
  `c_errorstfix.md`.

## Las pruebas de regresión estilo lit

`test/regression/` sigue la idea de lit/FileCheck de LLVM: la prueba es un
`.srcx` y sus expectativas van dentro, en comentarios. `lit.py` lee las
directivas y ejecuta; `test_regression.py` genera una prueba por cada `.srcx`
(recursivamente) y por cada motor de su `RUN`, con nombre
`test_<ruta>__<motor>`.

| Directiva | Significa |
|---|---|
| `// RUN: interp vm web` | motores donde se ejecuta (`interp` si no se dice) |
| `// CHECK: texto` | una línea de la salida contiene `texto`, después de la coincidencia anterior |
| `// CHECK-NEXT: texto` | la línea inmediatamente siguiente contiene `texto` |
| `// CHECK-NOT: texto` | ninguna línea entre la coincidencia anterior y la siguiente lo contiene |
| `// EXIT: n` | código de salida del programa (0 si no se dice) |
| `codigo; // ERROR: SEM011` | el compilador da ese error en esa línea (varios códigos separados por espacio) |
| `codigo; // WARNING: SEM030` | igual, para un aviso |
| `// XFAIL: VM-8` | fallo conocido en todos los motores, con el id de su entrada en `c_errorstfix.md` |
| `// XFAIL: vm=VM-8 web=WEB-6` | fallo conocido solo en esos motores |
| `// REQUIRES: vm` | se omite, diciéndolo, si falta la VM (o `node` para `web`) |

Reglas que hacen que una prueba diga lo que parece decir:

- Una directiva desconocida o mal escrita es un **error** de la prueba, no se
  ignora: si se ignorara, la prueba dejaría de comprobar algo sin decirlo.
- Con algún `ERROR` o `WARNING` la prueba **solo compila**, y no puede tener
  `CHECK`. Los errores (y los avisos, si se anotó alguno) tienen que ser
  EXACTAMENTE los anotados: uno de más o de menos es un fallo. Sin `ERROR`, el
  programa tiene que compilar sin errores.
- `XFAIL` se traduce a `@known_issue`, con las mismas reglas: si la prueba
  pasa con la marca, la corrida falla.
- Cada prueba corre en un temporal con la `lib/` enlazada; se compila a
  `.phir` y se ejecuta en el motor pedido. De la salida se quitan las líneas
  que escribe el compilador, que no son del programa.

## Por qué la suite tiene esta forma

### Diferenciales: dos implementaciones, una respuesta

Buena parte de la suite no compara contra un valor escrito a mano sino entre
dos implementaciones del mismo contrato. Si dos ejecutores discrepan, son dos
lenguajes; si dos lectores del HIR discrepan, uno interpreta el contrato a su
manera, y eso es un error del contrato, no del consumidor.

- **Lector C++ contra lector Python** (`backend/backend_cpp_support.py` y los
  `test_backend_cpp_*.py`): las vistas `--pretty`/`--summary` de un mismo
  `.phir` tienen que ser idénticas **byte a byte**. Una vista "parecida" no
  probaría nada: el diferencial solo sirve mientras la comparación sea exacta.
  El programa de referencia toca cada forma del esquema al menos una vez: es
  más barato de mantener que N programas pequeños y falla antes. Ampliarlo es
  la forma de estrenar una construcción nueva en el diferencial.
- **VM contra intérprete** (`backend/vm_diferencial_support.py` y los
  `test_vm_diferencial_*.py`): el intérprete es el **oráculo**. Un programa
  tiene que dar la misma salida, el mismo código de salida y los mismos códigos
  de error en los dos motores, sobre el MISMO `.phir`, así que una diferencia
  es de un motor y no del compilador. Hay una prueba por programa, para que el
  nombre de la que falla diga cuál. Con `esperado`, además de coincidir entre
  sí tienen que dar eso: dos motores igual de equivocados no pasan. Un programa
  que termina normalmente no deja objetos vivos; uno que aborta no se mide,
  como un proceso que muere.
- **Target web contra intérprete** (`e2e/test_web_wasm.py`): el mismo `.phir`
  en el intérprete, en WebAssembly y en el backend JS (que sale del mismo WIR
  que el WebAssembly: si difieren, el fallo está en un emisor y no en el
  lowering).
- **Memoria nativa contra Python** (`e2e/test_native_memory.py`,
  `fuzz/test_pointer_stress.py`): el core C++ de celdas y el de Python puro
  dan exactamente lo mismo.
- **V1 contra V0** (`bootstrap/`): el lexer y el parser escritos en suriaX
  contra los de Python (token a token, y el árbol en un volcado canónico que
  los dos saben escribir); el `.phir` de la V1 contra el de la V0, byte a
  byte; y los diagnósticos (la lista completa, en orden, con archivo, código,
  línea y columna; el texto es de cada una). El diferencial del lexer encontró
  un error en la V0 (un dígito no ASCII como `²` era un fallo interno): al
  reescribirlo hubo que decidir qué es un dígito.
- **El codec propio contra `google.protobuf`**
  (`unit/test_hir_reproducible.py`): el emisor y el lector del proyecto son del
  mismo autor y podrían compartir un malentendido del formato, así que los
  bytes los parsea `google.protobuf` con un descriptor generado por `protoc`.
  Se compara el mensaje y no los bytes, porque el orden de un `map` no es
  parte del dato.

### El corpus de diagnósticos se cosecha solo

`bootstrap/test_diagnosticos_v1.py` no tiene su propia lista de programas:
captura al vuelo cada fuente que las pruebas negativas y de gramática le pasan
a `helpers.error_codes`, así que una prueba negativa nueva es también un caso
del diferencial V1/V0 sin escribirla dos veces. Una cosecha vacía es un fallo:
si las pruebas dejaran de llamar a `helpers.error_codes` (un `from helpers
import error_codes` se salta el parche), la comparación pasaría sin comparar
nada. Un código entra en la lista de la V1 cuando la V1 lo da en todos los
sitios donde lo da la V0; un programa que usa uno que todavía no da es
PENDIENTE, y una prueba aparte los cuenta.

La contrapartida: una prueba que usa sintaxis que la V1 no conoce (lambdas,
`??`, enums genéricos, cotas) no puede pasar por `error_codes` ni por
`assert_ok`. Esas pruebas llaman a `analyze` directamente, y su módulo lo dice
en la cabecera.

### Bootstrap: el punto fijo y sus tiempos

`bootstrap/test_punto_fijo.py` sigue las tres etapas clásicas: la V0 compila
la V1 (A); A, corriendo en la VM, compila el mismo fuente (B, y `B == A` dice
que la V1 hace lo que hace la V0); B compila otra vez (C, y `C == B` dice que
el compilador autocompilado es estable). Cada etapa compara todas las unidades
y la lista de unidades. La V1 pasa del límite de pasos por defecto de la VM,
así que corre con `--pasos 0`; `--memoria` deja medido su pico y que no fuga.

Cada etapa tiene un límite (`SURIAX_LIMITE_ETAPA`, 600 s por defecto, unas 50
veces lo que tarda en una VM Release). Con una VM de sanitizador la prueba se
omite: con ASan en Debug cada etapa tarda unas dos horas (medido: 7005 s; con
optimización, 776 s), y el punto fijo bajo ASan se corre a mano en cada hito.

`bootstrap/test_v2.py` usa la V2 (la V1 compilada por sí misma) como
compilador sobre todo el corpus. Es redundante con el punto fijo, pero prueba
algo más: que la VM corre igual el compilador autocompilado. También fija la
reproducibilidad: los mismos bytes en otra carpeta (más profunda, con espacios)
y con la stdlib en otro lugar, porque las rutas que viajan en el HIR son
relativas a su raíz. `bootstrap/test_semilla.py` comprueba que la semilla
versionada (`selfhost/seed/`) es la V1 de hoy y se reproduce a sí misma.

### Golden pequeños, y un golden que falta es un fallo

`snapshot/test_golden.py` congela la forma del AST-tipado y del HIR para que
un cambio accidental de contrato salte ahí y no tres fases más abajo. Solo se
congelan programas pequeños y estables: un golden gigante se vuelve ruido que
nadie revisa, y cada cambio legítimo obliga a regenerar a ciegas. Regenerar
(`SURIAX_UPDATE_GOLDEN=1 python test/main.py snapshot`) deja la prueba omitida
y el cambio se revisa en el diff. Un golden que falta es un FALLO: si se
escribiera con la salida de hoy, el esperado saldría de lo mismo que se está
probando. Cuando difiere, se muestra la primera línea distinta: un diff
completo de un AST en JSON es ilegible en la consola.

### Fuzz y escala

`fuzz/test_stress.py` tiene dos objetivos. Robustez: una entrada adversarial
(anidamiento extremo, cadenas enormes, basura aleatoria con semilla fija para
que el fallo sea reproducible) falla con un diagnóstico limpio o compila, nunca
con un traceback. Escala: cada pasada es O(n), y un cambio que introduzca
cuadraticidad se nota al comparar 200 contra 800 funciones (un pipeline lineal
tarda unas 4 veces más; uno cuadrático, 16; el umbral es 10). Los umbrales son
generosos a propósito: detectan un salto de complejidad, no miden la máquina.
Por debajo de 10 ms el ruido del reloj domina la razón y no se compara.

El límite de anidamiento es **del lenguaje** (`MAX_NESTING`, `PAR025`), no de
la pila de quien compila, y se prueba con el límite de recursión por defecto
de Python a propósito: el resultado no puede depender de cuánto margen trajo
quien llama. Lo que el parser acepta tiene que poder con todas las fases
siguientes, y lo fija ``driver``, por donde entran la CLI y el playground.

### Pruebas que fijan una decisión, no un caso

Varias pruebas existen para que una propiedad no se erosione sola:

- `unit/test_frontera_tooling.py`: el compilador no importa al tooling; se
  comprueba sobre el código fuente (sin importar nada), y la lista de cruces
  conocidos solo puede encoger.
- `unit/test_driver_sin_cli.py`: el pipeline no imprime nada por su cuenta,
  porque basta un `print` de más para volver a atar el compilador a una
  terminal.
- `unit/test_dispatch_completo.py`: las tablas de despacho de la Semántica
  cubren todo el AST; un nodo sin handler se detecta al añadir la clase, no
  cuando alguien compila un programa que la usa.
- `unit/test_docs_al_dia.py`: los inventarios de la documentación (hooks,
  banderas de la CLI, códigos de salida y de error, tokens, versión) se
  comparan con el código. La prosa sigue siendo responsabilidad de quien
  escribe.
- `unit/test_modelo_hir_cpp.py`: el modelo C++ del HIR se versiona para que
  construir el backend no necesite `protoc` ni Python; la prueba lo regenera en
  memoria y lo compara, porque un campo nuevo que el modelo no conozca se
  saltaría al leer el `.phir` sin decir nada.
- `unit/test_hir_reproducible.py`: el `.phir` es reproducible (mismo programa,
  mismos bytes), sin lo que no valdrían los golden ni ningún diferencial.
- `unit/test_volcados.py`: dos compilaciones en la misma carpeta no leen un
  `.phir` a medias. Medido sin escritura atómica: con seis programas
  compilando a la vez durante cuatro rondas, 10 de 24 fallaban.
- `unit/test_llamadas_al_host.py`: la tabla de `stdlib/LLAMADAS_AL_HOST.md` se
  compara con la librería, el intérprete, la VM y el target web.
- `unit/test_web_backend.py`: los enums que `web/src/hir/schema.ts` copia a
  mano del `.proto` no pueden divergir; un número reservado en el `.proto` es
  peor que uno ausente, porque reutilizarlo haría que los dos lados leyeran el
  mismo byte como cosas distintas.

### Lo que se prueba a mano

Hay cosas que la suite no puede comprobar sin un programa que no está en la
máquina de pruebas, y se dice: que VS Code instala el `.vsix` se comprobó en
una carpeta de extensiones desechable (`code --install-extension X.vsix
--extensions-dir <temporal>`); la página del playground se comprobó en Chrome
sin ventana (ver `internals/playground.md`). El cliente de la extensión sí se
prueba en la suite, con un módulo `vscode` falso (`e2e/cliente_vscode/arnes.js`)
contra el servidor de lenguaje de verdad: prueba la traducción del protocolo,
no la API del editor.

### Pruebas que no ensucian el árbol

Compilar deja `dumps/` y `log/` junto al fuente, así que las pruebas que
compilan programas del repositorio (`e2e/excepciones/`, `e2e/fuego/`) lo hacen
sobre una copia en un temporal. Los temporales que tienen que estar dentro del
repositorio (porque el linker resuelve `./lib` desde ahí) llevan un prefijo
reconocible, y declaran su propio `.suriaX_config.yaml`: si heredaran el del
desarrollador, un `target: interp` haría que `--emit-hir` además ejecutara. La
`lib/` se enlaza en vez de copiarse: se prueban los archivos reales.

## Herramientas de medida (`utils/`)

No son pruebas (no pasan ni fallan): son los instrumentos con los que se
decide un cambio de rendimiento.

- `utils/bench/bench_hir.py` mide la emisión, serialización, re-parseo y
  vista de texto del HIR, y el desglose de bytes del `.phir` con el factor de
  repetición de cada partida (lo que justifica o descarta un pool). Mide con
  reloj y no con `cProfile`: el perfilador penaliza el código con muchas
  llamadas diminutas, que es justo lo que hace el emisor, y tres optimizaciones
  "obvias" según el perfil resultaron pérdidas de entre el 5 % y el 14 % con
  reloj.
- `utils/bench/bench_vm.py` sostiene la decisión de tener una VM
  (`docs/source/vm_decision.rst`). El frontend compila cada programa una vez y
  los dos motores ejecutan ese `.phir`, así que se compara la ejecución y no el
  compilador. Se mide de punta a punta (arrancar, leer, ligar, ejecutar) y se
  resta el costo fijo del programa `vacio`. Cada medida se repite y se informa
  la mediana: una sola corrida en Windows mide también al antivirus. Antes de
  comparar tiempos se comprueba que los dos motores imprimieron lo mismo: el
  tiempo de un programa que dio otra salida se reporta como error, no como
  número.
- `utils/diff/` es el diferencial reproducible entre los esquemas 1 y 2 del
  HIR y entre los compiladores V0 y V1, en los tres targets; su metodología
  está en `utils/diff/README.md`, y `run_diff.py` escribe juntos, desde los
  mismos datos, `RESULTS.md` y las figuras.
- `utils/probes/sondas_interfaz.py` mide de qué hechos de una librería depende
  el `.phir` de su importador (si un compilador incremental podría
  reutilizarlo tras un cambio).
