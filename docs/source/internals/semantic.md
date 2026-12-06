# Semántica

La fase Semántica (`compiler/sema/`) recibe el AST tipado que deja el parser
(con `restype`/`return_restype` ya resueltos desde las anotaciones) y produce
dos cosas:

```
AST tipado (Program)
      │
      ▼
  SEMÁNTICA ── analyze(program) ──┬─▶ el mismo Program, anotado en sitio
                                  └─▶ SymbolTable + lista de diagnósticos
```

La tabla de símbolos no es un dato interno de la fase: es estado persistente
del compilador (ver [design_principles.md](design_principles.md)) y viaja al
HIR. La fase la crea; el HIR la serializa.

`analyze` (`semantic.py`) es la única puerta de entrada. El resto del
compilador no conoce las pasadas internas, solo el resultado.

## Contrato de la fase

**Nunca lanza.** Los diagnósticos se acumulan en `SemanticContext.errors` y
se devuelven, igual que `Lexer.errors` y `parser.parse()`. Así una corrida
reporta todos los problemas de forma consistente. Hasta el desbordamiento de
pila se convierte en diagnóstico: las pasadas recorren las expresiones de
forma recursiva, y una construcción con miles de niveles agota la pila de
Python; `analyze` atrapa el `RecursionError` (cuando llega, la pila ya se
desenrolló y hay margen), lo reporta como `ExpressionTooDeepError` y sigue con
las pasadas restantes.

**Cero falsos positivos.** Ante un tipo desconocido la fase calla. La
inferencia es deliberadamente mínima: el visitante de expresiones devuelve el
tipo cuando es gratis conocerlo (literales, símbolos anotados, retornos) y
`None` cuando no, y ningún chequeo reporta sobre un `None`. Lo mismo vale
para la verificación de propiedad: puede dejar pasar algo que la ejecución
rechace después, pero no rechaza un programa válido.

**Un error, una vez.** Cuando algo ya se reportó (una librería que no cargó,
una aridad de tipo equivocada) los chequeos que dependen de ello callan, en
vez de encadenar diagnósticos derivados lejos de la causa.

## Tres pasadas

| # | Pasada | Módulo | Qué hace |
|---|--------|--------|----------|
| 1 | Recolección | `collect/` | Registra en el scope global todo lo declarado en el nivel superior (funciones, tipos, globales, hooks, dunders, traits, imports) sin mirar ningún cuerpo. |
| 2 | Resolución de scopes | `scope_resolver.py` + `resolution/` | Recorre cada cuerpo con un scope por bloque; resuelve cada nombre y, en el mismo punto, valida tipos, mutabilidad, aridad, propiedad y enlaza los hooks. Enlaza los tipos escritos con `TypeBinder` (`type_resolver/`). |
| 3 | Memoria ligera | `memory_check/` | `move` y `free` intra-función: uso tras move/free, doble move/free. |

**Por qué más de una pasada.** La Semántica necesita conocer declaraciones
que aparecen más abajo en el archivo (`main()` llama a una función declarada
después). Hacerlo en una sola pasada obligaría a retroceder sobre nodos ya
visitados o a prohibir declarar fuera de orden, cosa que contradice cómo se
escriben todos los programas reales. Cada pasada es O(n) en nodos y visita
cada nodo relevante una vez; tres pasadas siguen siendo O(n).

**Por qué no hay una pasada de tipos aparte.** Validar un tipo exige saber
qué scope se mira: un `type` declarado dentro de una función, o un tipo local
que sombrea a uno global, solo se resuelven bien con los scopes abiertos. Un
recorrido plano sin scopes no los ve, y el fallo aparecería lejos (un
`AST005` en el primer uso). Por eso la lógica de enlace de tipos vive en
`type_resolver.TypeBinder` y la invoca la resolución en el punto exacto en
que cada anotación importa: la firma de una función antes de su cuerpo, el
tipo de un `VarDecl` antes de comparar su inicializador, el destino de un
`cast<T>` antes de buscar la conversión. Un test
(`test_pasadas_semanticas.py`) vigila que `analyze` no vuelva a llamar a
`type_resolver` como pasada.

**Orden dentro de la resolución** (`scope_resolver.run`):

1. Se enlazan **todas las firmas** antes que cualquier cuerpo. Con recursión
   mutua (`factor` llama a `expresion` y viceversa) el llamado tiene que
   tener ya su firma canónica, o no unificaría con los tipos del llamador.
   También el tipo de las globales.
2. Se resuelven los cuerpos y las sentencias de nivel superior **en orden**.
   Una global no existe hasta su declaración: usarla antes en el nivel
   superior es `SEM045` (`_no_global_before_declaration`), porque el nivel
   superior se ejecuta en el orden en que se escribe. Solo se mira el uso
   directo; a través de una función llamada desde ahí sería decidir en
   compilación qué camino toma la función, y queda para la ejecución
   (`RT006`).
3. Con todos los cuerpos vistos, `check_copies` decide qué instancias de
   genéricos son inválidas (ver *Genéricos*).

`run_generics` es una variante que usa el linker al cargar una librería:
resuelve solo los cuerpos genéricos para saber qué copia, ordena o presta
cada uno (el consumidor lo necesita al instanciar `Vector<R>.get`). Sus
diagnósticos se descartan: salen una vez, al analizar la unidad completa.

## Estado compartido: `SemanticContext`

`context.py` define un objeto con `__slots__` que viaja por referencia entre
las pasadas en lugar de que cada una construya y devuelva estructuras
propias: la tabla, el scope actual, la función en curso, los diagnósticos y
las notas, y los registros que una pasada llena para otra:

- `fn_locals`: `id(FunctionDecl) -> {nombre: Symbol}`. Lo llena la
  resolución para que `memory_check` anote `Symbol.moved_at` sin reconstruir
  scopes.
- `fn_symbols`: `id(FunctionDecl) -> Symbol`. `collect` registra la firma
  tal como se escribió (`vec.Vector<int>`); la resolución le guarda la firma
  canónica (`vector.Vector<int>`).
- `copias`, `ordenes`, `elem_borrows`, `hashes`, `sizes` e `instancias`: lo
  que hace cada cuerpo genérico y cada llamada a un genérico, para decidir al
  final.
- `loaded_libraries`: alias de unidad -> ruta de cada `.libsrx` cargada; la
  fase HIR emite un `.phir` por unidad.
- `hook_specs`: el vocabulario de hooks **de esta compilación** (el fijo más
  el que declara el proyecto). No es una constante de módulo porque depende
  del proyecto que se compila.

Las notas (avisos que no son errores, como "un `.srcx` usado como librería")
son dicts planos; `compiler/main.py` las enruta al log, porque el frontend no
conoce el paquete de configuración.

### La unidad y los nombres canónicos

`SemanticContext.unit` es el alias del `#export` cuando se analiza una
librería (`""` para el programa principal). Un tipo es único por
**(unidad, nombre)**, no por nombre: `qualify` convierte `Node` en `a.Node`,
y ese nombre canónico es el que usan el resto del pipeline, la tabla de
hooks, la de conversiones y la de dunders. Sin la unidad, dos librerías que
declaran un `Node` cada una compartirían entrada y el hook que corre lo
decidiría el orden de carga, en silencio. El alias tiene que ser el mismo que
usó el linker al cargar la librería, o la tabla del consumidor y el `.phir`
de la librería quedarían indexados con nombres distintos.

Esto tiene consecuencias en varios sitios, que siempre se resuelven igual:

- `collect._register_type` registra cada tipo **bajo dos claves**, el nombre
  escrito (`Vector`) y el canónico (`vector.Vector`), con el mismo `Symbol`
  y no una copia. Dentro de su librería el tipo se escribe `Vector`, pero su
  identidad viaja en los tipos resueltos; sin la clave canónica, las
  consultas posteriores (el campo de `self.datos`, un literal, un hook) no lo
  encontrarían dentro de la propia librería, que es donde más se usa.
- `type_service.canonical` reescribe el núcleo nominal de un tipo (y sus
  argumentos) con el nombre canónico: `dt.int8 ptr` -> `dt_variables.int8
  ptr`, y dentro de la librería `int8` -> `dt_variables.int8`. No se puede
  atajar por "no lleva punto", porque la calificación también se añade.
  `Vector<Node>` y `Vector<a.Node>` tienen que dar el mismo tipo.
- Los tipos que llegan de la tabla (el retorno de una función, el tipo de un
  campo) se guardaron como se escribieron; la resolución los canonicaliza
  (`AssignabilityMixin._canonical`) antes de buscar en ninguna tabla. Por
  ejemplo, `cast<int>(g())` con `fn g() -> dt.int8` tiene que encontrar el
  par `int8 -> int` que declaró la librería.
- `type_service.resolve_canonical` busca un tipo por su nombre canónico
  aunque el consumidor importara la librería con otro alias
  (`#import cont.caja as cj`). Sirve para las preguntas internas (¿posee?,
  ¿es un enum?); lo que escribe el usuario se resuelve con
  `lookup_type_path`, donde un alias no importado sigue siendo un error.
- Para los mensajes, `_how_to_write` hace el camino inverso: busca el nombre
  con el que el tipo se puede **escribir** desde el scope actual
  (`dt.float32`), y comprueba que el alias lleve de vuelta al mismo tipo.
  Sugerir `cast<dt_variables.float32>(...)` cuando en ese archivo ese nombre
  no existe mandaría al usuario a un segundo error.

## Tabla de símbolos (`symbol_table/`)

Estructura sin lógica de análisis:

- `Symbol`: lo que la fase sabe de un nombre. Guarda la posición (`ln`,
  `col`) y no el nodo que lo declaró: así el volcado JSON no arrastra el
  subárbol de cada función detrás de cada símbolo. Los campos se llenan según
  `kind` (`FUNCTION`, `STRUCT`, `ENUM`, `TYPE`, `ENUM_ITEM`, `PARAM`, `VAR`,
  `FIELD`, `IMPORT`, `HOOK`, `DUNDER`); los más significativos se explican en
  su sección.
- `Scope`: dos espacios de nombres, `types` y `values`, y un padre.
  Separarlos es la misma decisión que en C: un `struct Punto` y una
  `fn Punto` no colisionan, sin lógica de desambiguación. Cada nivel es un
  `dict` (O(1)) y resolver un nombre sube por `parent`, así que el costo es
  O(profundidad de anidamiento), no O(símbolos totales). `define_*` devuelve
  `False` solo si el nombre ya existe en **ese** scope: sombrear el de un
  padre está permitido.
- `SymbolTable`: el scope global y los registros indexados por tipo:
  - `hooks`: `(dueño, HookKind, nombre) -> Symbol`. El nombre solo hace
    falta en los hooks que declara el proyecto (`EXTENDED`), cuya identidad
    no cabe en el enum; en el vocabulario fijo es `""`. Es la misma clave que
    viaja al HIR y con la que despacha el intérprete.
  - `casts`: `(tipo origen, tipo destino) -> Symbol` del `__cast__`. La
    clave es el **par** y no el dueño porque un tipo declara varias
    conversiones (`int -> int8`, `int8 -> int`, `str -> Estado`). `Type` es
    inmutable y hasheable, así que la búsqueda es O(1).
  - `dunders`: `(tipo dueño, nombre) -> Symbol`: cada tipo tiene su propio
    `__next__` sin colisionar.
  - `traits`: nombre -> firmas requeridas.
  - `scopes`: **todos** los scopes en orden de creación. La resolución los
    apila y desapila subiendo por `parent`, pero al terminar siguen ahí: una
    tabla de símbolos es un árbol (la `x` de `main` y la del bucle son dos
    entradas distintas), y el editor y los volcados la necesitan entera.
    `Scope.sid` y `Scope.label` (`'fn main'`, `'bloque @8'`) solo sirven para
    mostrarlo; ninguna decisión semántica los usa.
  - `uses`: `id(Symbol) -> [(línea, columna)]` de cada uso. Se llena donde
    se resuelve el nombre (`SemanticContext.usar`), que es el único sitio que
    sabe a cuál de dos `x` homónimas apunta; buscar el texto después
    confundiría las dos.

`to_debug_dict` proyecta las claves tupla de los registros a listas, porque
no son claves JSON válidas.

## El servicio de tipos (`type_service/`)

El sistema de tipos no es una pasada sino un servicio: las pasadas nunca
comparan `Type` a mano, consultan estas funciones. Una interfaz mal
anticipada cuesta poco (son funciones puras); cientos de comparaciones
dispersas habría que localizarlas una por una el día que cambien las reglas.
`Type` es un dataclass inmutable, así que `==` compara estructura.

**Desconocido.** `es_desconocido(t)` es verdadero para `None` (la fase no
infirió el tipo) y para `error` sin envolver: el binding de un `catch (e)`
sin tipo. `throw` acepta cualquier valor, así que de `e` solo se sabe que
llegó por la vía del error; tratarlo como un tipo concreto que no unifica con
nada lo dejaría inservible. `error T` sí dice algo.

**Asignabilidad** (`is_assignable`). Con un lado desconocido responde que
sí. Fuera de la identidad, solo cuatro reglas:

- `T` -> `T?`, recursivo en el contenido, para que las reglas compongan
  (`ptr mutable T` -> `ptr T?`);
- `error T` <-> `T`: el modelo de errores es por excepciones y `error T` es
  transparente en la ruta de éxito;
- `ptr mutable T` -> `ptr T`: soltar el permiso de escritura es seguro;
  ganarlo, nunca;
- y, en la resolución (`_assignable`), un enum -> `int` (los items son
  enteros, estilo C).

**Igualdad** (`same_type`, `_same_nominal`). Un nominal se compara por su
nombre **completo**: los dos lados llegan canónicos. Comparar por la hoja
(`Node`) unificaría los `Node` de dos librerías. Los argumentos de un
genérico son **invariantes**: `Vector<int>` no es `Vector<str>` (sin eso el
genérico sería decorativo) y `Vector<ptr mutable int>` no es `Vector<ptr
int>` aunque el puntero suelto sí se pueda degradar, porque leer el primero
como el segundo permitiría escribir por él. Los tipos función también son
invariantes en parámetros y retorno: sin varianza no hay reglas que
explicar. `same_type` es la pregunta de las posiciones que no admiten
ninguna conversión (el valor por defecto de `x ?? d`).

**Búsqueda** (`lookup.py`). `lookup_type_path` resuelve `Punto` o `dt.int8`:
la raíz de un nombre calificado se busca en el namespace de **valores** (un
módulo importado es un valor) y el resto baja por `Symbol.members`, O(1) por
salto. Sin puntos no se parte ninguna cadena. El resultado dice **por qué**
falló (`NOT_FOUND`, `NO_MEMBER`, `NOT_A_TYPE`, `OPAQUE`) para que el mensaje
sea concreto; `OPAQUE` (librería que no cargó) no produce error, porque ya se
reportó en el `#import`. `STRUCT`, `ENUM` y `TYPE` nombran tipos: un tipo
opaco de librería es, para el consumidor, indistinguible de un struct.

**Sustitución** (`substitution.py`). `substitute` reemplaza los parámetros
de tipo por sus argumentos: el campo `T ptr mutable` de un `Vector<T>`, visto
desde un `Vector<int>`, es `int ptr mutable`. Sin esto los genéricos serían
sintaxis sin significado. Recorre envoltorios, tipos función y argumentos
anidados, y devuelve el mismo objeto si nada cambia, que es el caso de casi
todos los tipos de un programa. `bindings(symbol, t)` sale vacío para un tipo
no genérico, el camino rápido.

### Qué tipos poseen (`owns_resources`)

Es la noción central del modelo de memoria (ver
`docs/source/memory_model.rst`): qué valores tiene que destruir el
compilador al cerrar el ámbito que los posee. Sin ella el drop automático
tendría que destruir todo o nada. Vive en el servicio de tipos y no en una
pasada porque es una pregunta sobre el tipo y la consultan varias etapas.

1. **Un `ptr T` no posee.** Es un préstamo: destruirlo al salir de ámbito
   destruiría el valor de otro. Esta regla es además la que hace terminar la
   recursión: un `struct { Nodo ptr sig; } Nodo` se cierra sobre sí mismo a
   través de un puntero, y ahí la respuesta es "no" sin mirar más.
2. **Un nominal posee si declara `__free__`.** Vale también para un tipo
   opaco de librería: sus campos no se ven, pero su `__free__` viaja en la
   tabla de hooks y es su contrato completo.
3. **Un `struct` posee si algún campo por valor posee**: contener un dueño es
   ser dueño.
4. **Un campo `R ptr` posee si `R` posee.** Es la única excepción a la regla
   1 y solo en campos: un bloque de memoria guardado en un campo es del
   struct, como el buffer de un `std::vector`. Así `Vector<R>` posee y
   `Vector<int>` no (y sigue siendo copiable). Una variable `R ptr` sigue
   siendo un préstamo; en ejecución solo se destruye lo que de verdad es un
   bloque.
5. **Un `enum` posee si el payload de alguna variante posee** (un payload
   puntero no).

`T?` y `error T` poseen si lo envuelto posee; los primitivos, nunca. Las
reglas 3 y 5 se aplican sobre el **tipo concreto**: el campo `T` de una
`Caja<R>` es un `R`, y sin sustituir `Caja<R>` no "poseería" nada y el
destructor de `R` no correría. La guarda de recursión se indexa por el tipo y
no por el nombre, porque `Caja<int>` y `Caja<Caja<R>>` comparten nombre. Un
nombre que no resuelve no posee: no se inventa una obligación sobre un tipo
que no se pudo ver.

### Tamaño infinito

`infinite_size_path` detecta un tipo que se contiene a sí mismo por valor
(`struct { S s; } S`, o `A` contiene `B` y `B` contiene `A`), que no cabe en
ninguna cantidad de memoria. Usa la misma distinción que la propiedad: un
puntero no contiene, se refiere, y por eso `S ptr sig` es legítimo y es como
se escribe una lista. Solo baja por campos por valor y sustituye los
genéricos (el ciclo puede pasar por `Caja<S>`). Devuelve el camino de campos
para que el diagnóstico diga por dónde se cierra el ciclo. Lleva dos
registros distintos: los campos recorridos (`ruta`) y los tipos ya abiertos
(`vistos`), que corta los ciclos ajenos al tipo que se comprueba
(`A -> B -> C -> B`). La comprobación corre en la resolución
(`bind_struct`), no en `collect`, porque con recursión mutua los dos tipos
tienen que estar ya declarados.

## Recolección (`collect/`)

Recorre `Program.items` una sola vez, sin entrar en cuerpos. `dispatch.run`
despacha por clase de nodo (`_COLLECT_DISPATCH`); un test
(`test_dispatch_completo.py`) comprueba que toda subclase de `Declaration`
esté en la tabla o exenta por escrito.

- **Funciones y globales.** Una global se registra aquí (y no al llegar a
  ella) para que un cuerpo pueda usarla aunque esté declarada más abajo; la
  resolución valida su inicializador sin redefinirla. Una función sin cuerpo
  es un prototipo (`Symbol.prototype`): lo implementa el host o un
  `#extern`, y no es un valor que se pueda entregar.
- **Parámetros de tipo** (`_declare_type_params`). `struct { T ptr datos; }
  Vector<T>` necesita que `T` sea un nombre de tipo para que campos, métodos
  y hooks resuelvan. Un parámetro es exactamente un tipo del que solo se sabe
  el nombre, que es lo que ya significa un `const type` opaco, así que se
  registra como `SymbolKind.TYPE` en el scope de la declaración: el
  consumidor nunca ve `T`, ve `Vector<int>`. Compartirlo entre genéricos del
  mismo archivo es correcto; repetirlo (`Par<T, T>`) es error, porque ligaría
  `T` al último argumento en silencio.
- **Tipos opacos** (`const type int8;`). Se registran en **los dos**
  namespaces: en tipos (`const int8 x;`) y en valores con el metatipo
  (`return int8;` dentro de una `fn ... -> type`). `type` es de primera
  clase, y una función que devuelve tipos tiene que poder nombrarlos. El
  gemelo de valores lleva el mismo nombre canónico, porque `w.mini` se
  resuelve atravesando el namespace de valores (`w` es un módulo) y aterriza
  en él. Así una librería publica tipos no nativos (`int8`, `float16`)
  usables como cualquier struct; su representación la aportan el backend o
  sus hooks. Sin `const`, `type T;` es redefinible, como una variable.
- **Enums.** Cada item tiene su valor entero en el símbolo (el escrito, o el
  siguiente al anterior desde cero, la regla de C), para que
  `cast<int>(TType.PLUS)` no tenga que volver al AST ni cada backend
  recalcularlo. Los items viven también **sin prefijo** en el namespace de
  valores, como en C (`return Origen;`, `case Origen:`); dos enums con un
  item homónimo colisionan (`SEM002`). Una variante con payload no tiene
  entero: el enum pasa a ser un tipo suma, y la variante es un constructor
  con la forma de una función, así que aridad y tipos se comprueban como en
  cualquier llamada, sin reglas nuevas.
- **Traits y `@impl`.** Se verifican al final, porque dunders, traits e
  `@impl` pueden aparecer en cualquier orden. Las cotas se resuelven también
  al final: nombran traits que pueden declararse después del genérico.
- **Hooks y dunders**, ver *Hooks*.

## Imports y visibilidad (`collect/imports.py`)

`#import`/`#from` se resuelven de verdad contra su `.libsrx`, a través del
linker (`compiler/linker/`, ver [linker.md](linker.md)), que carga cada
archivo una vez con caché y guarda de imports circulares. `define_import` es
pública: la resolución la reutiliza para un import dentro de un cuerpo
(entonces el símbolo muere con su bloque).

- El símbolo `IMPORT` lleva los exports en `Symbol.members`. Los tipos de
  la librería no se vuelcan al namespace global del consumidor: viven detrás
  del alias, y así no colisionan entre librerías. `#import io.string` sin
  alias liga el último componente.
- Si la librería no carga, el símbolo queda **opaco** (`members=None`): el
  error real ya se reportó (`SEM009`/`SEM010`) y cada uso posterior de `IO`
  callaría en lugar de producir una cascada de `SEM001`.
- Los hooks, dunders y conversiones de la librería se **fusionan** en la
  tabla del consumidor: `print(x)` sobre un tipo de la librería despacha a su
  `__print__`. Un par de conversión repetido entre librerías se queda con el
  primero importado, de forma determinista.
- La unidad resuelta se anota en el nodo (`source.unit`, `source.binding`)
  para que viaje al HIR y ningún consumidor repita la resolución. La clave en
  `loaded_libraries` es la unidad (`IO.stdp`), no el alias, porque dos
  paquetes pueden tener submódulos homónimos. Importar un paquete carga todos
  sus submódulos y cada uno necesita su propio `.phir`.
- `#from lib #import x` liga el export con todo lo que lleva (firma,
  parámetros de tipo, cotas); sin los parámetros de tipo, `reserve<int>(3)`
  no sustituiría nada. Un tipo importado así entra al namespace de tipos con
  nombre local y canónico.
- Reimportar la misma librería con el mismo nombre es idempotente.

**Visibilidad** (`public`/`private`/`internal`, en `Symbol.visibility`). Es
una regla de **frontera** entre archivos, no de scope: dentro del archivo
todo es visible. `internal` lo filtra el linker en el origen, así que nunca
llega al consumidor. `private` viaja en el export y se oculta a un
consumidor de otro paquete (`_same_package`: un paquete es una carpeta;
mismo directorio o el consumidor dentro de la del paquete). Un hook o dunder
`private` despacha dentro de su librería pero no se fusiona en otro paquete.
Acceder a algo oculto es `SEM011` (o `SEM019` en un `#from`), con un mensaje
que dice por qué está oculto en vez de sugerir que no existe
(`Symbol.ocultos`).

`SEM049` (aviso, `toplevel_checks`) señala una función de librería más
visible que un tipo de su firma (`fn f() -> P` con `private struct P`): quien
puede llamarla no puede nombrar `P`, ni siquiera guardarlo en una variable.
Es un aviso, como el lint `private_interfaces` de Rust, porque el programa es
válido aunque la API casi nunca sea la que se quería.

## Hooks (`hooks/`, `collect/hooks.py`, `extensions.py`)

Un hook es un método con significado para el compilador: quien consume el
tipo nunca escribe `__foo__`, lo dispara el lenguaje. El lexer reconoce la
forma `__x__` de cualquier nombre sin una lista cerrada, el parser la
transporta (`FunctionDecl.dunder`) y la Semántica es el único sitio que
decide qué es un hook. Añadir uno es añadir una entrada a `HOOK_SPECS`.

Lo que decide es el **especificador**, no la forma del nombre:

- `hook fn __x__`: tiene que ser del vocabulario (si no, `SEM018`, listando
  el vocabulario de este proyecto); se valida su firma completa, parámetros y
  retorno (`validate_hook`), y se registra por `(dueño, kind)`.
- `dunder fn __x__(T ptr self, ...)`: método especial libre del usuario,
  indexado por `(T, __x__)`; sin receptor nominal es `SEM022`. Se despacha
  con `x.__x__()` y es lo que satisface los traits.
- `fn __x__` sin especificador: una función normal.

| Hook | Lo dispara | Lo enlaza |
|------|-----------|-----------|
| `__free__` | `free x;` y el cierre del ámbito | resolución |
| `__sizeof__` | `sizeof(T)` | `TypeBinder` |
| `__print__` / `__len__` / `__hash__` | `print(x)`, `len(x)`, `hash(x)` (y `x.print()`...) | resolución |
| `__cast__` | `cast<T>(x)` | resolución, contra la tabla de conversiones |
| `__index__` / `__index_set__` | `v[i]` / `v[i] = x` | resolución |
| `__eq__` / `__cmp__` | `==`, `!=` / `<`, `<=`, `>`, `>=` | el runtime, por tipo |
| `__min__` / `__max__` | un literal donde se espera el tipo; `min(T)`, `max(T)` | resolución, en compilación |

**Dueño.** Casi todos operan sobre una instancia existente y su dueño es el
tipo de su primer parámetro `T ptr`. `__cast__` se asocia por el lado
nominal de su firma, con prioridad del retorno: `fn __cast__(int x) -> int8`
y `fn __cast__(int8 x) -> int` pertenecen a `int8`; va a la tabla de
conversiones por su par (origen, destino), con las dos puntas
canonicalizadas, porque el runtime indexa las conversiones por la identidad
estructural del par. El dueño se guarda canónico, y un hook cuyo dueño es de
**otra unidad** se rechaza (`SEM006`): la tabla de despacho es una sola, y
dos librerías colgando un `__free__` al mismo tipo ajeno dejarían la elección
al orden de carga. Los hooks de un tipo viven con el tipo.

Decisiones de vocabulario:

- `print`, `len`, `min`, `max`, `hash` no son palabras reservadas, para no
  gastar vocabulario: son nombres que, si no resuelven a una función
  declarada, despachan al hook del tipo del primer argumento. Una `fn print`
  del usuario gana siempre.
- `__cmp__` es uno y no cuatro (`__lt__`, `__le__`...): cuatro hooks se
  pueden contradecir, uno no; los cuatro operadores salen del mismo número
  (negativo, cero, positivo).
- `__eq__` y `__cmp__` exigen los dos lados del mismo tipo: comparar tipos
  distintos ya es un error de tipos (no hay conversiones implícitas), así que
  un hook con dos tipos no lo dispararía nada, y aceptar `__eq__(Q ptr a, int
  b)` le pasaría un `Q` como `int`.
- `__hash__`, con `__eq__`, es lo que hace falta para ser clave de un
  diccionario; el invariante es que dos valores iguales den el mismo hash.
- Sobre un enum sin payload, `__eq__`, `__cmp__` y `__hash__` son `SEM006`:
  en ejecución ese enum es un entero en todos los motores, dentro de un
  genérico nada lo distingue de un `int`, y el hook no se llamaría nunca. Un
  hook que se acepta y no se llama es un error silencioso.
- `__min__`/`__max__` publican el rango de un tipo numérico de librería. Son
  los únicos hooks que el compilador lee en compilación (lee el literal de
  su `return`, no los ejecuta), y existen porque sin ellos `const dt.int8 a =
  10;` no se podría aceptar sin mentir: el compilador sabe que `int8` mide un
  byte, pero no si va de -128 a 127 o de 0 a 255. Su cuerpo tiene que ser
  exactamente `{ return <entero con signo opcional>; }`: cualquier otra cosa
  sería evaluar código (`_returned_literal`).

### Hooks del proyecto (HTIMS)

`compiler/htims/` descubre qué hooks declara el proyecto leyendo su Python
**sin ejecutarlo** y comprueba la forma de la declaración. `extensions.py`
traduce esa declaración al vocabulario de la Semántica (`HookKind.EXTENDED`
con una firma `declared`): así `hook fn __gravity__(Body ptr mutable b,
float dt) -> void` es un hook de primera clase que se valida, viaja en el HIR
con su nombre y despacha el intérprete.

La traducción vive en el frontend porque decidir qué significa la cadena
`"Body ptr mutable"` es de la gramática; la capa de extensiones sigue sin
depender de `compiler/`. Cada tipo declarado **se parsea** con el lexer y la
gramática de tipos reales y se compara como `Type`: espacios de más o `int?`
valen lo que valdrían en el fuente, y una firma que no es un tipo se reporta
con su posición en el `.py` (`EXT030`, `EXT031`, misma familia que HTIMS).
Solo se atrapan los diagnósticos del lexer y del parser: cualquier otra
excepción es un defecto del compilador y sube como `ICE000`, en lugar de
disfrazarse de "la firma usa tipos que no existen".

La validación de un hook del proyecto es **exacta**, tipo a tipo
(`_validate_declared`): el compilador no sabe qué significa `__gravity__`, y
justamente por eso la firma prometida es lo único que puede hacer cumplir. El
dueño debe coincidir con el declarado. Como no hay sintaxis que lo dispare,
se invoca como método por su nombre.

## Enlace de tipos (`type_resolver/`)

`TypeBinder` valida que cada nominal escrito apunte a un `struct`, `enum` o
`type` del scope actual (si no, `AST005`) y devuelve el tipo
**canonicalizado**: `var point.Point p` se escribe con el nombre del módulo,
pero la librería registró sus hooks y sus retornos bajo su nombre canónico, y
sin la reescritura los dos nominales no unificarían. Lo mismo para
argumentos de genéricos, tipos función (`fn(point.Point) -> int`), literales
de struct (`bind_struct_literal`), argumentos de tipo de una llamada
(`bind_call`) y el destino de un `cast` (`bind_cast`).

- `bind` cubre las tres posiciones de valor (variable, parámetro, campo), así
  que la regla "`void` no es el tipo de ningún valor" se comprueba en un solo
  sitio; `bind_return` es otro método porque ahí `void` sí vale.
  `Vector<void>` es `SEM025`.
- La aridad de un uso genérico se comprueba siempre con `_check_arity`
  (`SEM027`); las cotas, solo si la aridad es correcta.
- `bind_sizeof` prueba primero el namespace de tipos (un tipo no deja de
  serlo porque haya una variable homónima) y luego el de valores
  (`sizeof(a)`, el tamaño del tipo de `a`).
- La **caché** (`seen`) guarda el `Symbol` de cada nombre ya validado —el
  símbolo, no un booleano, porque el nombre calificado necesita el canónico—
  y es **por scope**: un tipo local puede sombrear a uno global, y recordar el
  primero daría el tipo equivocado dentro del bloque, el error más silencioso
  posible porque el programa compilaría. `ScopeResolver._pop_scope` la
  invalida al cerrar un scope que declaró tipos, y `_define_local_type` al
  declarar uno. Los usos inválidos no se cachean, para reportar cada uno en
  su posición.

## Resolución (`resolution/`)

`ScopeResolver` es el visitante: una sola clase que compone un mixin por
área (`DeclarationsMixin`, `StatementsMixin`, `CallsMixin`,
`GenericsMixin`...). Los mixins comparten el estado del recorrido (`self.ctx`,
`self.locals`, las lambdas abiertas), así que cada uno ve los métodos de los
demás. Las áreas grandes son subpaquetes cuyo `mixin.py` compone un
sub-mixin por archivo: un fallo de aridad está en `calls/arguments.py`, no
"en algún sitio de las llamadas". Las utilidades puras viven en
`constants.py`, `type_utils.py`, `node_utils.py` y `records.py`. Los mixins
con poco acoplamiento al recorrido (`generics`, `bound_checks`) son
candidatos a servicios con interfaz explícita.

El despacho es por tablas (`_stmt_dispatch`, `_expr_dispatch`). Un nodo sin
handler se **reporta** como fallo interno (`MissingHandlerError`) en lugar de
saltarse: un nodo ignorado en silencio no tiene sus nombres resueltos ni su
tipo anotado, y eso solo se nota al ejecutar. `visit_expr` anota el tipo
calculado en el propio nodo (`restype`), un atributo sobre información que de
otro modo se tiraría.

Todo se valida en el **mismo punto** donde se resuelve el símbolo, sin
recorridos extra.

### Nombres, asignación y mutabilidad

- Un nombre que no existe es `SEM001`. Un nombre que es valor gana sobre un
  tipo homónimo.
- Las variables son `var` (por defecto) o `const`; reasignar un `const` es
  `SEM003`. `mutable` califica punteros: `T ptr` es de solo lectura a través
  del puntero y `T ptr mutable` permite escribir (const-correctness de C).
  `&x` hereda: `var` da `ptr mutable`, `const` da `ptr`; `&c.campo` es
  mutable solo si el lugar lo es.
- Escribir a través de algo (`p.n = 7`, `v[i] = x`, un método que modifica
  su receptor) baja por la ruta hasta lo primero que decide
  (`_read_only_reason`): un puntero decide por su `mutable` (escribir a
  través de él llega a lo apuntado, de quien sea: `const` superficial de C) y
  un nombre por si es mutable. `SEM015` o `SEM003`. Lo ligado por un patrón
  o un `catch` no se reasigna, pero su contenido se modifica si el sujeto lo
  permite.
- Escribir en una **copia temporal** es `SEM041` (`_no_write_to_copy`): un
  `v[i]` que despacha a `__index__` devuelve por valor, y modificarlo
  compilaría sin hacer nada. El mensaje propone `at_mut`, que presta el
  elemento mutable. El resultado de una llamada usado como receptor sí vale
  (`abrir(...).write(...)`): es un valor nuevo.
- Un `str` es inmutable: `s[i]` se lee (`char`), no se escribe.
- `v[i] = x` admite el tipo del tercer parámetro de `__index_set__`, no el
  retorno de `__index__`: quien decide qué se escribe es el hook de
  escritura, y un tipo podría declarar solo uno de los dos.

### Llamadas

`_call_with_hint` es el único sitio por el que pasan todas las llamadas: ahí
se pega al primer error la pista de lectura ambigua que dejó el parser
(`dos(a < b, c > (d))`) y se comprueban las funciones prestadas que recibe.

- Una llamada a una función se comprueba en aridad (`SEM008`) y tipo de cada
  argumento (`AST006`), sin coerciones implícitas. Llamar a una variable o un
  campo de tipo `fn(...) -> R` se comprueba **exactamente** igual
  (`_check_args` es compartida): dos respuestas a la misma pregunta dejarían
  pasar un argumento con destructor sin `move` por una de las dos vías.
  `(fn(...) -> R)?` también se puede llamar; si vale `null` es un error de
  ejecución, como leer por un puntero nulo.
- Un módulo, un item sin datos o un tipo no se llaman (`SEM042`). Un método
  o campo sobre un primitivo (`s.len()`, `n.abs()`) tampoco: es el error más
  común de quien viene de Python, JS o Rust, y el mensaje da la forma de
  suriaX (`len(s)`, `text.upper(s)`).
- Las llamadas a métodos (`x.m()`) comprueban aridad y tipos de los
  argumentos, sin el receptor, sustituidos para la instancia del receptor
  (`_type_map_of`; desde el consumidor de una librería el tipo puede no
  resolver por su nombre, y entonces el mapa sale del receptor declarado del
  propio método, `_map_by_receiver`).
- Un campo que guarda una función se llama si no hay método con ese nombre
  (los métodos ganan).

### Funciones como valor y lambdas

- El nombre de una función usado como valor tiene tipo `fn(params) -> R`. No
  puede serlo un prototipo (su cuerpo lo pone cada motor a su manera) ni una
  función genérica (el valor tendría que llevar sus tipos, y el HIR no los
  transporta): `SEM044`. `&f` sobre una función es un error: no es una
  variable.
- Un método como valor (`Punto.distancia`) tiene su firma tal cual, receptor
  incluido, y el objeto se marca con el metatipo para que el HIR sepa que
  nombra un método y no lee un campo. No vale para dunders, tipos o métodos
  genéricos, ni para un receptor por valor con destructor (llamado como
  función, el llamador cedería un dueño que el método no destruye).
- Una **lambda** tiene el tipo que se escribe, sin inferencia, y se
  comprueba como una función con nombre. Su cuerpo se resuelve en un scope
  propio que cuelga del de la llamada; lo que resuelve en un scope anterior
  que no es el global es una **captura** (`_LambdaFrame`: los scopes se
  numeran al crearse, así que basta comparar enteros). Una global no es una
  captura: la ve cualquier función. Lo capturado solo se **lee**: no se
  asigna, mueve ni libera, y un `ptr mutable` capturado se ve como `ptr`.
- Una lambda solo puede ser el **argumento** de una llamada cuyo parámetro
  está escrito como `fn(...) -> R` (`SEM050`). Así no escapa: lee locales de
  quien la escribe, que siguen vivos mientras dura la llamada. Por lo mismo,
  un parámetro de tipo función es **prestado**: solo se llama o se pasa a
  otro parámetro de tipo función (`SEM051`); para guardar una función se
  declara `(fn(...) -> R)?`, que no admite lambdas. Se mira el parámetro
  **declarado**, antes de sustituir genéricos: un `T` instanciado con un
  tipo función sigue siendo un `T` que el cuerpo puede guardar. Un prototipo
  (lo implementa el host) y una variante de enum (guarda su payload) se
  quedarían la función.

### Operadores, condiciones y conversiones

- **Sin veracidad.** La condición de un `if`/`while`/`expect` y los
  operandos de `and`/`or`/`not` son `bool`. Aceptar `if (1)` sería una
  coerción implícita, lo que el lenguaje prohíbe en todos los demás sitios, y
  daba tres respuestas al mismo programa: el intérprete aplicaba la
  veracidad de Python y el target web lo rechazaba porque WASM exige un
  `i32`.
- **Aritmética** entre operandos del mismo tipo, sin coerciones
  ([design_principles.md](design_principles.md)). No hay hooks de
  operadores: un tipo propio no suma; para eso se escribe una función. Un
  `byte` es un dato (un octeto de un archivo o un protocolo), no un número
  con el que se calcula: se compara y se enmascara (`&`, `|`, `^`, `~`, que
  nunca salen de 0..255); sumar o desplazar se hace en `int` para que un
  desborde no pase sin verse. Un literal entero junto a un `byte` se
  convierte en `byte` si cabe; sin eso no habría forma de escribir un octeto
  sin `cast`.
- `x / 0` con un cero **literal** es `SEM035`: no hay `try` que
  lo arregle. Un divisor que vale cero al ejecutar es una excepción
  atrapable (`EXC001`). Entre `float`, IEEE-754 da `inf`/`nan`.
- **Comparaciones** entre valores del mismo tipo (módulo `?`, `error` y
  `mutable`). Ordenar es de números, caracteres, cadenas, bytes, enums sin
  datos y tipos con `__cmp__`; un `T?` no se ordena (null no es menor ni
  mayor que nada).
- **`x ?? d`** es la forma corta de desenvolver un opcional (la larga es
  `match` con `case null` y `case v`). `x` tiene que ser un `T?` (sobre un
  `int` el defecto no se usaría nunca: casi siempre se quería otra variable)
  y `d` exactamente `T`, sin conversiones. El resultado es una copia, con las
  reglas de propiedad de una copia; `match` presta.
- **`cast<T>(x)`** es la única vía de conversión. En orden: identidad, par
  nativo entre primitivos (`_NATIVE_CASTS`, definido por el lenguaje y no
  anulable por librerías), enum sin payload <-> `int`, y el `__cast__` del
  par exacto. Si nada aplica, `SEM016` lista las conversiones declaradas de
  esos tipos. El encadenamiento es explícito (`cast<B>(cast<A>(x))`): nunca
  se buscan caminos intermedios. Cualquier primitivo -> `str` es nativo,
  porque es total y sin pérdida; la vuelta puede fallar y no lo es. `int ->
  byte` trunca. Un enum sin payload es un entero con nombre en todos los
  motores, así que convertirlo no cambia el valor; no está en
  `_NATIVE_CASTS` porque esa tabla va por `TypeKind` y abriría la conversión
  a cualquier struct. Un literal hacia el enum tiene que ser uno de sus
  valores, o el `match` exhaustivo dejaría de cubrirlo. Con origen
  desconocido (`catch (e)`) el cast se acepta: es la única vía para llevar el
  valor capturado a un tipo concreto.
- **Literales con rango** (`_literal_coercion`). Un literal donde se espera
  un tipo numérico de librería (`const dt.int8 a = 10;`) se envuelve en el
  `__cast__` declarado si cabe en el rango de `__min__`/`__max__`, y el árbol
  queda igual que si se hubiera escrito `cast<int8>(10)`; si no cabe, es un
  error que dice el rango. La asimetría con `cast` es la de Rust: la
  conversión implícita exige que quepa, la explícita trunca
  (`cast<dt.int8>(300)` vale 44). Sin rango publicado no se acepta: sería
  truncar en silencio. `_accepts_value` es el único punto para todas las
  posiciones de escritura (inicializador, asignación, campo, argumento,
  `return`): repetir la regla en cada una es como una conversión acaba
  valiendo en un sitio y no en otro.
- `sizeof` sin `__sizeof__` no compila: el tamaño lo da siempre el hook,
  porque el layout de un primitivo es cosa de cada motor y ninguno lo
  expone. Para un tamaño fijo, un tipo de `d_types`.
- Un formato de f-string tiene que tener sentido para el tipo (`d x X b o`
  de enteros, `f` y la precisión de `float`); `!r` no vale con punteros (lo
  apuntado puede apuntar a sí mismo y el texto no terminaría).

### Enums y `match`

- Las variantes se nombran con su enum (`Color.ROJO`), sin prefijo (`ROJO`)
  o por la ruta de un import (`fig.Figura.Circulo`). Una variante de un enum
  **genérico** se escribe con su instancia (`Res<int, str>.Ok`): los
  argumentos no se deducen (`SEM027`).
- Un patrón es una expresión corriente que se compara, salvo dos que
  **ligan**: `case Nodo.Literal(n)` (misma sintaxis que construir la
  variante; aquí los argumentos se declaran) y `case v` sobre un `T?` (liga
  el contenido). Lo ligado es **prestado**: no se reasigna, cederlo es
  `SEM036`, y su contenido se modifica solo si el sujeto lo permite. No se
  fusiona el ámbito del patrón con el de la rama, porque lo prestado no debe
  entrar en las destrucciones del bloque; por eso se comprueba aparte que el
  primer nivel de la rama no lo redeclare (`SEM002`). `case Par(x, x)` es
  error, como en C, Rust y Python. `case limite` sobre un `T?` con `limite`
  ya declarado es ambiguo (¿comparar o ligar?) y se rechaza en vez de elegir
  en silencio.
- Una variante de otra instancia del enum genérico del sujeto es `AST006`:
  ligaría el payload con el tipo equivocado.
- Un sujeto `E ptr` se desreferencia solo (un árbol con `Expr ptr`).
- **Exhaustividad** (`SEM030`, aviso): un `match` que no encaja con nada no
  hace nada, y añadir una variante deja incompletos todos los `match` sin que
  nada lo diga. Solo avisa donde sabe: si alguna rama es una expresión que no
  se puede leer como variante, calla. Sobre un `T?`, `null` es un valor y
  nombrarlo cuesta una rama (`case null { }`); los valores de `T` solo se
  exigen si es un enum (el lenguaje no obliga a cubrir los enteros). Ramas
  repetidas o detrás de `case v` son `SEM046`.

### Excepciones, sentencias y avisos

- `throw` acepta cualquier valor. `throw r;` cede `r` igual que `return r;`:
  la variable no se vuelve a usar, así que el compilador inserta el `move`
  (visible en el HIR como `throw move r`). Un temporal lanzado pertenece al
  `catch` que lo atrape. Dentro de un `__free__`, `throw` está prohibido
  (regla de C++: durante el desenrollado habría dos excepciones en vuelo);
  lo indirecto lo corta la ejecución (`RT021`).
- `catch (T e)` liga un valor de ese tipo; `catch (e)` liga un `error`
  desconocido. El binding es una copia propia, modificable.
- Un `test "..." { }` se resuelve como el cuerpo de una función sin
  parámetros ni retorno; sus cláusulas son bloques aparte que no ven los
  locales del cuerpo.
- `print(a, b, c)` como sentencia se descompone en un `print` por argumento
  separados por un espacio (`_variadic_print`). Así el HIR no cambia y cada
  argumento se comprueba como siempre; la consecuencia es que se evalúan en
  orden y, si el segundo lanza, el primero ya se escribió. En una expresión
  `print` no devuelve nada y no admite varios argumentos.
- Una variable sin valor inicial es `SEM040`: no hay valor por defecto,
  porque nadie lo escribió y un olvido que corre en silencio es peor que uno
  que no compila.
- `SEM047`: una sentencia que calcula un valor y lo tira (`f;`, `a == b;`,
  casi siempre `a = b;`). Lo que puede lanzar o llamar no entra.
- `SEM048` (aviso): código detrás de `return`/`throw`/`break`/`continue` en
  el mismo bloque. Es aviso porque el programa es válido; solo el mismo
  bloque, que es lo que se ve sin análisis de flujo.
- `SEM033`: más `push` seguidos que la capacidad literal de un contenedor.
  Solo cuenta los que no dependen de la ejecución; es una comprobación local
  a propósito, porque montar análisis de flujo para el caso que se escribe al
  aprender sería pagar una infraestructura entera.
- `SEM045`, `SEM049`: ver arriba.

## Propiedad en la resolución

La resolución aplica las reglas de propiedad que dependen del tipo; la
pasada de memoria, las que dependen del flujo.

**Copiar un dueño.** Un struct es un valor y ligarlo lo copia, pero copiar
algo con destructor no duplica el recurso: duplica al dueño, y su destructor
correría dos veces. Por eso es `SEM032` en todas las posiciones que copian
un lugar por nombre: `var R b = a;`, la asignación, el campo de un literal,
`x ?? d`, y pasar a un parámetro por valor. La transferencia se escribe con
`move`, de forma visible; para solo leer, un `ptr`. Un literal o el retorno
de una función no dejan a nadie más con el valor y no necesitan `move`.
`return g;`/`throw g;` con `g` global también es `SEM032`: un local muere
al salir (devolverlo lo mueve), pero una global sigue viva y sigue siendo
dueña.

**Parámetros que se poseen** (`_owned_parameter`). Un parámetro por valor con
destructor es el único dueño de lo que recibe, porque toda llamada está
obligada a cederlo con `move`, y lo destruye al salir si no lo transfiere.
No lo es el de un `hook` (lo invoca el compilador, en `cast<T>(x)` o
`v[i] = x`, y ahí nadie escribe `move`) ni el receptor de un `dunder`
(`x.m()` lo pasa implícitamente).

**Préstamos.** Ceder (`move`, `return`, `throw`) algo con destructor a lo que
se llega a través de un préstamo es `SEM036`: a través de un puntero, un
elemento de un bloque (lo destruye su bloque; sacarlo es `mem.take`), un
binding de patrón (el payload mismo, que destruye el enum) o una captura.
Devolver `&x` de un local o parámetro por valor es `SEM037`. Prestar un
elemento con `&b[i]` solo vale si es un objeto (struct, enum con datos):
ningún motor tiene punteros al interior de un bloque (`SEM013`).

**Temporales.** Una llamada o un literal de struct producen un valor; si
posee y nadie se queda con él, no hay ámbito que lo destruya. `visit_expr`
—el único punto por el que pasan todas las expresiones— los marca
(`temp_drop`, o `temp_by_type` si posee por sus campos o es un `T`), y las
posiciones que les dan dueño (`_has_owner`: inicializador, asignación,
`return`, argumento por valor, campo de un literal, `throw`, `move`) los
desmarcan. Marcar de más y quitar es más seguro que enumerar dónde marcar:
si aparece una posición nueva, el valor se destruye de más y no de menos, y
por eso el desmarcado tiene pruebas propias.

**Asignar sobre un dueño** marca `drops_old`: el valor viejo se destruye
después de evaluar el nuevo (`a = f(a)` todavía puede leerlo). Un puntero no
destruye nada al reasignarse.

### Drops automáticos

Al cerrar cada scope, **con el scope todavía abierto**, `_annotate_drops`
anota en el `Block` qué locales y parámetros poseídos mueren ahí. Se hace en
ese punto por dos razones: el scope es exactamente la lista de locales del
bloque en orden de declaración, y es el último momento en que un tipo
declarado dentro del bloque todavía resuelve. El orden es inverso al de
declaración: lo último que nace muere primero, para que un valor pueda
depender de otro anterior (los parámetros, primeros en nacer, mueren al
final). La lista se invierte una sola vez, al final.

`_flatten_drops` traduce "este valor posee" a destrucciones concretas. Si el
tipo declara `__free__`, ese destructor se hace cargo de todo lo suyo y no se
baja más; si no, se baja a los campos que poseen, en rutas aplanadas
(`e.c.b`). Termina porque `owns_resources` solo es cierto si en algún punto
del árbol por valor hay un `__free__`, y los punteros (por donde se cierran
los tipos recursivos) no poseen. Lo que no tiene ruta estática se destruye
**por su tipo** (`by_type`): un bloque de un campo, un enum (el payload
depende de la variante que haya al ejecutar), un `T` de un genérico (lo
decide la instancia) y el `catch (e)` sin tipo.

El reparto con el runtime es la decisión de diseño: la lista es **estática**
(qué puede necesitar destruirse lo dice el tipo), pero el drop **no es
incondicional** (si hace falta lo dice el estado de la celda en ejecución).
Por eso un `move` dentro de un `if` sale correcto sin punto fijo ni *drop
flags*: el bit que haría falta ya existe en la celda.

`NOTE002` avisa de un `__free__` que no suelta un campo que posee recursos.
Declarar `__free__` hace que el compilador deje de bajar a los campos (quien
escribe el destructor sabe en qué orden soltar), lo cual es razonable pero
silencioso si se olvida uno. Es aviso porque el campo puede soltarse por
otra vía; buscar un `free` que lo nombre cubre la forma habitual sin inventar
un análisis de flujo. `free` exige un puntero (`SEM014`); para soltar un
campo propio se escribe `free &x.campo;`, y el mensaje lo dice.

## Genéricos

**Deducción** (`generics/deduction.py`). Los argumentos de tipo escritos
(`make<int>(4)`) ganan, y tienen que ser todos. Si no hay, se deducen de los
argumentos con un subconjunto de la deducción de plantillas de C++
([temp.deduct.call]): solo en las formas `T`, `T ptr`, `T?`,
`Nombre<..T..>` (también anidado) y `fn(..T..) -> R`, y **sin
conversiones**. Un `int` no liga el `T` de un `T?` (sería convertirlo); un
`int ptr mutable` sí liga el de un `T ptr` con `T = int`, porque la
mutabilidad es del puntero. Dos argumentos que dan tipos distintos al mismo
parámetro son `AST007`: no se elige uno. Un `null` no da tipo y un parámetro
que solo aparece en el retorno no sale de ningún argumento. No hay deducción
parcial. Si falta algo, sale **un** `AST007` en la llamada con lo que no se
pudo deducir y por qué, y los argumentos que no dependen de ello se siguen
comprobando. Firma y retorno se sustituyen antes de comparar: `make<int>(4)`
produce un `Vector<int>`, no un `Vector<T>`.

**Verificación por instancia.** Un cuerpo genérico sin cotas no promete nada
de su `T`, y lo que hace con él (copiarlo, ordenarlo, prestar un elemento,
pedir su hash o su tamaño) se **anota** con dónde lo hace
(`_note_per_instance`, `_record_copy`, `_record_ordering`); cada llamada a un
genérico se anota con su mapa (`_record_instance`). Al final, `check_copies`:

1. pasa lo directo de cada cuerpo a su `Symbol` (viaja con él a quien
   importe la librería);
2. lo **propaga**: si `f<T>` llama a `g<U>` con `U = T` y `g` copia su `U`,
   `f` copia su `T`. Hasta que nada cambie, con tope de iteraciones, porque
   una recursión polimórfica (`f<T>` que llama a `f<Caja<T>>`) no
   terminaría. Copiar una `Caja<T>` copia un `T`; ordenarla no ordena un `T`
   (usa el `__cmp__` de `Caja`), así que del resto solo sube un parámetro
   desnudo. Si el llamador promete la cota, ya se comprobó al llamarlo;
3. comprueba cada instancia con sus tipos concretos: copiar un tipo con
   destructor es `SEM038` (dos dueños; el mensaje propone operaciones que
   prestan o sacan, como `v.at(i)`, `v.take(i)` o `mem.take`), ordenar uno
   que no se ordena es `SEM039`, y el resto da el **mismo** error que fuera de
   un genérico, en la llamada y diciendo dónde lo hace el genérico.

**Cotas** (`bounds.py`, `bound_checks/`). Una cota (`<T: Ord + Contrato>`)
dice qué tiene un `T`: lo prometido se usa dentro del genérico y se comprueba
**una vez**, en la definición; en cada instancia el argumento tiene que
cumplirla, y si no, el error sale en la llamada (o en la anotación:
`Arbol<Punto, int>` con `Arbol<K: Ord, V>` falla ahí mismo, no al usar el
árbol). Una cota nombra:

- un **trait** del usuario, que se cumple de forma explícita con
  `@impl(Contrato)`;
- un **concepto nativo** (`Eq`, `Ord`, `Hash`, `Print`), que se cumple solo,
  con las reglas que el lenguaje ya aplica a un tipo concreto. Son nombres
  predefinidos que solo existen en posición de cota: no son palabras
  reservadas ni ocupan los espacios de tipos o valores (un `struct Ord` sigue
  siendo válido), y un trait homónimo del archivo manda. No se pueden escribir
  en suriaX (no hay cómo decir "se cumple solo") y ponerlos en un paquete
  obligaría a importar algo para escribir `T: Ord`. `Eq` lo cumple todo tipo.

Cada concepto falla con el código de la operación que nombra (`SEM039` al
ordenar, `AST006`/`SEM001` al hashear, `SEM001` al imprimir), así que quien
pasa de un genérico sin cota a uno con cota ve el mismo código. Pedir algo
por su nombre a un `T` que no lo promete es `SEM043`. En una función, `Ord` y
`Hash` no prometidos se comprueban por instancia, como sin cota; en un struct
o enum no hay instancia que lo decida y son `SEM043`.

El entorno de cotas de un cuerpo suma las escritas (las suyas y las de su
`@impl`) y las **implícitas de su receptor**: un método de `Arbol<K, V>` con
`struct ... Arbol<K: Ord, V>` solo se llama sobre un `Arbol` que existe, y la
anotación que lo creó ya exigió `K: Ord`; no hace falta repetir la cota en
cada `@impl`. Un método prometido por un trait (`x.metodo()` con `x: T`) se
comprueba en la definición con la firma del trait (`self` -> `T`) y se anota
un `HookRef` cuyo dueño es `T`; cada motor lo despacha con el tipo de la
instancia, igual que `print(x)` con `T: Print` y `hash(x)`. Una cota con
punto (un trait de otra librería) todavía no se admite.

**Traits** (`traits.py`). Un `@trait` registra firmas de método, con `self`
como `SELF_TYPE`. El vocabulario de contratos (`iterable`, `sumable`) lo
define el usuario y el compilador solo verifica la conformidad: la misma idea
que los hooks, pero abierta. Un método `__x__` lo satisface un `dunder fn`; uno
de nombre llano, un método de un bloque `@impl Tipo { ... }`. `@impl(T)` sobre
un tipo se verifica después de recolectar todo, sustituyendo `self` y
comparando la firma completa (`SEM021`). La conformidad se guarda en el tipo
aunque falle, para no repetir el error en cada instancia.

## Verificación de memoria (`memory_check/`)

Una pasada **lineal, intra-función, conservadora y sin punto fijo**:

- `move x;` (sentencia o expresión) y `free x;` terminan una propiedad, uno
  transfiriéndola y otro destruyéndola, así que se rastrean juntos en un solo
  conjunto de rutas muertas, con el **motivo** guardado. El motivo decide el
  diagnóstico, no la operación que lo encuentra: usar algo movido y usar algo
  liberado se arreglan distinto (uno se recupera de su nuevo dueño, el otro
  no). Liberar algo movido es `SEM004`, porque el problema no es liberarlo
  dos veces sino que ya no es tuyo.

  | operación \ motivo | movido | liberado |
  |---|---|---|
  | leer / move | `SEM004` / `SEM005` | `SEM023` |
  | free | `SEM004` | `SEM024` |

- La identidad es por **nombre** y no por tipo; volver a declarar o
  reasignar un nombre lo revive. Eso elimina los falsos positivos por
  sombreado sin reconstruir scopes. `Symbol.moved_at` se anota en sitio
  sobre los símbolos que publicó la resolución.
- Las rutas son **estáticas** (`o.it.v`): mover `o.it` invalida `o.it` y lo
  que cuelga de él, pero no `o` ni sus hermanos. El indexado `a[i]` no se
  rastrea: no distinguir `a[0]` de `a[1]` daría falsos positivos.
- En `if`/`else`, `match` y `try`/`catch` cada rama parte de una copia y al
  cerrar se unen de forma conservadora (movido en alguna rama, movido
  después), salvo una rama que termina en `return`/`throw`: por ella no hay
  "después". Cada `catch` parte de la entrada del `try`, no de su final,
  porque el `throw` pudo saltar antes de cualquier `move`; si el move sí
  ocurrió, lo detecta la ejecución (`RT001`). `catch (R r)` liga un valor
  nuevo. `finally` parte de la unión de todos los caminos. Un `while` se
  analiza con una sola pasada de su cuerpo: el move de una iteración anterior
  es un falso negativo aceptado.
- Una lambda es otro cuerpo: parte de lo que ya estaba muerto al escribirla y
  lo que mueva dentro no sale de ella (lo capturado no se puede mover).

**Por qué este punto intermedio** y no un análisis de flujo completo con
punto fijo sobre un grafo de control:

1. Esa maquinaria es la que necesitan las etapas posteriores de todos modos;
   construirla dos veces, una aproximada y otra definitiva, es el riesgo de
   reescribir.
2. Sigue aportando valor: los errores de quien aprende son casi siempre
   lineales y obvios (usar `x` justo después de moverlo), y detectarlos aquí
   da respuesta inmediata.
3. Solo necesita identidad de símbolos, no información de tipos fina, así que
   no se acopla a cómo evolucione el sistema de tipos.
4. Su costo es proporcional al lenguaje de hoy (dos sentencias, `move` y
   `free`). Si crece, la pasada se amplía sin romper su interfaz.

El despacho de `__free__` no se hace aquí sino en la resolución, donde el
tipo del objetivo ya está resuelto, por el mismo argumento de costo cero: esta
pasada queda pura, solo identidad de símbolos.

## Índice para el editor (`index.py`)

`build_index` produce lo que un editor necesita para *hover*, ir a la
definición y completar, como un **volcado** de lo que la Semántica ya sabe,
sin recalcular nada: `table.scopes` (todos, con su padre y su dueño, así que
cada local sigue ahí), `table.uses` (anotado por quien resolvió cada nombre),
y los miembros, variantes y `table.dunders` para lo que va después de un
`.`. Un símbolo de librería lleva su archivo (ir a la definición de
`vec.make` abre `stdlib/array/vector.libsrx`); si no se sabe, sin archivo,
que es mejor que uno equivocado. `INDEX_VERSION` versiona la forma del JSON.
Límite conocido: un local se ubica por su función y no por su bloque (los
nodos no guardan dónde terminan), así que completar ofrece también nombres de
bloques ya cerrados.

## Fuera de alcance

- El contenido de `#extern cpp{}`: no se analiza (ver
  [extern_cpp/](extern_cpp/)).
- Inferencia de tipos: ver *Contrato de la fase*.
- Análisis de flujo entre funciones, punto fijo en bucles y escapes de
  préstamos entre funciones.
- La ejecución de los dunders del usuario: el frontend los resuelve y anota
  (`Call.hook`); el despacho es del runtime.

## Mapa de archivos

```
compiler/sema/
├── __init__.py         API pública: analyze, SymbolTable, ...
├── semantic.py         orquestador de las tres pasadas
├── context.py          SemanticContext
├── scope_resolver.py   entrada de la pasada 2 (run, run_generics)
├── bounds.py           resolver las cotas escritas
├── traits.py           firmas de traits y verificación de @impl
├── extensions.py       hooks declarados por el proyecto (HTIMS)
├── index.py            índice para el editor
├── collect/            pasada 1
├── hooks/              vocabulario, dueño y validación de hooks
├── symbol_table/       Symbol, Scope, SymbolTable, volcado
├── type_service/       el servicio de tipos
├── type_resolver/      TypeBinder
├── resolution/         pasada 2: ScopeResolver y sus mixins
│   ├── access/  bound_checks/  calls/  conversions/  declarations/
│   ├── generics/  operators/  ownership/  patterns/  statements/
│   └── assignment, drops, enums, hook_dispatch, lambdas, literals, ...
└── memory_check/       pasada 3
```
