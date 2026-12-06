# Driver, CLI, configuración y diagnósticos

Cuatro paquetes rodean al frontend y deciden cómo se pide una compilación,
qué se configura y cómo se informa:

| Paquete | Qué es |
|---|---|
| `compiler/driver/` | el compilador **como librería**: compila y ejecuta sin terminal |
| `compiler/cli/` | la línea de comandos: qué se pide, cómo se ve, con qué código termina |
| `compiler/config/` | el `.suriaX_config.yaml`, dependencias, logs, volcados y caché |
| `compiler/errors/` | la jerarquía de diagnósticos (`LEX`, `PAR`, `AST`, `SEM`, `HIR`, `ICE`) |

`compiler/main.py` solo prepara `sys.path` y cede el control a
`compiler.cli.main`.

## El driver: compilar sin terminal

```python
from compiler.driver import CompileOptions, compile_source, execute

resultado = compile_source("programa.srcx", CompileOptions(run=True))
if resultado.should_run:
    execute(resultado)
```

El driver separa **qué hace el compilador** de **cómo se pide y cómo se
muestra**. Todo funciona sin `argparse`, sin `stdout` y sin usar el código de
salida como canal de información. La CLI es el primer consumidor de esta
API, no su dueña: `suri run` (suriniX), el playground y el editor reutilizan
el pipeline entero sin invocar un proceso ni reimplementarlo, y deciden por
su cuenta qué imprimen.

### Entrada y salida (`options.py`)

`CompileOptions` agrupa **qué se pide** y `CompileResult` **qué salió**:
diagnósticos, métricas, artefactos escritos, tiempos por fase, el `.phir`.
El código de salida se **deriva** del resultado (`CompileResult.exit_code`),
así que otro front no tiene que reimplementar la tabla de códigos. Los
volcados `Optional[str]` distinguen tres estados que un `bool` no puede:
`None` = no se pidió, `""` = a la ruta por defecto, una cadena = esa ruta.

| código | constante | significado |
|---:|---|---|
| 0 | `EXIT_OK` | todo bien |
| 1 | `EXIT_COMPILE_ERROR` | el programa tiene errores |
| 2 | `EXIT_FILE_NOT_FOUND` | el fuente no existe |
| 3 | `EXIT_MISSING_DEPENDENCY` | falta una dependencia exigida |
| 4 | `EXIT_EXTENSION_ERROR` | `EXT0xx` (HTIMS) |
| 5 | `EXIT_CONFIG_ERROR` | `CFG0xx` crítico |
| 6 | `EXIT_INTERNAL_ERROR` | el compilador falló (`ICE000`) |

### El reporter (`reporting.py`)

El driver compila; **no** decide cómo se muestra lo que va pasando. El
protocolo `Reporter` tiene tres verbos porque es lo único que el pipeline
necesita decir hacia fuera, y la diferencia entre `info` y `warn` no es
decorativa: separa lo que un script querría capturar (los artefactos
producidos) de lo que se lee mientras se arregla algo. En una terminal es
stdout contra stderr, y confundirlos hace que `> salida.txt` se lleve los
avisos o los pierda. El defecto es `SilentReporter`: quien no pide reporter
quiere el resultado, no la narración. Métricas, artefactos y tiempos viajan
en el resultado, que es dato, no mensaje.

### El pipeline (`pipeline/`)

`compile_source` crea una `Compilation`, cuyo estado son las variables que
pasan de una fase a la siguiente y cuyo `run` es **solo el orden** de las
fases: se lee de una vez y dice qué archivo mirar cuando una fase falla.
Cada etapa es un mixin de `stages/`:

| etapa | qué hace |
|---|---|
| `setup` | configuración, extensiones (HTIMS), plan de salidas, log, dependencias |
| `source` | lectura UTF-8, léxico, volcado de tokens, `#test` |
| `frontend` | AST → AST-tipado → Semántica; métricas, notas, diagnósticos |
| `dumps` | volcados opcionales: AST-tipado (JSON) y símbolos (Mermaid) |
| `hir` | el `.phir`, sus vistas y las unidades `.libsrx` (`library_units`) |

Decisiones que se repiten en el pipeline:

- **Detiene la severidad, no la existencia de diagnósticos.** `error.blocks`
  es el único sitio que decide qué detiene: un aviso se reporta y la
  compilación sigue (también en las librerías), y "frontend OK" solo sale si
  nada bloquea. Antes de que esto fuera así, declarar algo como aviso no
  servía de nada.
- **Tras un error léxico o de sintaxis** el AST es el de la recuperación en
  modo pánico: lo que el parser saltó no está en la tabla y cada uso daría
  un `SEM001` falso. Esos diagnósticos se descartan, con la misma regla que
  el canal del editor, así que los dos dan la misma lista.
- **Una configuración crítica rota corta** (`CFG0xx`): el resto del pipeline
  resuelve rutas contra ella, y seguir sería compilar contra unos ajustes
  que el usuario no escribió. Una advertencia (falta `pyyaml`) deja seguir.
- **HTIMS corre antes del léxico** y un manifiesto roto aborta ahí (ver
  [linker.md](linker.md)).
- **Un solo lote, tres canales**: `DiagnosticsMixin._publish` dice cada lote
  en el reporter, lo deja en el log y lo suma al resultado; olvidar uno de
  los tres en un sitio era un error invisible.
- **El esquema del HIR se lee una vez por proceso** con su propia medida
  (`_load_protobuf_descriptor`), para no cobrar ese coste fijo a la emisión.
- **Las unidades `.libsrx`** (`library_units.build_library_units`) se
  compilan con un worklist, cada una con su propio pipeline y el mismo
  esquema que el programa, y se escriben junto al `.phir` principal (su
  carpeta real, que puede no ser `dumps/`) para que el consumidor las
  resuelva por ruta relativa. Construir y escribir están separados porque
  el playground solo quiere los bytes.
- **`tooling_bridge.py` es el único cruce hacia `compiler.config`**: el
  compilador no debería conocer al tooling, y mientras el driver lea el yaml
  y escriba volcados por su cuenta, ese cruce vive en un solo archivo
  (`test/unit/test_frontera_tooling.py`).
- **`RECURSION_LIMIT`** sube el límite de Python en el propio driver, no
  solo en la CLI: el parser acota el anidamiento (`MAX_NESTING`, `PAR`), y
  quien usa el compilador como librería necesita el mismo margen.

### Ejecutar es aparte (`execute.py`)

El pipeline deja el `.phir` y `should_run`, pero **no lanza** el programa:
ejecutar lo decide el llamador. Así se puede compilar sin ejecutar, ejecutar
un `.phir` ya compilado o usar otro runtime sin tocar el pipeline.
`execute` corre en proceso (el HIR ya está en memoria); con `motor
"compiler"` lo intenta en la VM (`_en_la_vm`) y, si no está construida o el
MIR no cubre el programa, interpreta **avisándolo** siempre: ejecutar en
otro motor del pedido no puede pasar en silencio. Los hooks de HTIMS solo los
puede llamar el intérprete. Los `#extern cpp` se compilan al preparar la
ejecución (`_ligar_extern_cpp`), no al compilar: emitir el HIR no exige un
compilador de C++, y un fallo ahí se avisa sin detener. El reporte de
`--debug` se cierra aquí porque incluye la traza de ejecución.

### Canales de consulta (`inspect/`, `artifacts/`)

Lo que un editor o un visualizador le pregunta al compilador sin pedirle un
`.phir`. Viven en el driver porque la pregunta es del compilador; la CLI
solo elige que la respuesta salga por stdout.

- `emit_diagnostics` (`--emit-diagnostics`): todos los diagnósticos de un
  buffer en JSON, sin escribir nada ni emitir HIR, con exit 0 aunque haya
  errores (el cliente los lee del JSON y distingue "compiló con errores" de
  "el proceso falló"). Acepta el texto en memoria (`--stdin`, un LSP) con
  el mismo decodificado que en disco. Da **rangos**: `_token_extents`
  calcula el final de cada diagnóstico a partir del token que empieza en
  su posición, sin cambiar ningún `raise`. Los `EXT0xx` van con su propia
  ruta y no abortan. Un fallo interno sale como `ICE000` entre los
  diagnósticos (con la traza completa si `SURIAX_ICE_TRACEBACK=1`), nunca
  como traceback.
- `emit_index` (`--emit-index`): lo anterior más el índice de símbolos del
  archivo para hover, ir a la definición y completar, en una pasada; sin
  índice si el parseo no fue limpio.
- `emit_stage` (`--emit-stage`): una fase, como `#test <fase>` pero pedida
  desde fuera; exit 2 si la fase no existe, 6 si el compilador falló.
- `emit_extensions` (`--emit-extensions`): lo que HTIMS descubrió.
- `artifacts.collect`: **todas** las fases como estructuras, para una
  página que las muestra una al lado de otra. Cada fase se entrega aunque
  las anteriores fallen (un programa con un error de sintaxis tiene tokens,
  y verlos explica el error); lo que no se pudo producir va como `None` con
  su motivo. El HIR solo si nada bloquea. `lex_only` es el lexer del
  compilador para colorear al escribir: un resaltador propio daría dos
  respuestas a qué es cada palabra.

Cada canal empieza con `nueva_compilacion()`: la caché del linker es de esa
consulta.

## La CLI

`cli/args.py` define las banderas (`build_parser`) y `DUENO` dice a quién
pertenece cada una: al **compilador** (hace falta para compilar o para leer
lo que la compilación produjo) o a **suriniX** (una comodidad alrededor:
preparar, medir, informar). La tabla hace ejecutable la separación y
`test_frontera_tooling.py` impide que una bandera nueva entre sin decidirlo;
`test_docs_al_dia.py` exige que `docs/source/flags.md` las documente todas.

`cli/report.py` es el único sitio que imprime: los **hechos** a stdout y los
**diagnósticos** a stderr. `print_times` usa como TOTAL el **reloj de pared**
del proceso (`ARRANQUE`, estampado en la primera línea de `compiler/main.py`)
y reporta como `arranque` lo que no cae en ninguna fase (iniciar Python,
importar el compilador): sumando solo las fases, el total daba un tercio del
tiempo real, el número equivocado para quien mide por qué tarda.

Otras decisiones de la CLI:

- todo lo que va después del primer `--` es del **programa**
  (`_separar_argumentos`), y se separa antes de que `argparse` lo vea;
- `--run` lleva un valor opcional (`compiler`/`interpreter`) y argparse se
  comería el archivo que venga detrás: `normalizar_run` junta solo los
  valores que existen;
- un fallo del compilador se muestra al estilo de Python y sale con 6;
- `cli/depurar.py` traduce las banderas escritas en la configuración del
  depurador (`--dap`) con el mismo analizador que la terminal.

## La configuración (`compiler/config/`)

`compilerconfig.py` reexporta la API de todos los módulos: el resto del
compilador importa de ahí, nunca de los submódulos.

### El `.suriaX_config.yaml` (`yaml_config/`)

`default_config()` es la **única** definición del formato: cualquier fase que
necesite una ruta o un flag lo consulta ahí. Toda ruta relativa del yaml
(`libraries.libsrx_paths`, `output.*`, `logging.dir`, `cache.dir`) se
resuelve contra la **raíz del proyecto**, el directorio del yaml, guardada en
`_root` (`resolve_path`); nunca contra el CWD, que haría que compilar desde
otro directorio cambiara en silencio dónde se buscan las librerías. El yaml
se busca subiendo desde el directorio del fuente, así que compilar desde
cualquier punto encuentra la misma configuración, y encontrarlo ya fija la
raíz aunque no se pueda leer. Sin yaml se usan los valores por defecto sin
escribir nada en disco. Las claves que empiezan por `_` (`_root`,
`_extensions`, los diagnósticos de la carga) son valores resueltos en
memoria, no del yaml.

### Validación y diagnósticos `CFG0xx`

Un yaml mal escrito se rechaza con su causa en vez de ignorarse: antes un
`target` inventado o un typo (`libsrx_path`) se descartaban en silencio y el
síntoma aparecía lejos ("no se encontró la librería X"). `validate.py`
**deriva** el esquema de `default_config()` —dos listas de claves acabarían
divergiendo— y solo declara a mano los valores de las claves enumeradas.
Comprueba, en orden: raíz mapa (`CFG003`), clave conocida con sugerencia de
la más parecida (`CFG004`), tipo por familia (`CFG005`: un `int` vale por un
`float`, un `bool` no vale por un `int`), valor admitido (`CFG006`). Solo se
aplica lo que valida.

Toda la familia es crítica salvo `CFG007` (hay yaml pero falta `pyyaml`):
el frontend corre con la librería estándar, así que no tener el lector de
yaml no puede impedir compilar, pero se avisa fuerte porque el usuario cree
que su configuración se aplica. Como `ExtensionError`, `ConfigError` no
hereda de `compiler.errors` y reproduce su contrato.

### Dependencias

Ninguna fase exige nada instalado: el HIR usa un codec propio (ver
[hir.md](hir.md)). `protobuf` es solo la referencia de una prueba cruzada y
`pybind11` construye los módulos nativos del intérprete; las dos son
**opcionales** y `--check` no falla por ellas. El target-triple se deduce de
la plataforma sin lanzar subprocesos, y `#extern cpp` se compila con el
compilador de C++ del sistema (`CXX` o los habituales): traer C++ no puede
exigir un CMake.

### Salidas

- **Logs** (`logs.py`): `log/<fuente>.log`, uno por archivo compilado, con
  todo lo que produjo su compilación (también los errores de sus
  `.libsrx`), **sobrescrito** en cada corrida: un log en *append* con todos
  los archivos y corridas mezclados era ilegible. Y `notes.jsonl` /
  `errors.jsonl` globales y acumulados, con la `unit` de cada evento. Un
  solo flush por compilación.
- **Volcados** (`dumps.py`): en `output.dumps_dir`; la carpeta se crea
  también para una ruta explícita. El `.phir` se escribe de forma **atómica**
  (temporal + rename): dos compilaciones concurrentes escriben los mismos
  `.phir` de librería, y uno truncado se leía como `schema_version 0`. La
  vista legible del HIR se escribe en streaming, así que `dumps.py` solo da
  la ruta.
- **Reporte de `--debug`** (`debug_report.py`): todo lo que produjo la
  corrida en un archivo de texto estable, sin pasadas extra; cada sección se
  escribe si su insumo existe, así un fallo temprano igual deja un reporte.
- **Caché de build** (`cache.py`): `build/cache/manifest.json` con
  invalidación por mtime + tamaño. Aún sin consumidores; es independiente de
  la caché en memoria del linker.

## Diagnósticos (`compiler/errors/`)

Todo diagnóstico hereda de `CompilerError` (`error.py`): código estable,
mensaje, ubicación (`SourceLocation`), fase y severidad, y `to_dict()` con la
forma que usan el log y el canal del editor. `ExtensionError` y `ConfigError`
reproducen ese contrato sin heredar.

**Severidad** (`Severity`), una sola escala para compilación y ejecución:
`NOTE` (informativo), `WARNING` (la compilación sigue), `CRITICAL` (detiene)
y `PANIC` (como `CRITICAL`, para violaciones de memoria y fallos internos).
`blocks()` es el único sitio que decide qué detiene.

**Errores internos** (`InternalCompilerError`, `ICE000`). Un diagnóstico
normal dice que el **programa** está mal; un ICE dice que falló el
**compilador**. Mezclarlos es el peor error en un compilador educativo:
quien aprende lee "tu programa tiene un error" y busca en su código un fallo
que no existe. Por eso un ICE tiene su propio código de salida (6), se
muestra como Python (la traza original y después código, fase y archivo),
su mensaje nombra la excepción y el sitio del compilador donde ocurrió (lo
único que ve un editor) y nunca se silencia. No lleva línea: un ICE no ocurre
en una línea del fuente, y `1:1` sería una posición falsa.

Los docstrings de cada clase de error dicen cuándo se emite y qué hacer;
el catálogo completo está en la referencia de diagnósticos.
