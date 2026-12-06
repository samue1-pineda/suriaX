# Linker de librerías y HTIMS

Dos piezas que deciden **qué vocabulario ve un programa** antes de que la
Semántica lo analice:

- el **linker** (`compiler/linker/`) resuelve `#import` / `#from` entre
  unidades del lenguaje (`.libsrx` y `.srcx`), liga sus símbolos exportados
  y detecta imports circulares. No es el linker de objetos del backend ni el
  de `#extern cpp`: liga unidades del **lenguaje**, no de la plataforma;
- **HTIMS** (*hooks / traits / intrinsics management system*,
  `compiler/htims/`) corre **antes del léxico** y responde una sola
  pregunta: ¿este proyecto extiende el lenguaje, y con qué?

Ninguno de los dos importa `compiler.config`: la configuración les llega ya
cargada. HTIMS, además, no importa nada del frontend.

## El linker

### Regla central: un módulo se llama como su alias

El alias del `#export` es el nombre **público**: el que se escribe en el
`#import` y el que prefija todo lo que la librería exporta. El nombre del
archivo solo lo localiza en disco. Los dos tienen que decir lo mismo, y
`loader.validated_alias` lo exige (`SEM010`): un `cualquiera.libsrx` que
termine en `#export as OTRO` declararía un nombre que nadie puede importar.

La única holgura es el *case*: `#import IO` encuentra `io/`, porque el case
de una carpeta es una convención del sistema de archivos, no del programa.
El alias se valida **después** de cachear (`loading._load_cached`): el
archivo es válido aunque este import lo llame mal, y un import posterior con
el nombre correcto lo encuentra sin reparsear.

Toda `.libsrx` **termina** en un `#export`; sin él no es una librería:

```srcx
fn saludar() -> void { ... }

#export as saludo     // 'as' es opcional
```

### Identidad de un tipo: `(unidad, nombre)`

Un `struct Node` declarado en `a.libsrx` se llama `a.Node` en todo el
pipeline, también dentro de `a`, donde se sigue escribiendo `Node`.
`parse_and_collect` crea el contexto semántico de la librería con
`unit=alias`, así que sus tipos nacen calificados, y `_canonicalizar`
reescribe en sitio los tipos de sus exports, métodos, hooks y conversiones
(las anotaciones se resuelven sintácticamente y dirían `Node` a secas). Es en
sitio porque el mismo `Symbol` está en el scope y en los `members` de su
tipo.

No es cosmético: los hooks, la tabla de conversiones, los dunders y el
filtro de `catch` se indexan por ese nombre. Con el nombre corto, dos
librerías que declararan `Node` compartirían entrada y el `__free__` que
corriera lo decidiría el orden de carga, sin diagnóstico. En un lenguaje
cuyo modelo es la propiedad, destruir con el destructor equivocado es el
peor fallo que puede tener un sistema de módulos.

Los **diagnósticos**, en cambio, nombran el tipo como se puede escribir
desde donde está el error (`cast<dt.float32>`, no
`cast<dt_variables.float32>`).

*Límite conocido*: el calificador es el alias del `#export`, no la ruta
completa de la unidad. Dos paquetes con un submódulo del mismo alias que
declare un tipo del mismo nombre seguirían colisionando.

**Los hooks de un tipo viven con el tipo.** Declarar un hook para un tipo de
otra unidad se rechaza, por la misma razón: la tabla de despacho es una
sola, y dos librerías colgándole un `__free__` al mismo tipo ajeno dejarían
la elección al orden de carga.

### Paquetes

Una carpeta es un paquete si contiene un archivo **padre** que termina en
`#export package as <alias>`: `main.libsrx` (convención) o
`<carpeta>.libsrx`. Cada otro `.libsrx` de la carpeta es un submódulo con el
nombre de su propio `#export`. Un solo nivel. El usuario no crea un alias por
archivo: es la forma de no contaminar el espacio de nombres.

```
stdlib/io/
├── main.libsrx      // '#export package as IO'   ← padre; sus decls = raíz
└── print.libsrx     // '#export as print'        ← submódulo 'print'
```

```srcx
#import IO;                        // el paquete entero -> IO.print....
#import IO.print;                  // solo el submódulo 'print'
#from IO.print #import __print__;  // solo ese símbolo
```

`packages.load_package` carga el padre y un submódulo por archivo, y:

- cada submódulo es una **unidad** calificada por su paquete
  (`LoadedLibrary.unit = "IO.stdp"`), para que dos paquetes con un submódulo
  homónimo no compartan `.phir`. Se fija ahí, el único sitio que conoce al
  padre, y la caché guarda el objeto ya calificado;
- hooks, dunders y conversiones de los submódulos **suben juntos** al padre:
  quien importa el paquete los hereda sin nombrar el submódulo. Si un
  `__cast__` se quedara abajo, `cast<dt.int8>(x)` sería `SEM016` en el
  consumidor aunque la librería lo declarara;
- un submódulo que no compila no impide cargar el paquete: sus errores
  quedan **pendientes** en `LoadedLibrary.fallidos` y se reportan en la
  línea del import que lo pida (`loading._reporta_fallido`). Un paquete se
  carga entero en su primer import, y un submódulo roto que el programa no
  usa no debe impedirle compilar.

Un submódulo que importa a un **hermano** mientras su paquete se carga
(`pk/b.libsrx` con `#import pk.a`) carga solo ese archivo
(`loading._hermano`): recargar el paquete sería un ciclo. Un ciclo real
entre hermanos sigue siendo `SEM010`.

### Resolución de rutas (`resolver.py`)

Orden de búsqueda (`search_paths`), sin duplicados:

1. el directorio del fuente que importa;
2. si ese directorio está dentro de un paquete, la carpeta que **contiene**
   al paquete más externo: así un submódulo encuentra a su hermano y un
   programa guardado dentro de su paquete lo encuentra;
3. las rutas de `libraries.libsrx_paths` del `.suriaX_config.yaml`,
   relativas a la **raíz del proyecto** (el directorio del yaml), nunca al
   CWD (por defecto `./lib`);
4. la **stdlib del compilador** (`stdlib_path`: `SURIAX_STDLIB` o
   `<raíz>/stdlib`).

La stdlib va la última a propósito: una librería del usuario con el mismo
nombre gana siempre, y así un proyecto puede sustituir cualquier pieza sin
tocar el compilador. Que salga de la ubicación del compilador y no de la
configuración separa dos preguntas: "¿dónde estoy instalado?" no es del
proyecto del usuario.

En cada ruta, `find_library` prefiere archivo `.libsrx` > paquete > `.srcx`.
Un import **punteado** (`IO.print`) solo lo satisface un paquete: un archivo
homónimo no puede ganarle por orden de búsqueda. El archivo **que importa**
nunca es la librería que pide (`skip`): `excepciones.srcx` con `#import
excepciones` se encontraría a sí mismo en la primera ruta; la búsqueda
sigue y encuentra la de la stdlib, y si no hay otra el diagnóstico dice que
se omitió el propio archivo. Un `.srcx` usado como librería es legal pero
emite `NOTE001`.

`ruta_publica` da la ruta con la que la unidad viaja en el HIR
(`Module.source_file`): `<stdlib>/IO/main.libsrx` dentro de la stdlib,
relativa a la raíz dentro del proyecto, absoluta fuera de los dos. Así el
mismo compilador da el mismo `.phir` en cualquier carpeta y máquina.

`_project_resolve` duplica la regla de `compiler/config/yaml_config.resolve_path`
para que el linker no dependa de `compiler.config`.

### Carga y caché

`loader.parse_and_collect` corre lexer → parser → AST-tipado → la pasada de
recolección de la Semántica en un **contexto propio**, aislado del
consumidor: el scope global de la librería no contamina el del programa. Sus
errores léxicos y de sintaxis salen cada uno con **su** archivo y su
posición, y el `SEM010` en la línea del `#import`. El pipeline de parseo se
importa de forma diferida: un fuente sin `#import` no lo carga.

Visibilidad: `internal` nunca se exporta (se filtra en el origen, también en
hooks y conversiones; solo queda su nombre en `internos`, para que el
diagnóstico diga "es internal" en vez de "no existe"); `private` sí viaja y
el consumidor decide si lo ve según esté en el mismo paquete.

La caché (`cache.py`) vive **una compilación**: cada compilación o análisis
de nivel superior empieza con `nueva_compilacion()`. En un proceso largo (el
playground, un LSP) una librería editada no puede servirse vieja ni sus
errores dejar de decirse. Dentro de una compilación, cada archivo o paquete
se parsea una vez por ruta absoluta, y la **caché negativa** (`_FAILED`)
recuerda lo que falló: una librería rota importada desde N sitios se reporta
una vez, con la ruta del archivo que la contiene. `_LOADING` detecta `A
importa B importa A` sin recursión infinita.

Rendimiento: `resolver.py` hace como mucho 2 `stat()` por candidato y no
lista directorios; `os.listdir` se paga una vez por paquete.

### Mapa

| Módulo | Responsabilidad |
|---|---|
| `resolver.py` | nombre → ruta en disco; ruta pública |
| `loader.py` | ruta → AST → símbolos; contrato `#export` y alias |
| `packages.py` | carpeta-paquete: padre + submódulos |
| `loading.py` | `load_library`: resolución, caché, paquete y hermanos |
| `cache.py` | caché por compilación y guard de ciclos |
| `library.py` | `LoadedLibrary`, el dato que produce todo lo anterior |

## HTIMS: extensiones del proyecto

Su razón de ser: que los hooks dejen de ser funciones especiales creadas por
el compilador y pasen a ser **vocabulario que declara el proyecto**.
`__print__` existe porque está en `compiler/sema/hooks/`; con HTIMS,
`__gravity__` existe porque tu proyecto lo declara.

```
config (.suriaX_config.yaml, define _root)
        │
        ▼
   ┌──────────┐   extends.srcx  ──►  calls_dir/*.py   (ast.parse, nunca import)
   │  HTIMS   │                 ──►  logic_dir/*.cpp  (llega con la VM+JIT)
   └──────────┘
        │  ExtensionSet
        ▼
  source_reader ──► Lexer ──► Parser ──► Semántica ──► HIR ──► { intérprete | MIR }
```

Funciona de punta a punta para hooks: un hook declarado por el proyecto se
descubre, amplía el vocabulario de la Semántica, se valida contra la firma
prometida, viaja en el `.phir` (`HookKind.EXTENDED` + `hook_name`, ver
[hir.md](hir.md)) y el intérprete lo ejecuta. El mismo `.srcx` en un
proyecto sin esa extensión no compila (`SEM018`).

```srcx
// juego.srcx — con extensions/calls/physics.py declarando __gravity__
hook fn __gravity__(Body ptr mutable b, int dt) -> void {
    b.vy = b.vy - 10 * dt;
}

fn main() -> int {
    var Body b = Body{ vy: 20 };
    b.__gravity__(1);
    return b.vy;          // 10
}
```

Un hook de usuario se invoca **como un método** (`b.__gravity__(dt)`): el
compilador no sabe qué significa, así que no hay sintaxis que reservarle. La
diferencia con un `dunder` es el contrato: un dunder es un método libre; un
hook declarado tiene la firma que prometió la extensión y el compilador la
hace cumplir.

### El manifiesto `extends.srcx`

Vive en la raíz del proyecto, junto al yaml. Sin él (y sin entradas
`extensions:`), la capa cuesta un `stat` y no dice nada.

```
# extends.srcx
project:   MiJuego
logic_dir: extensions/logic     # C++: la lógica
calls_dir: extensions/calls     # Python: las declaraciones
```

`calls_dir` es obligatoria; `logic_dir` es opcional para que un proyecto que
declara sin implementar todavía pueda compilar. Es un formato de
configuración, no código suriaX (la extensión `.srcx` es cosmética), y lo
lee `manifest.parse` con un parser propio: esta capa corre **antes** del
léxico, así que usar el `Lexer` sería circular, y tres claves no justifican
directivas nuevas en la gramática. A cambio cada diagnóstico sale con línea
y columna reales; un error de un valor (una ruta que no existe) se subraya en
el valor, no en la clave. No hay escapes: una ruta con `#` no es
representable.

### Las declaraciones: Python que no se ejecuta

```python
# extensions/calls/physics.py
from htims import signature

PROJECT = "MiJuego"

@signature("__gravity__", owner="Body",
           params=["Body ptr mutable", "float"], returns="void")
def gravity(body, dt):
    body.vy = body.vy - 9.8 * dt      # implementación de referencia
```

El compilador **nunca importa** este archivo: `declarations/` lo lee con
`ast.parse` y mira la forma del decorador. Compilar un `.srcx` no debe
ejecutar el `.py` de nadie (dos tests lo fijan con un efecto secundario que
no puede ocurrir). Corolario: todo argumento del decorador es un **literal**
(`EXT025`); no es una limitación del parser, es la condición para no
ejecutar nada. Por eso tampoco hay un constructor de firmas: las firmas se
escriben como cadenas.

La firma va en tipos del **lenguaje** (`"Body ptr mutable"`): su
destinatario es la Semántica, que la parsea con la gramática real y la
compara tipo a tipo con el `hook fn` escrito.

Los decoradores existen de verdad (`decl.py`) para que el archivo sea Python
legítimo —importable, comprobable por un linter, ejecutable por los tests
del usuario—, pero solo anotan la función: el registro pertenece a la
VM+JIT.

**Dos decoradores.** La línea que los separa es una pregunta: ¿el hook
necesita salir del proceso? `@signature` declara el que se resuelve dentro
del lenguaje; pedirle lógica nativa es `EXT028`. `@signature_extends`
declara el que sí la necesita y exige decirlo: sin `cxx=True` y `logic` es
`EXT029`. El opt-in **es** la verificación: un hook que baja a C++ deja de
ser comprobable por el compilador, así que sacarlo del lenguaje tiene que
ser una decisión escrita y no lo que pasa al copiar una declaración. `@hook`
es el alias obsoleto de `@signature` y se escanea con sus mismas reglas.

```python
@signature_extends("__win_open__", owner="Ventana",
                   params=["int", "int"], returns="Ventana ptr mutable",
                   cxx=True, logic="win_open_cpp")
def win_open(w, h):
    raise NotImplementedError("lo implementa logic_dir/win_open.cpp")
```

### Configuración a mano y nombre del proyecto

Las extensiones también se declaran en el yaml (`extensions: - path:
plugins/physics.py`). Las dos fuentes se validan igual y se funden en un
solo `ExtensionSet` inmutable y de orden determinista (`registry.build`);
el mismo archivo por las dos vías cuenta una vez. El nombre del proyecto lo
declara la extensión (`PROJECT` en su `.py`), con el manifiesto y el yaml
como respaldo. El compilador **no reescribe el yaml**: completa la
configuración en memoria (`discover`), y `--emit-extensions` muestra las
líneas que se pueden copiar.

### Severidad: todo `EXT0xx` es crítico

Un manifiesto malformado o un directorio que no existe **detiene la
compilación** (exit `4`) antes de tokenizar: el vocabulario del lenguaje
depende de esto, y compilar contra un conjunto de extensiones a medias
reportaría en el `.srcx` errores que son del manifiesto. Por lo mismo
`build` devuelve `(None, errores)` y nunca un conjunto parcial. La excepción
es el canal del editor (`--emit-diagnostics`), que reporta los `EXT0xx` con
la ruta del manifiesto y **sigue** analizando el buffer: apagarle los
diagnósticos a quien está arreglando algo sería hostil.

| código | causa |
|---|---|
| `EXT001` | el manifiesto no se pudo leer (I/O, no UTF-8) |
| `EXT002` | línea malformada |
| `EXT003` | un directorio declarado no existe |
| `EXT004` · `EXT005` · `EXT006` | clave desconocida · duplicada · sin valor |
| `EXT007` | falta una clave obligatoria |
| `EXT010` · `EXT011` | el `.py` no existe · no es Python válido |
| `EXT012` | dos `PROJECT` distintos |
| `EXT020`–`EXT023` | nombre, `owner`, `returns` o `params` mal declarados |
| `EXT024` | el mismo `(dueño, hook)` dos veces |
| `EXT025` | argumento no literal |
| `EXT026` | argumento desconocido |
| `EXT027` | colisión con el vocabulario fijo |
| `EXT028` | una firma pura pide lógica nativa |
| `EXT029` | contrato con C++ incompleto |

### Fronteras

- **HTIMS no importa nada del frontend ni de `compiler.config`.** Sobrevive
  a un rediseño del frontend, y el frontend compila igual sin él
  (`test_htims_no_importa_el_frontend`).
- **Sus diagnósticos no heredan de `compiler.errors`**: `ExtensionError`
  reproduce su contrato (`.code`, `.message`, `.loc`, `.to_dict()`), así que
  el reporter, el log y el canal del editor lo tratan igual.
- **El vocabulario fijo está duplicado** en
  `declarations.vocabulary.RESERVED_HOOKS`: importarlo cruzaría la frontera,
  y un test lo compara con `HOOK_SPECS`. La frontera la paga el test.
- **El backend web no conoce esta capa**: los campos del HIR son aditivos.

### Herramientas para quien escribe hooks (`htims/utils/`)

El compilador no las usa; son para el usuario, y usan **el mismo escaneo**
que el compilador (una verificación propia acabaría discrepando):

- `check.py`: verifica las declaraciones sin compilar un `.srcx`
  (`python -m htims.utils.check extensions/calls/`);
- `srcx.py`: la línea `hook fn ... { }` que el `.srcx` tiene que escribir
  por cada firma;
- `cxx.py`: el prototipo `extern "C"` que `logic_dir` tendrá que
  implementar. Solo la declaración; un tipo sin representación decidida en
  C++ (`str`, nullables, `error T`, genéricos) se reporta en vez de
  inventarse una plausible. `extern "C"` porque quien busque el símbolo lo
  hará por su nombre.

`srcx.py` y `cxx.py` son los dos lados del mismo contrato: de una
declaración salen la implementación en el lenguaje y la nativa, sin copiar
la firma a mano.

### Qué falta

1. `--emit-lang-info` publica solo el vocabulario fijo: el LSP no autocompleta
   los hooks del proyecto.
2. Traits e intrínsecos declarados (la *T* y la *I* de HTIMS).
3. Compilar `logic_dir` de verdad y ligar `logic="..."` a su símbolo nativo.
4. Registro en ejecución, con la VM+JIT: el único paso que ejecutará código
   del usuario, y en tiempo de ejecución, no de compilación.

### Mapa

| archivo | responsabilidad |
|---|---|
| `manifest.py` | parser de `extends.srcx` con línea y columna |
| `declarations/` | escaneo `ast.parse` de los `.py` → `HookDecl` |
| `registry.py` | `ExtensionSet`: fusión de fuentes, índices, serialización |
| `decl.py` | los decoradores `@signature` / `@signature_extends` |
| `errors.py` | familia `EXT0xx` |
| `utils/` | herramientas para quien escribe hooks |
| `__init__.py` | `discover(config)`, la puerta que usa el compilador |

Pruebas: `test/unit/test_htims_*.py`, `test_hook_dispatch_key.py` y
`test/e2e/test_extensions.py`.
