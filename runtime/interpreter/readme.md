# `runtime/interpreter` — intérprete tree-walk (sobre el HIR)

Ejecuta el **HIR** (la IR serializada en protobuf, contrato del frontend) para
ver salidas reales y probar librerías/lógica sin el backend C++. Es la
ruta de ejecución del target `interp` (ver `.suriaX_config.yaml`).

**Consume HIR, no AST — a propósito.** El HIR es el contrato que **desacopla**
el frontend de sus consumidores: el mismo HIR lo ejecuta este intérprete
(Python) y lo baja el backend nativo (C++ → MIR → VM). Construir el intérprete
sobre el HIR obliga a terminar el generador AST→HIR (Fase 5), que es trabajo
que se necesita igual, y evita tirar código cuando llegue el backend. Es la
regla no negociable de la propuesta de la VM de bytecode (el documento,
`docs/propuesta_vm_bytecode.md`, se perdió en el rescate de la 0.3.0: ver
[c_errorstfix.md](../../c_errorstfix.md)).

**Diseño completo, modelo de memoria en runtime y orden de implementación:**
[`ARQUITECTURA.md`](ARQUITECTURA.md).

## Estado actual: EJECUTA (Fase 5.5, núcleo funcional)

```
python compiler/main.py programa.srcx --run interpreter          # compila + ejecuta aquí
python compiler/main.py programa.srcx --run interpreter --time   # + tiempos por fase

python runtime/interpreter/main.py dumps/programa.srcx.phir            # resumen
python runtime/interpreter/main.py dumps/programa.srcx.phir --exec     # ejecutar
python runtime/interpreter/main.py dumps/x.phir --exec --trace-memory  # + traza
```

| Módulo | Estado |
|---|---|
| [`loader/`](loader/) | carga + validación fail-fast + **module linker** (liga main + N `.phir` de librerías, transitivo) |
| [`evaluator/`](evaluator/) | tree-walk: expresiones, control de flujo, llamadas, f-strings, `cast` (nativo + tabla `__cast__`) |
| [`memory/pointer.py`](memory/pointer.py) | **instrucciones de memoria**: celdas con estado (LIVE/MOVED/FREED), `&`, deref implícito, `move` (RT001/RT002), `free` (RT003) y el drop automático al cerrar el ámbito (`__free__`) |
| [`enviroment/environment.py`](enviroment/environment.py) | cadena de frames nombre→Cell |
| [`hook/dispatch.py`](hook/dispatch.py) | índices O(1): hooks (owner,kind) y conversiones (origen,destino) |
| [`intrinsics/`](intrinsics/) | interfaz del host: `__write__`/`suriax_write` → stdout (IO imprime sin `#extern`) y las llamadas al host de `stdlib/sistema` y `text` (lista en [`stdlib/LLAMADAS_AL_HOST.md`](../../lib/LLAMADAS_AL_HOST.md)) |
| [`values/`](values/) | modelo de valores en runtime: primitivos como nativos de Python y clases propias para lo demás |
| [`interpreter/`](interpreter/) | orquestador: globales por unidad, nivel de módulo, entrada, exit code |
| [`errors/`](errors/) | errores de runtime `RTxxx` con posición |
| [`depurador/`](depurador/) | el núcleo del depurador: puntos de parada, paso a paso, la pila y el estado de propiedad de cada variable |
| [`dap/`](dap/) | el depurador hablado en DAP (`python compiler/main.py --dap`), para un editor |

Pendiente del plan: arenas como librería y `match` con patrones más ricos.
Lo que falla hoy está en [c_errorstfix.md](../../c_errorstfix.md), incluido
el catálogo de comportamientos indefinidos (programas que acaban en `ICE000`).
Una recursión sin caso base es `RT019` (desbordamiento de pila).

Puntos clave:

- **No necesita `#extern cpp{}`.** Las primitivas del host (escribir a stdout)
  entran por **intrínsecos**: un prototipo en la librería (`fn __write__(str
  s) -> void;`) que viaja en el HIR y que el intérprete liga a una función
  Python. Un bloque `#extern cpp` también puede aportar prototipos: se compila
  con el compilador de C++ del sistema al ejecutar (`runtime/extern_cpp/`).
  La interfaz del host es la **costura
  de desacople** que ambos consumidores del HIR implementan a su manera.
- **No re-decide semántica.** Ejecuta lo que el HIR ya trae resuelto (despacho
  de hooks, propiedad, move); no reimplementa las reglas de la Semántica.
- Selección de target: `target: interp` en `.suriaX_config.yaml`, o
  `python compiler/main.py archivo.srcx --run interpreter` (`--run` sin valor usa
  el `target`, que por defecto es `native`: la VM). `compilerconfig` conserva su rol de
  elegir la ruta; los knobs del intérprete viven en la sección `interpreter:`.
- Esqueleto ya presente: `enviroment/` (scopes), `hook/` (despacho de dunder),
  `memory/` (celdas/punteros/move).

Relación con la antigua carpeta `compiler/src/intepreter/` (ya no existe; su readme
decía "tree-walk sobre el HIR"): esa nota reflejaba esta misma intención; la
implementación vive aquí, en `runtime/interpreter/`.
