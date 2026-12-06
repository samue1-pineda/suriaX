# Frontend (Python)

El frontend de suriaX, escrito en Python, va del código fuente al **HIR**
serializado en protobuf. El pipeline global está en
[ARCHITECTURE.md](../../../ARCHITECTURE.md).

```
.srcx → source_reader → Lexer → Parser → AST → AST-tipado → Semántica → HIR(protobuf)
```

Este documento cubre las tres primeras piezas y lo que comparten:
`compiler/lexer/` (lectura y análisis léxico), `compiler/parse/` (análisis
sintáctico y AST-tipado) y `compiler/syntax/` (tokens, nodos del AST, tipos
resueltos y utilidades sobre el árbol). El nombre de cada token está en
[t_types.md](t_types.md); la gramática, en
[grammar.ebnf](../reference/grammar.ebnf). La semántica y el HIR tienen su
propio documento.

| Fase          | Dónde | Notas |
|---------------|-------|-------|
| source_reader | `compiler/lexer/source_reader.py` | UTF-8 → `str`, saltos de línea normalizados. Un fuente que no es UTF-8 es `LEX008`. |
| Lexer         | `compiler/lexer/` | Una pasada; comentarios, interpolación, `#extern cpp{}`. |
| Parser        | `compiler/parse/` | Descenso recursivo LL(k≤2) + Pratt, recuperación en modo pánico. |
| AST           | `compiler/syntax/ast_nodes/` | `--emit-ast-json`, `#test parser`. |
| AST-tipado    | `compiler/parse/typed_ast.py` | Tipos escritos resueltos en sitio; `#test ast`. |

## Principio común: una pasada, sin copias

Todo el frontend está escrito para que su costo sea lineal en el tamaño del
fuente, porque lo que se haga de forma vaga aquí lo pagan después la
semántica, el HIR y los backends:

- el fuente se decodifica **una sola vez**;
- el lexer recorre cada carácter una vez y salta los comentarios en el mismo
  paso;
- el parser recorre la lista de tokens una vez, con lookahead acotado y sin
  backtracking (salvo dos retrocesos acotados, descritos abajo);
- las fases siguientes anotan **el mismo árbol** en vez de construir copias.

Las tablas de decisión (`KEYWORDS`, `DIRECTIVES`, los despachos por tipo de
token o por clase de nodo) se construyen una vez al importar y se consultan
en O(1).

## Lectura del fuente

`source_reader.decode` convierte los bytes a `str` una sola vez, fuera del
lexer: el lexer trabaja sobre `str`, donde indexar es O(1). No elimina
comentarios: hacerlo aquí obligaría a una segunda pasada y a copiar el texto.
Quita el BOM inicial y normaliza `\r\n` y `\r` a `\n` (en ese orden, para no
dejar un `\r` suelto) para que el lexer maneje un único separador y el conteo
de líneas sea estable. `from_text` hace lo mismo con un texto que ya está en
memoria (playground, pruebas, `#test lexer`).

## Lexer

### Estado compartido y despacho

`Lexer` mantiene el fuente, la posición, la línea y el inicio de la línea
actual. La columna no se actualiza carácter a carácter: `Lexer.col` la
calcula bajo demanda. Los scanners de `compiler/lexer/scanners/` reciben el
`Lexer` y avanzan sobre él con `jump_to`, que solo recorre el tramo saltado
buscando `\n`; como cada carácter se cruza una vez, el lexer sigue siendo
lineal.

`_dispatch` elige el scanner por el primer carácter del token: `f"` abre una
f-string, `_` o una letra un identificador, un dígito **ASCII** un número
(`str.isdigit` acepta `²` o `٣`, que `int()` no convierte; esos caracteres son
`LEX001` como cualquier otro símbolo), `"`, `'`, `#` y `@` sus propios
scanners, y el resto `operators.scan`. Los comentarios `//` y `/- -/` se
saltan en el bucle principal, antes del despacho. Un comentario de bloque no
se anida: el primer `-/` lo cierra.

La salida es una `list[Token]` terminada en `EOF`; es lo único que recibe el
parser.

### Recuperación de errores

Un scanner que encuentra un error lanza un `LexError`. `Lexer._guard` lo
acumula en `Lexer.errors`, emite un token `ERROR` con lo consumido y sigue.
Si el scanner no avanzó, `_guard` avanza un carácter: sin esa garantía un
error en la misma posición se repetiría para siempre.

Dentro de una cadena, el punto de reanudación importa: `_string_end` y
`_char_end` dan la posición tras la comilla de cierre (o el fin de línea).
Reanudar en mitad del literal haría que su comilla de cierre abriera otro
literal, con un `LEX003` en cascada.

### Identificadores, palabras reservadas y `DUNDER`

`ident.scan` reconoce identificadores Unicode (`XID_Start`/`XID_Continue`,
comprobados con `str.isidentifier` sin tablas propias) y decide con una sola
consulta a `KEYWORDS` si es una palabra reservada.

Un nombre con la forma `__x__` es un token `DUNDER` y su `value` es el nombre
sin guiones. El lexer es deliberadamente **permisivo** aquí: reconoce la forma
para cualquier nombre, sin una lista cerrada. El significado de cada nombre
(un hook del set fijo, un dunder del usuario) lo decide la semántica, así que
añadir un hook nuevo no toca el lexer. Con las directivas es al revés:
`DIRECTIVES` es una lista cerrada y un nombre desconocido es `LEX010`, aunque
lo que hace cada directiva lo decide el parser.

Palabras como `new`, `delete`, `make` o `region` no están reservadas: son los
nombres naturales de una librería de memoria.

### Números

`number.scan` reconoce enteros y flotantes en base 10, enteros con prefijo
`0x`/`0b`/`0o`, `_` como separador **entre dos dígitos** y un exponente
decimal. Con exponente el literal es siempre `float` (`1e3` es `1000.0`, como
en C, Java y Python); en base 16, 2 u 8 no hay exponente (`0x1e3` es un
entero).

Un literal en base 16, 2 u 8 es un **patrón de bits** (la regla de Java): usa
los 64 bits y, si el bit 63 está encendido, el valor es negativo
(`0xFFFFFFFFFFFFFFFF` es `-1`). Así se escribe una máscara sin pelear con el
signo. Un decimal tiene que caber en `int`, pero eso lo comprueba la semántica,
que ve el `-` de delante.

Un `float` que desborda (`1e400`) es `LEX006`, y también uno distinto de cero
tan pequeño que quedaría en `0.0` (`1e-400`): casi seguro es una errata.
`text.parse_float`, en cambio, da `0.0`, porque lee datos y no código. El valor
es el `double` más cercano al decimal escrito, el mismo que da
`text.parse_float` en el intérprete (`float()`) y en la VM (`strtod`).

### Cadenas, f-strings y caracteres

Una cadena plana `"..."` **no interpola**: `{` y `}` son caracteres. La
interpolación es opt-in, con el prefijo `f"..."`, para que imprimir texto y
formatearlo sean operaciones distintas. Las dos formas producen el mismo
`STRING_LIT` con un `StringValue`; las fases siguientes distinguen por
`StringValue.is_interpolated`, no por el prefijo, y el tipo del literal es
siempre `str`.

En una f-string, lo que va entre `{` y `}` es **código**, como en Python 3.12
y C#: un literal dentro se escribe tal cual (`f"{len("ab")}"`, `f"{'}'}"`) y
sus comillas y llaves no cierran nada. `find_interpolation_end` lo recorre con
una pila explícita (las f-strings anidadas tienen sus propias interpolaciones)
sin cruzar un salto de línea. Un `\` fuera de un literal no significa nada ahí
y se informa aparte, con la forma correcta en el mensaje. El lexer solo
delimita el texto de cada `{expr}` (`Interp`, con su columna y su línea); el
parser lo analiza.

Dos literales de cadena **adyacentes** son uno solo (`"parte uno " "parte
dos"`), como en C y Python. Los funde el lexer (`join_adjacent`), donde no
cuesta nada: con `+` sería una concatenación en ejecución para algo que se
sabe al leer el archivo. Ser vecinos en la lista de tokens es ser adyacentes
en el fuente, porque entre ellos solo hubo espacios o comentarios. En el caso
dudoso, pegar una `f""` con una `""`, **cada literal conserva su prefijo**:
`f"a{x}" "b"` interpola `{x}` y `f"a" "{x}"` no interpola nada. Cualquier otra
regla obligaría a mirar a los vecinos para saber qué significa un literal. La
`ln` de cada `Interp` es la suya y no la del token, porque el token fundido
conserva la posición del primer literal.

Los caracteres `'x'` son exactamente un code point (`LEX012` si no) y no se
concatenan: son `CHAR_LIT`, otro token, como en C.

### Operadores

`operators.scan` prueba los símbolos de dos caracteres antes que los de uno, y
`<<=` antes que todos. La asignación compuesta (`+=`...) y el incremento
(`++`, `--`) son un solo token aunque el parser los desazucare: si no, `+=` se
leería como `+` aplicado a una asignación y el error no hablaría del operador
escrito. Un `!` suelto es la negación de otros lenguajes: el error dice que en
suriaX es `not`.

`>>` y `??` **no los emite el lexer**: son dos `>` o dos `?` que el parser
junta cuando van pegados y en posición de operador. Así `Vector<Vector<int>>`
cierra dos genéricos sin partir un token (el problema de C++98) e `int??` sigue
siendo un tipo con dos sufijos.

### `#extern cpp{}`

El cuerpo de `#extern cpp{ ... }` es C++ y no se tokeniza con las reglas de
suriaX: `_scan_extern_block` lo captura como un `RAW_BLOCK`, balanceando las
llaves para admitir bloques anidados, y emite él mismo `DIRECTIVE('extern')`,
`IDENTIFIER('cpp')` y el `RAW_BLOCK`. La cláusula opcional
`requires("-lX11", ...)` va entre `cpp` y la llave; `_peek_extern_cpp` la
salta para reconocer el bloque, y `_scan_requires` la escanea dentro del mismo
scanner (no con el bucle general) porque este se lleva el control hasta la `}`
de cierre: salir y volver a entrar partiría en dos un token que se captura de
una pieza. Las banderas son literales de cadena corrientes que el parser lee
con el cursor normal; las declara quien trae el C++, que es quien sabe de qué
depende, y el linker las suma a las del proyecto.

### Numeración de tokens

Los valores de `TokenType` que quedaron libres no se reutilizan: un volcado de
tokens viejo mostraría otro nombre para el mismo número sin que nada lo
señale.

## Parser: estrategia

El parser es **híbrido**, la combinación estándar para lenguajes con
expresiones ricas y estructura estática:

| Capa | Técnica | Alcance |
|------|---------|---------|
| Sentencias y declaraciones | Descenso recursivo LL(k) predictivo | `fn`, `struct`, `if`, `while`, `move`, directivas… |
| Expresiones | Pratt (precedence climbing) | operadores con precedencia y asociatividad, llamadas, acceso, índices |

Cada punto de decisión se resuelve mirando a lo sumo 1–2 tokens contra tablas
precomputadas. Se descarta el backtracking especulativo: reparsear tokens es
trabajo desperdiciado y rompe la linealidad. La regla para la gramática es que
toda construcción nueva sea predecible con ≤2 tokens; si no, se cambia la
gramática (o se añade una palabra que desambigüe) antes que retroceder.

Hay exactamente **dos retrocesos acotados**, y los dos deciden una forma
mirándola en vez de adivinarla: los argumentos de tipo tras un nombre
(`_generic_type_args`, que nunca cruza el `>`) y la declaración de contenedor
`int vec.Vector val[8];` (`_container_after_element`, que nunca cruza el
nombre). Ninguno registra errores en el contexto: si la forma no encaja, el
cursor vuelve exactamente donde estaba.

La gramática LL(k) llama a Pratt cuando necesita una expresión
(`pratt.parse_expression`), y Pratt vuelve a la gramática para
subconstrucciones (el cuerpo de una lambda), siempre por el mismo `Cursor` y
el mismo `ParserContext`: no hay copias del flujo de tokens ni estados
divergentes.

## Parser: organización

Un archivo, una responsabilidad: si una regla falla, el nombre del archivo
dice dónde mirar (`nud/struct_literal.py`, `statements/var_decl.py`...).
Agregar un operador toca `precedence.py` y un handler; agregar una sentencia,
un archivo de `grammar/`, sin tocar el motor.

```
compiler/parse/
├── __init__.py          parse(tokens) -> (Program, errores)
├── parser/              Parser: parse() y los volcados de #test / --emit-stage
├── cursor.py            el único acceso a la lista de tokens
├── context.py           estado puramente sintáctico
├── recovery.py          modo pánico
├── pratt.py             motor de expresiones
├── precedence.py        binding power y asociatividad
├── typed_ast.py         fase AST-tipado
├── expressions/
│   ├── registry.py      reúne las tablas para pratt.py
│   ├── led.py           nodos infijos y la asignación compuesta
│   └── nud/             unary -> postfix -> primary, literales, f-strings,
│                        genéricos, lambdas, literales de struct
└── grammar/
    ├── program.py       bucle raíz y recuperación
    ├── modifiers.py     prefijo y despacho de un item de nivel superior
    ├── prefixes.py      [visibility] [hook | dunder]
    ├── block.py         block y su ';' opcional
    ├── statements/      despacho de sentencias, var_decl, type_decl, expr_stmt
    ├── types/           anotaciones de tipo
    ├── functions.py  structs.py  enums.py  decorators.py  traits.py
    ├── control_flow.py  memory.py  errors.py  testing.py  with_stmt.py
    └── directives.py
```

`parse` es la única función que consume el resto del compilador: nadie fuera
del paquete conoce el cursor, el motor Pratt ni cómo se organiza la gramática.

`Parser` no contiene reglas gramaticales: crea el `Cursor` y el
`ParserContext` y llama a `parse_program`. Compone dos mixins: `StagesMixin`
(la tabla `_TEST_TARGETS` de fases que `#test <fase>` y `--emit-stage` saben
volcar; una fase nueva es una entrada ahí) y `DumpsMixin` (los volcados).
`consume_test_directive` está separado de `run_test_directive` para que quien
solo quiere analizar el archivo, como el canal de diagnósticos del editor,
salte la directiva sin disparar un volcado: sin esa separación `#test` llegaba
a `parse_directive` y un archivo válido se reportaba con `PAR020`. Las fases
de semántica y HIR se importan dentro de cada método: el parser no depende de
ellas al cargar.

`Cursor` es el único punto de acceso a la secuencia de tokens. Aislarlo deja
optimizarlo (`__slots__`, índices) sin tocar la gramática. `expect_name`
acepta `IDENTIFIER` **o** `DUNDER`, y toda posición donde se declara o se
nombra algo lo usa en vez de `expect(IDENTIFIER)`: un `DUNDER` es
gramaticalmente un identificador, y aceptarlo solo como nombre de función
rompía `fn __free__(T ptr __self__)` o `x.__free__()`. Una palabra reservada
donde va un nombre da `PAR003` dicho con la palabra (`'error' es una palabra
reservada...`), no con el nombre interno del token.

`ParserContext` guarda solo estado **sintáctico**: profundidad de bucles (para
`break`/`continue`), los bucles al entrar a cada `finally` (un salto que
sale de él es `PAR027`), si se está en el cuerpo de un `test` y cuántos
`expect` lleva, los receptores de `with` abiertos, y banderas de posición. La
validación profunda (nombres, tipos, propiedad) es de la semántica.

## Expresiones

### Precedencia

`precedence.BINDING_POWER` es la única fuente de la precedencia de los
operadores infijos, de menor a mayor:

```
asignación (= += -= ...) < ?? < or < and < == != < < <= > >=
    < | < ^ < & < << >> < + - < * / %
```

La escala tiene huecos para insertar niveles sin renumerar. Los operadores de
bits van entre las comparaciones y la suma, como en Python y Rust, y no como
en C, donde `a & b == c` es `a & (b == c)`. `??` va bajo `or` y asocia a la
derecha, como en C# y Swift: `a ?? b ?? c` es el primero que no sea `null`, y
`x ?? a or b` es `x ?? (a or b)`. La asignación no está en `expression` en el
EBNF formal, pero la reasignación (`i = i + 1;`, `p.x = 3;`) no tiene otra
regla: es el operador de menor precedencia y asocia a la derecha
(`next_min_bp` mantiene el mismo nivel para que `a = b = c` sea
`a = (b = c)`).

Los unarios (`not`, `-`, `~`, `&`) y los sufijos (`.campo`, `(args)`, `[i]`)
no están en la tabla: ligan más fuerte que cualquier binario y el EBNF los
define como niveles fijos, así que `expressions/nud/` los resuelve de forma
estructural (`parse_unary` → `parse_postfix` → primaria).

`pratt._operador` forma `>>`, `>>=` y `??` con dos tokens pegados (sin
espacio). También reconoce operadores de otros lenguajes para dar un
`PAR012` con la forma de suriaX: el ternario (un `?` suelto con un `:` detrás
al mismo nivel), `&&` y `||` (dos tokens pegados; `a & &b` con espacio sigue
siendo un `&` de bits con una dirección).

### Formas con su propia regla

- **`-` pegado a un literal numérico** produce el literal negativo, no la
  negación de uno positivo. No es una optimización: el rango de un entero con
  signo no es simétrico, y leer el mínimo de `int` como "menos
  9223372036854775808" pasaría por un valor que el tipo no representa.
- **`&expr`** es un nodo propio (`AddrOf`), no un `UnaryOp`: los consumidores
  del HIR despachan por clase de nodo, y las reglas de punteros (lvalue
  obligatorio, mutabilidad heredada del binding) son de ese nodo.
- **Literal de struct.** `Nodo{ v: 1 }` o `point.Point{ x: 1 }` solo tras un
  nombre. Un `{` tras un nombre puede ser también el cuerpo de una rama
  (`case Origen { ... }`); `ctx.no_struct_literal` lo suprime ahí, la misma
  técnica que Rust. Dentro de un delimitador (`(...)`, `[...]`,
  `{campo: ...}`) vuelve a valer (`_struct_literals_allowed`), para que la
  marca no se filtre a las subexpresiones: en `case f(Nodo{ v: 1 })` el `{`
  del argumento no es el cuerpo de la rama.
- **Genéricos.** Tras un nombre, `<` es la única posición ambigua del
  lenguaje (comparación o argumentos de tipo). Se decide mirando lo que sigue
  al `>`: `{` es un literal (`Caja<int>{...}`), `(` una llamada
  (`make<int>(4)`) y `.` la variante de un enum genérico
  (`Res<int, str>.Ok(5)`); cualquier otra cosa retrocede y `<` vuelve a ser
  una comparación. Tras `nombre<tipos>`, un fin de valor (`maximo<int>;`) es
  un genérico sin llamar, que se rechaza: una función genérica no es todavía
  un valor, porque el HIR tendría que llevar la instancia para que un backend
  que monomorfiza sepa qué copia bajar. En `dos(a < b, c > (d))` la lectura
  genérica se mantiene, y `_comparison_reading` deja en `Call.ambiguity_hint`
  la explicación con los paréntesis que escriben la otra lectura; la
  semántica la pega al primer error que salga de esa llamada.
- **Interpolaciones.** `_parse_interp` re-tokeniza y re-analiza el texto de
  cada `{expr}` aislado. `_shift_tokens` lleva los **tokens** del fragmento a
  su posición real antes de analizarlos, así cada nodo nace en su sitio (en
  `f"{doble(mas_uno(3))}"` cada llamada tiene su columna) y lo que el parser
  copia de fuera del fragmento, como el receptor de un `with` en `{.campo}`,
  conserva la suya. Un error léxico dentro se reporta tal cual, no como un
  token `ERROR` inesperado. `split_format_spec` busca `!` y `:` fuera de
  delimitadores y literales (`g{k: 1}`, `a != b`); `FORMAT_SPEC` es la única
  definición del formato y también la publica `--emit-lang-info`.
- **Lambdas** se leen en cualquier posición de expresión, aunque solo valgan
  como argumento: así el error lo da la semántica, que explica por qué, y no
  un "token inesperado". Su cuerpo se lee con el contexto de bucles,
  `finally` y pruebas a cero, como el de una `fn`: sus `break` no salen a un
  bucle de fuera y `expect` no vale dentro. `ctx.lambda_hides_loop` solo
  cambia el mensaje del `PAR013` para decir que la lambda corta el bucle. Los
  tipos se escriben siempre, el retorno incluido: no hay inferencia ni otra
  declaración donde leerlos. Una lambda no lleva sufijos.

## Sentencias y declaraciones

### Nivel superior

`program.parse_program` es el bucle raíz y la recuperación de errores;
`modifiers.parse_top_level_item` es el único dueño de "qué inicia un item y
con qué prefijo", el equivalente de `parse_statement` para el nivel superior.
El orden es fijo:

```
top_level = [ "@" deco [args] ] [ visibility ] [ hook | dunder ] declaration
```

El decorador va primero y es dueño de su propio prefijo
(`@impl(x) public struct ...`). La visibilidad (sin token = pública) precede
al especificador, que solo precede a `fn`. Las directivas y `test` no llevan
prefijo. `prefixes.py` es un módulo neutro para que `modifiers` y
`decorators` compartan `consume_visibility`/`consume_specifier` sin ciclo de
imports. Dentro de un bloque, los tokens de visibilidad y especificador tienen
su propio handler de mal uso.

El especificador es explícito: la forma `__x__` **no** implica que una función
sea un hook. `fn __x__` a secas es una función normal (el usuario puede usar
`__` sin chocar con el sistema de hooks); con `hook` o `dunder` el nombre debe
tener esa forma. `FunctionDecl.dunder` conserva el nombre sin guiones para la
semántica.

`@trait` no usa el mecanismo general de decoradores: su cuerpo tiene gramática
propia (prototipos, no campos) y produce un `TraitDecl`. En un prototipo de
trait el nombre de cada parámetro es opcional y se descarta, porque el
contrato es la firma de tipos; se admite para que se lea como el prototipo de
una función. `self` en posición de tipo es el placeholder del tipo que hará
`@impl`, pero no es palabra reservada y sigue valiendo como nombre.
`@impl Tipo { fn ... }` (sin paréntesis) es un bloque de métodos con receptor
explícito; `parse_program` lo **aplana** en `FunctionDecl` marcados como
`dunder` de nombre llano, así que las fases siguientes no ven un `ImplDecl`.
El receptor tiene que ser el tipo del bloque, o el método se registraría en
silencio para otro. Los parámetros de `@impl Vector<T>` van en
`impl_type_params`, aparte de los propios, para no cambiar la firma que ve la
semántica.

### Sentencias de bloque

`statements/dispatch.py` despacha por `TokenType` en O(1). La excepción es una
sentencia que empieza con un nombre, que puede ser tres cosas: una declaración
de tipo nominal (`Punto p = ...;`), un `ImportBinding` sin qualifier
(`IO = #import IO;`) o una expresión (`foo();`, `i = i + 1;`).
`_looks_like_typed_decl` lo resuelve con lookahead puro: tras la cadena
cualificada y los sufijos de tipo (`?`, `ptr [mutable]`), otro nombre dice que
es una declaración (`dt.int8 x;`, `Nodo? n;`); `ptr` es palabra reservada, no
operador, así que ahí solo puede formar un tipo. El `ImportBinding` sin
qualifier se prueba antes, porque `parse_var_decl` solo se alcanza por un
qualifier o una palabra de tipo.

`fn (` y `(` también abren declaraciones sin `var`
(`fn(int) -> int g = doble;`, `(fn(int) -> int)? h = null;`): tras `(`, `fn (`
o una palabra de tipo no pueden empezar ninguna expresión. Con un nombre
(`(Caja ptr)? p`) sí podría ser una expresión (`(c) = d;`), y ese caso sigue
el camino de las expresiones; si falla con forma de tipo, el error pide `var`.

`var_decl` y `type_decl` comparten el qualifier y se distinguen con un token:
`const type int8;` declara un tipo, no una variable. `mutable` no es un
qualifier de variable (solo califica punteros) y al inicio de una sentencia da
un error que sugiere `var`.

### Ajustes frente a la gramática formal

- **`;` opcional tras un bloque.** Los ejemplos del lenguaje escriben `;`
  tras cada `}` de `fn`, `if`/`else`, `while`, `match` y las ramas de `case`.
  En vez de repartir `cursor.match(SEMICOLON)` por cada llamador, lo consume
  `parse_block` en un solo sitio. `enum` y `struct` lo exigen siempre. En el
  cuerpo de una lambda (`trailing_semicolon=False`) el `;` es de la sentencia
  que la contiene.
- **`case` sin `:` antes de un bloque.** El `:` es obligatorio solo cuando el
  cuerpo no es un bloque; con bloque valen `case X { }` y `case X: { }`. El
  patrón de cada rama es una **expresión**: no hay una mini-gramática de
  patrones aparte.
- **`ImportBinding`.** `const IO = #import IO;` aparece en todos los ejemplos
  y no encaja en `var_decl` (que exige tipo) ni en las directivas (que no son
  expresiones). Es un nodo propio detectado por `IDENTIFIER ASSIGN DIRECTIVE`.

### Ambigüedades de un token

- **Tipo función o declaración.** `fn` seguido de `(` es un tipo; seguido de
  un nombre, una declaración. Por la misma razón, en un tipo función un
  nombre tras un parámetro indica una declaración a la que le falta el suyo, y
  el error lo dice así.
- **`catch (e)` o `catch (Fallo e)`.** Un nombre seguido de `)` es el binding;
  si hay más, lo primero es el tipo.
- **`error T` o `error`.** `_parse_error_inner` es voraz: hay tipo envuelto
  si el token siguiente arranca un tipo. Por eso `error n;` es `error` seguido
  del nombre `n`, y un binding de tipo `error` a secas se escribe con otra
  forma.
- **Tipos entre paréntesis.** Lo que sigue a la flecha de un tipo función es
  del retorno (`fn(int) -> int?` devuelve `int?`), así que una función que
  puede faltar se agrupa: `(fn(int) -> int)?`.

### Tipos

Los sufijos son **postfijos** y se aplican de izquierda a derecha, así que el
orden desambigua lo que en prefijo no se podía escribir:

```
char ptr          puntero a char
char ptr mutable  puntero a char, escribible a través de él
char ptr?         puntero que puede faltar
char? ptr         puntero a un char que puede faltar
char ptr ptr      puntero a puntero a char
```

La forma prefija `ptr char` se reporta con la postfija. `mutable` califica al
puntero (const-correctness de C), no al binding, que usa `var`/`const`. En
posición de tipo `<` nunca es una comparación, así que `Vector<int>` no tiene
ambigüedad. `type_params` solo admite nombres (un parámetro es algo que se va
a ligar) y sus cotas son nombres de trait o de concepto, no tipos: `T: int` no
promete nada comprobable.

### Directivas

`as`, `cpp` y `package` no son palabras reservadas: son `IDENTIFIER` que el
parser compara por lexema, para tener pocas palabras reservadas. Por eso
`#export as` se lee como "sin alias". Un `lib_name` punteado nombra un
submódulo de un paquete. Un módulo puede llamarse como una palabra reservada
(`str`), y entonces el error dice que hay que renombrarlo o usar `as`, en vez
de "se esperaba IDENTIFIER, se encontró STR". `#test <fase>` solo vale como
primer elemento del archivo, y el error en otra posición nombra esa regla.

### Pruebas

`test` es una declaración de nivel superior; la compilación normal la valida
pero no la ejecuta. Un `test` sin `expect` es `PAR029` (pasaría sin haber
mirado nada); ese error se anota sin lanzar, porque la prueba está bien
formada y descartarla dejaría su `;` suelto. `expect` solo vale en el cuerpo de
un `test` (`PAR005` fuera), no en sus cláusulas, que corren cuando la prueba
ya terminó. De `errfinally`/`finally` no se sale con un salto (`PAR027`), como
del `finally` de un `try`. `_texto` guarda la condición como se escribió para
el mensaje del fallo, sin volver al fuente.

## Azúcar que se deshace en el parser

Varias construcciones se escriben distinto pero se analizan como otras que ya
existían. Deshacerlas aquí significa que la semántica, el HIR, el intérprete y
los backends ven exactamente lo mismo que para la forma larga: una
construcción nueva en el AST obligaría a cada consumidor a aprenderla. Los
nodos resultantes llevan `azucar`, que solo lee la vista
`--emit-stage desugar`.

- **Asignación compuesta y `x++`.** `expandir_compuesta` convierte
  `x op= v` en `x = x op v`. El destino aparece dos veces, así que solo se
  admite si evaluarlo dos veces da lo mismo (`_repetible`: un nombre, un campo
  o un índice repetibles, nunca una llamada); `v[f()] += 1` se rechaza con la
  forma de escribirlo. La segunda aparición es una **copia** (`_copiar`), no el
  mismo objeto, porque las fases siguientes anotan el árbol en sitio y dos
  posiciones con el mismo nodo se anotarían la una a la otra. `x++`/`x--` son
  sentencia, no expresión: así no hay que decidir si valen el valor viejo o el
  nuevo, una fuente de errores que no compra nada.
- **`with`.** Sale un `Block` con las declaraciones y el cuerpo dentro. No hay
  un protocolo nuevo (el `__enter__`/`__exit__` de Python): lo que hace el
  `with` al salir lo hace RAII, el `__free__` de cada valor, por cualquier
  camino. Hay un recurso con nombre (`with (var File f = open(...))`), la
  misma forma escrita como llamada (`with open(var File f, ...)`), un guardián
  sin nombre (`with (cambiar_idioma("en"))`, el *scope guard* de C++, el único
  binding sin tipo escrito, `VarDecl.inferido`, con un nombre que nadie puede
  escribir) y un receptor (`with (ventana) { .ancho = 900; }`). Con un lugar el
  receptor es ese lugar, sin copia: cambiar una copia no cambiaría la ventana.
  `.campo` exige un `with` de un solo valor (`PAR028`); el punto delante evita
  que un nombre del receptor se confunda con una variable local, que es lo que
  hacía cambiar de significado en silencio al `with` de Pascal y de JavaScript.
- **Declaración de contenedor.** `int vec.Vector val[8];` es
  `var vec.Vector<int> val = vec.make<int>(8);`. El constructor es el `make`
  del módulo del contenedor, una convención de la librería y no del
  compilador. La capacidad se conserva en `VarDecl.capacity` para que la
  semántica pueda avisar de un `push` que se sale de lo reservado.
- **Lambda corta.** `: e` es `{ return e; }`, o `{ e; }` si el retorno es
  `void` (`Lambda.short`).
- **Retorno omitido.** Sin `->` el retorno es un `void` sintético ubicado en
  el `fn`, para que las fases siguientes no distingan el caso. Un `;` en lugar
  del bloque declara un prototipo (`body` en `None`).

## Recuperación de errores

Ante un `ParseError` en un item de nivel superior, `recovery.synchronize`
**rebobina al inicio del item** y cuenta llaves desde cero (un item siempre
empieza a profundidad 0) hasta la `}` que lo cierra, o hasta un `;` a
profundidad 0. Así descarta el item completo de una vez, sin importar a qué
profundidad ocurrió el error, y reporta un diagnóstico por error real en vez
de una cascada. Lo que sigue a esa llave y es del item también se descarta:
el `;` opcional, las cláusulas `errfinally`/`finally` de un `test` y el nombre
de un `struct` (`struct { ... } S;`, que si no quedaría suelto y daría un
`SEM001` falso).

La alternativa clásica, avanzar desde el error hasta un token de un conjunto
de sincronización formado por los FIRST de declaraciones y sentencias, no
sirve aquí: ese conjunto contiene casi todo lo que puede empezar una
expresión, la recuperación se detenía tras un token y un paréntesis faltante
en un `if` hacía desaparecer la función entera, con sus `return` reapareciendo
como items sueltos. Además, un conjunto así puede coincidir con el token que
disparó el error; de ahí la regla de que la recuperación **siempre avanza**
antes de comprobar la condición de parada. `synchronize` la cumple porque cada
iteración retorna o llama a `advance`, que se detiene solo en `EOF`.

Un token `ERROR` es un error léxico ya informado: si el parser tropieza con
él, no lo repite con otras palabras, pero descarta el item igual.

El parser es recursivo, así que un anidamiento extremo (adversarial o
generado) puede agotar la pila de Python. `parse_program` convierte el
`RecursionError` en `ExpressionTooDeepError` en el mismo punto de
recuperación; para entonces la pila ya se desenrolló. Además,
`MAX_NESTING` limita los niveles de nodos de una declaración (500,
con la declaración como nivel 1). Es un límite **del lenguaje**, no del
parser: el árbol lo recorren después pasadas recursivas y el HIR lo guarda
como mensajes anidados cuyos lectores tienen su propio tope, calculado a
partir de este. Una suma de 300 términos no anida al escribirse pero sí al
recorrerse. 500 deja una cadena de unos 496 operadores o unos 247 bloques
anidados; el código real del repositorio no pasa de 26. Los paréntesis no
cuentan, porque no dejan nodo. `_nesting_advice` dice qué anida tanto
(operadores o bloques), porque la sugerencia de variables intermedias no
sirve para bloques.

## El AST

`compiler/syntax/ast_nodes/` es el contrato entre el parser, que construye los
nodos, y las fases siguientes. El parser los importa y los construye
directamente; no los redefine.

- Los nodos son `@dataclass(slots=True)` **mutables**, a diferencia de
  `Token`, porque el AST-tipado y la semántica anotan el mismo árbol en sitio
  (`restype`, `return_restype`, dueños, drops) en lugar de reconstruirlo.
  Toda `Expression` tiene `restype`.
- `ln`/`col` ubican el primer token de la construcción.
- `Expression`, `Statement`, `Declaration` y `TypeExpr` son marcadores con
  `__slots__ = ()`, para que `isinstance` valide la posición gramatical sin
  reintroducir `__dict__`.
- `Drop` no es un nodo de sintaxis: nadie lo escribe. Es una anotación que la
  semántica cuelga del bloque (el punto de destrucción es la llave que cierra)
  y que viaja al HIR para que el intérprete y el backend nativo ejecuten lo
  mismo sin decidirlo cada uno. No hereda de `ASTNode` y `ast_walk` lo salta.
- `StructLiteral` guarda `field_names` y `values` como listas paralelas, no
  como pares: `ast_walk` trataría las tuplas como hojas y sus valores no se
  anotarían.
- `TypeDecl` es un nodo propio y no un `VarDecl` con tipo `type` porque lo que
  declara vive en el namespace de tipos: fundirlos obligaría a cada pasada a
  mirar el `restype` para saber dónde registrar el nombre. `ImportBinding`,
  por la misma razón, no es un `VarDecl` sin tipo.
- `MoveExpr` (`consumir(move b)`, `var Buffer b = move origen;`) entrega el
  valor; sin ella no había forma de ligar a otro nombre un valor que posee
  recursos, porque ligarlo a secas deja dos dueños y el destructor corre dos
  veces. `MoveStmt` (`move x;`) invalida sin llevarse el valor.
- Un `enum` es o enteros con nombre (estilo C) o un tipo suma, nunca las dos
  cosas: en cuanto una variante lleva payload, todas valen solo su
  discriminante (`EnumDecl.es_suma`). Mezclar las dos lecturas en un tipo
  sería lo confuso; elegir por enum no lo es.
- Una lambda no escapa de la llamada que la recibe (no se guarda, no se
  devuelve, no se compara), y eso es lo que le permite leer su entorno sin
  copiarlo ni moverlo: captura implícita de solo lectura, que la semántica
  hace visible en `Lambda.captures`.
- `expect` no es una excepción: ningún `catch` la atrapa, para que una prueba
  no pueda rescatarse de su propia comprobación.

`ast_walk` es la infraestructura de recorrido de `typed_ast` y de las pasadas
de semántica. Cada pasada es un recorrido O(n), así que el costo del mecanismo
se paga por nodo y domina el rendimiento si es lento. Dos decisiones, medidas:
los campos que pueden tener hijos se resuelven **una vez por clase**
(`child_fields`; `dataclasses.fields()` reconstruye la tupla en cada llamada),
excluyendo por nombre los que nunca los tienen (`_LEAF_FIELDS`); y el recorrido
usa una **pila explícita**, que evita el costo de los marcos de Python y el
`RecursionError` en árboles adversariales que el parser sí tolera.
`deeper_than` es iterativa por la misma razón: decide si un árbol cabe en las
pasadas recursivas, así que no puede ser una de ellas, y corta en el primer
nodo que se pasa. `ast_json` serializa cualquier nodo por reflexión, con la
misma caché de campos: un nodo nuevo no exige tocarlo.

## Tipos resueltos y AST-tipado

`TypeExpr` es la anotación tal como se escribió; `types_ast.Type` es la forma
estructurada a la que `typed_ast.resolve_type_expr` la resuelve, de manera
puramente estructural: cada forma de tipo tiene una única traducción. La fase
**no** resuelve símbolos ni infiere: un nominal se resuelve solo hasta su
nombre (cualificado o no) y enlazarlo con su declaración es de la semántica.
Los argumentos de un genérico sí se resuelven, porque son parte de la
identidad: `Vector<int>` y `Vector<str>` son tipos distintos, y el literal
`Caja<int>{...}` tiene que ser del mismo tipo que la anotación que lo recibe.
`resolve_types` muta el mismo `Program` en un solo recorrido con un despacho
por clase.

`Type` es un dataclass plano con un discriminante (`kind`) en lugar de una
jerarquía de subclases, hashable e inmutable: se usa como clave en la tabla de
conversiones y en el pool de tipos del HIR, y los primitivos son singletons.
`args` es una tupla por eso. `mut` participa de la igualdad
(`ptr mutable T != ptr T`): la coerción segura la decide la semántica, nunca
una comparación directa. Un tipo `FUNCTION` reutiliza los dos campos en vez de
añadir otros (`args` son los parámetros e `inner` el retorno), la misma forma
que tiene en el HIR: todo lo que ya recorre `args` e `inner` (igualdad, hash,
el pool) lo trata bien sin saber que existe. Quien reconstruye un tipo por
partes sí tiene que saberlo, o perdería los parámetros. `repr(Type)` escribe
el tipo como en el lenguaje (`C ptr mutable`), con paréntesis alrededor de un
tipo función envuelto; es el texto de todos los diagnósticos y volcados.
`unwrap` es la única forma de atravesar envoltorios (`T?`, `error T`,
`T ptr`). `META_TYPE` es el tipo de un tipo usado como valor
(`const type int8;`, `fn f() -> type`); `SELF_TYPE`, el placeholder de un
prototipo de trait, que la semántica sustituye por el tipo que hace `@impl`.

## Información del lenguaje para herramientas

`compiler/syntax/lang_info/` produce `--emit-lang-info`: la especificación del
lenguaje en datos para el editor, el LSP y los resaltadores. Se construye de
las **mismas tablas** que usa el compilador (`KEYWORDS`, `DIRECTIVES`,
`TokenType`, `HOOK_SPECS`, la jerarquía de errores), así que la extensión no
mantiene su vocabulario a mano ni se desincroniza. No participa de ningún
camino caliente.

- Los símbolos se **derivan** de las tablas del scanner (`_build_symbols`):
  una lista copiada a mano deja de ser un espejo en cuanto el lexer aprende un
  operador. `>>` y `>>=` no se publican, porque el lexer no los emite.
- `token_categories` da la categoría de cada token, no solo de los keywords:
  un editor colorea todo lo que sale del lexer y, sin esta tabla, tenía que
  adivinarla por el nombre del token.
- `compiler_version` dice con qué compilador habla la herramienta: con un
  checkout viejo el único síntoma sería que algo no colorea. Se lee de
  `version.py`, nunca se repite.
- El catálogo de errores publica el docstring de cada clase como
  `explanation`: es donde el proyecto explica por qué existe el error y qué
  hacer con él.
- `NUMBER_REGEX` es un espejo de `number.py` en sintaxis Oniguruma; una
  prueba comprueba que reconocen lo mismo. Los snippets se compilan todos en
  otra prueba: uno que no compila no se publica.

## Diagrama de la tabla de símbolos

`symbols_uml.symbol_table_to_mermaid` (`--dump-symbols-table`) proyecta la
tabla de símbolos a un `classDiagram` de Mermaid. `struct`, `enum` y
`const type` son clases, con sus campos, sus métodos (dunders, `@impl` y
hooks) y una asociación por cada campo de otro tipo nominal. La tabla no es
solo tipos: dibujar solo esos dejaba, para un programa de funciones libres,
una caja que parecía decir que la tabla no guardaba nada más. Por eso también
salen las funciones libres, las globales, cada `#import` con lo que expone (lo
que explica de dónde sale `println`) y las conversiones `__cast__`, en una caja
en vez de flechas para no inventar una clase por cada primitivo. Cada caja
aparece solo si tiene contenido. Los parámetros de un genérico están en el
scope como tipos opacos, pero son huecos y no se dibujan. Un diagrama sin
clases es un error de sintaxis para Mermaid, así que una tabla vacía dibuja
una caja que lo dice. Los tipos se escriben en notación postfija, como en el
lenguaje, y los genéricos al estilo Mermaid (`Caja~int~`).

## Responsable de cada token

| Token(s) | Módulo | Rol |
|----------|--------|-----|
| `IDENTIFIER`, `DUNDER` | `expressions/nud/`, `grammar/types/` | átomo de expresión, nombre de tipo nominal |
| `INT_LIT` `FLOAT_LIT` `CHAR_LIT` `STRING_LIT` `TRUE` `FALSE` `NULL` | `expressions/nud/literals.py`, `fstrings.py` | literales |
| `VOID` `BOOL` `INT` `FLOAT` `CHAR` `STR` `BYTE` `TYPE` `ERRORTYPE` | `grammar/types/` | tipos en posición de tipo |
| `CONST` `VAR` | `grammar/statements/` | qualifier de binding |
| `MUTABLE` `POINTER` `NULLABLE` | `grammar/types/` | sufijos de tipo |
| `FUNCTION` | `grammar/functions.py`, `grammar/types/` | declaración, tipo función |
| `STRUCT` `ENUM` | `grammar/structs.py`, `grammar/enums.py` | tipos compuestos |
| `PUBLIC` `PRIVATE` `INTERNAL` `HOOK` `DUNDER_KW` | `grammar/prefixes.py` | prefijo de declaración |
| `DECORATOR` | `grammar/decorators.py`, `grammar/traits.py` | decoradores, `@trait`, `@impl` |
| `IF` `ELSE` `WHILE` `RETURN` `MATCH` `CASE` `BREAK` `CONTINUE` | `grammar/control_flow.py` | control de flujo |
| `MOVE` `FREE` | `grammar/memory.py`, `nud/keywords.py` | modelo de memoria |
| `TRY` `CATCH` `THROW` `FINALLY` | `grammar/errors.py` | excepciones |
| `TEST` `EXPECT` `ERRFINALLY` | `grammar/testing.py` | pruebas |
| `WITH` | `grammar/with_stmt.py` | recursos con ámbito |
| `SIZEOF` `CAST` `LAMBDA` | `expressions/nud/` | primarias con palabra reservada |
| `NOT` `MINUS` `TILDE` `ADDRESS` (prefijos) | `expressions/nud/unary.py` | unarios |
| operadores binarios y de asignación | `precedence.py`, `expressions/led.py` | infijos |
| `L_PAREN` `L_BRACKET` `DOT` | `expressions/nud/postfix.py` | llamada, índice, acceso |
| `L_BRACE` | `grammar/block.py` | bloque |
| `R_PAREN` `R_BRACKET` `R_BRACE` `COMMA` `SEMICOLON` `COLON` | `cursor.expect` desde su regla | cierre y separadores |
| `DIRECTIVE` `RAW_BLOCK` | `grammar/directives.py` | directivas, `#extern cpp` |
| `ERROR` | `grammar/program.py` | error léxico ya informado |
| `EOF` | `cursor.py`, `grammar/program.py` | centinela |

## Rendimiento medido

Con funciones de expresiones aritméticas e `if`/`else` anidados, 183k, 366k y
732k tokens se analizaron en unos 571 ms, 1174 ms y 2910 ms: escala
aproximadamente lineal, sin señales de comportamiento cuadrático.

## Pendiente

Lo que falla hoy en el frontend está en
[c_errorstfix.md](../../../c_errorstfix.md); el plan, en
[ROADMAP.md](../../../ROADMAP.md).
