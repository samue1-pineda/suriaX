# El playground por dentro

Cómo está partido el playground (`tools/playground/`), qué reglas sigue y
cuáles todavía no. Para usarlo, publicarlo o conectarse desde otra
herramienta, ver su [README](../../../tools/playground/README.md).

## Por qué hay servidor

El compilador es Python y las fases las produce **él** (`driver/artifacts`).
La alternativa —reimplementar lexer, parser y semántica en TypeScript para que
corrieran en el navegador— sería un segundo compilador que mantener
sincronizado con este: dos respuestas para la misma pregunta, el mismo
problema que mide el diferencial entre consumidores del HIR.

El servidor no añade dependencias: `http.server` de la biblioteca estándar.
Lo único que lanza como proceso es el backend web (TypeScript) para el
`.wat`; si node no está, ese panel lo dice en vez de quedarse vacío.

## El problema que resuelve el diseño

El playground junta tres piezas que no tienen por qué fallar juntas: una
página, el compilador (Python) y el target web (TypeScript, ejecutado por
node). Si estuvieran acopladas, un fallo de cualquiera se llevaría a las
demás: node tardando de más produciría un 500 y la página perdería también
las fases que el compilador sí produjo.

La regla de diseño es una: **cada pieza responde por lo suyo, y lo dice con
el mismo vocabulario**.

## Capas y adaptadores

```
 presentación   static/            la página: pide por HTTP y dibuja
 ───────────────────────────────────────────────────────────────── HTTP + JSON
 transporte     server.py          la entrada (python tools/playground/server.py)
                transport/         rutas, cabeceras, límites, errores HTTP
 aplicación     capas/aplicacion   a quién se le pide qué y cómo se junta
 adaptadores    capas/compilador   el compilador ── import ──▶ compiler/suriax_driver
                capas/web          el target web ── proceso ─▶ node web/main.ts
```

Es una arquitectura de **capas**: una capa solo conoce a la de debajo. El
transporte no sabe qué es un `.phir`; un adaptador no sabe qué es una
cabecera.

A las capas se les añade lo que da el desacoplamiento: los dos proveedores de
abajo (compilador y target web) están detrás de **adaptadores** que **no se
conocen entre sí**. Lo único que comparten es el vocabulario de
`capas/estados.py`. Con capas solas, el target web quedaría "debajo" del
compilador y su fallo subiría por él; con adaptadores, la aplicación
(`compile_source` en `capas/aplicacion.py`) le pregunta a cada uno por
separado.

| Pieza | Responsabilidad | No hace |
|---|---|---|
| `static/` | Dibujar lo que llega. | Clasificar tokens, explicar errores, decidir si algo compila. |
| `server.py` | La entrada: el comando de despliegue y `import server`. | Nada más: reexporta `transport/`. |
| `transport/` | HTTP: validar la petición, límites, cabeceras, errores de transporte. Un archivo por pieza: `settings` (rutas, límites, CSP), `responses` (cuerpo, cabeceras, RFC 9457), `routing` (GET/POST/OPTIONS, 405), `endpoints` (contrato del lenguaje, lectura del fuente), `check` (`--check`), `entry` (levantar el servidor). | Compilar. |
| `capas/aplicacion.py` | Orquestar: compilar, pasarle el `.phir` al target, juntar la respuesta. | Hablar HTTP, lanzar procesos. |
| `capas/compilador.py` | Llamar al compilador de uno en uno y convertir su fallo en un estado. | Saber del target web. |
| `capas/web.py` | Lanzar node, leer su informe y convertir cada forma de fallar en un estado. | Saber del compilador de Python. |
| `capas/config.py` | Leer la configuración una vez. | — |

Lo que cruza entre el compilador y el target web es **un archivo** (`.phir`)
y lo que vuelve es **un informe en JSON**: el mismo contrato que tiene quien
ejecute `node web/main.ts programa.phir --json` a mano. Por eso cada uno
funciona sin el otro y sin el playground. El `.phir` y las unidades no viajan
al navegador: son bytes que la página no usa.

`server.py` es solo la entrada: el comando de despliegue y `import server` no
cambian aunque el transporte se reparta en archivos dentro de `transport/`,
cuyo `__init__.py` lo reexporta todo.

## El adaptador del compilador

`capas/compilador.py` es el único módulo del playground que nombra al
compilador, y hace dos cosas que el compilador no tiene por qué hacer:

- **Lo llama de uno en uno** (un candado). El frontend guarda estado global
  (la caché del enlazador, entre otros) y el servidor atiende con hilos: dos
  compilaciones a la vez se pisan y un programa válido sale con `SEM010`.
  Medido: sin el candado, 10 de 90 compilaciones en paralelo dan un resultado
  distinto al de la serie.
- **No deja pasar una excepción.** Un fallo del compilador es un dato de la
  respuesta (`error_interno`), no un 500 que deja a la página sin nada. La
  traza queda en el registro del servidor (`_anotar`); a quien llama se le
  publica el tipo y el mensaje, porque la traza lleva rutas de la máquina.

Cuando el compilador falla por dentro, la respuesta trae **todas** las fases
igual, cada una con su motivo: un panel que falta se confundiría con una
pestaña que no existe. Cada fase lleva el estado del proveedor, porque la que
no se produjo es por lo mismo por lo que el compilador no llegó.

Los mensajes del compilador que nombran rutas de la máquina ("rutas probadas:
...", `SEM009`) se publican sin ellas (`sin_rutas` en `capas/estados.py`): en
la CLI ayudan; a un visitante solo le cuentan cómo está montado el servidor.

Límite conocido: una compilación que no termine retiene el candado y nadie más
compila. No hay forma de cortar un hilo de Python; lo acota el tamaño máximo
del fuente y lo arreglaría aislar el compilador en un proceso.

## El adaptador del target web

`capas/web.py` lanza `node web/main.ts` en **otro proceso**. Eso es lo que lo
desacopla, y también lo que puede salir mal de más formas: que node no esté,
que tarde demasiado, que muera, que escriba algo que no es JSON. Cada una se
convierte en un estado; ninguna sale como excepción.

- Las unidades importadas se escriben junto al principal: es como el
  consumidor las resuelve (ruta relativa) y como viajan al distribuir.
- Se pide `--json`: el informe **completo** del target (qué capacidades
  deniega, qué eliminó el DCE y qué diagnosticó) en la misma invocación, sin
  un proceso más.
- La versión de node se consulta una vez y se guarda: consultarla es lanzar un
  proceso, y `/api/health` es público.
- El perfil de contención (`playground`) se decide en
  `web/src/target/policy.ts`, como datos; el adaptador solo dice cuál pide.
- Los diagnósticos del target se suman a los del frontend porque el usuario
  tiene **una** pregunta —¿compila?— y la respuesta no puede depender de qué
  pestaña abrió: si el target no soporta algo, el programa no compila para ese
  target.
- `WEB0xx` (NO SOPORTADO: el target decidió no ejecutarlo, es definitivo) y
  `WEB1xx` (NO SE PUDO COMPILAR: el codegen todavía no llega, es trabajo
  pendiente) se rotulan distinto. Mezclarlos haría parecer que un `struct`
  está prohibido, y no lo está.
- Sin informe, o con un informe sin artefacto y sin diagnósticos, no hay nada
  que atribuirle al programa: culparlo sería inventar un motivo. Es
  `error_interno`, y la salida de error de node se conserva (sin las rutas).

## Los cuatro estados

Un `ok` booleano no distingue "tu programa tiene un error" de "al compilador
se le rompió algo": las dos cosas saldrían como un panel sin artefacto. Cada
proveedor responde con uno de cuatro estados (`capas/estados.py`), porque
piden acciones distintas:

| Estado | Significa | Lo arregla |
|---|---|---|
| `ok` | Se produjo todo. | — |
| `error_del_programa` | El programa no compila (o no compila para ese target). | Quien lo escribió. |
| `no_disponible` | Falta algo en el entorno (node, protobuf) o no había nada que procesar (sin HIR no se llama al target). | Quien instaló el entorno. |
| `error_interno` | Falló el proveedor. | Quien lo mantiene. |

El estado de la respuesta entera es el peor de los de sus proveedores
(`peor`). Un fallo interno **no añade diagnósticos**: un diagnóstico es un
error del programa, con posición, y esto no lo es. Por eso la página decide el
mensaje de estado por el estado de la respuesta y no por la cuenta de
diagnósticos: "Compilado sin diagnósticos" sería lo contrario de lo que pasó.

## Qué pasa cuando algo falla

| Falla | La página | La API |
|---|---|---|
| El target web | Las pestañas del compilador, intactas. La de WebAssembly dice que falló por dentro. | 200, `providers.web.status = error_interno`. |
| El compilador | Se sirve y responde. Cada pestaña dice que el compilador falló por dentro. | 200, `providers.compiler.status = error_interno`, las siete fases presentes con su motivo. |
| No hay node | Todo menos WebAssembly, que dice qué falta. | 200, `providers.web.status = no_disponible`. |
| La petición es inválida | — | 4xx con la forma de la RFC 9457. |
| El servidor | — | 500 con la forma de la RFC 9457. |

`/api/health` responde 200 aunque un proveedor esté mal: lo que contesta es
el servidor, y está vivo; el estado de cada uno va en el cuerpo.

La columna de la API tiene una prueba por fila en `test/e2e/test_playground.py`,
que simula el fallo cambiando la función que lanza el proceso: se prueban
también donde node no está. La columna de la página se comprobó **a mano en
Chrome sin ventana**, manejado por su protocolo de depuración: cada fila, más
un programa válido, uno con errores y uno con una librería denegada, sin una
sola queja del navegador (consola, excepciones, política de contenido). Esa
comprobación no está en la suite: no hay prueba automática de la página.

## La configuración

Todo lo configurable está en `capas/config.py`, leído una vez, para que la
lista de `.env.example` y la tabla del README se comparen contra un solo
archivo (`test_la_configuracion_documentada_es_la_que_se_lee`).

- El servidor solo sabe leer variables de entorno, que es como las inyecta
  cualquier plataforma. `cargar_env` lee un `.env` para correrlo sin exportar
  nada a mano, **sin pisar** lo que ya viene del entorno: un `.env` olvidado
  en el repositorio no puede cambiar el puerto que fija la plataforma. El
  formato es mínimo a propósito (`CLAVE=valor`, `#` comenta, comillas
  opcionales): un cargador completo sería una librería, y no hay nada que la
  justifique.
- Un entero ilegible (`_entero`) **no** arranca con el valor por defecto:
  quien lo puso quería otra cosa, y enterarse al arrancar es más barato que
  enterarse en producción.
- Por defecto escucha **solo en esta máquina**: publicarlo en la red
  (`HOST=0.0.0.0`) es una decisión de quien despliega, no un descuido.
- El tamaño máximo del fuente es una cota de trabajo (compilar es trabajo
  real), no una medida de seguridad. El número de procesos de node
  simultáneos también tiene cota: sin ella, N peticiones serían N procesos.

## El transporte

- `_RUTAS` (`transport/settings.py`) declara las rutas de la API y su método:
  lo que no está ahí y no es un archivo de `static/` no existe. Un método
  equivocado en una ruta de la API es un 405 con `Allow`.
- Solo se sirve lo que hay en `static/`: se resuelve la ruta real y se
  comprueba que siga dentro, para que `../` no salga del directorio. La
  página se revalida siempre: son cuatro archivos y una versión vieja en
  caché hablaría con una API nueva.
- El cuerpo debe ser `application/json`. Además de ser lo correcto, obliga al
  navegador a preguntar antes (CORS): una página ajena no puede poner a
  compilar a un servidor local con un formulario.
- Un cuerpo rechazado por grande se lee y se tira hasta una cota
  (`_discard_body`): responder sin leerlo corta la conexión mientras el
  cliente envía, y lo que este ve no es el 413 sino una conexión abortada.
- Un cliente que no envía nada se suelta pasado un tiempo: sin cota, ocuparía
  un hilo para siempre.
- `/api/lex` corre solo el lexer: el editor lo pide en cada pausa al escribir,
  y correr el pipeline entero para colorear sería pagar cien veces lo que
  cuesta la respuesta.
- El contrato del lenguaje (`/api/language`) se construye una vez por
  proceso: no cambia en caliente y recorrer la taxonomía de errores en cada
  petición sería trabajo repetido.
- Un error HTTP sigue la RFC 9457 (`_problem`). No es lo mismo que un programa
  que no compila, que es un 200 con sus diagnósticos. El campo `error` repite
  el detalle para los clientes que ya leían ese campo.
- No se anuncia la versión de Python: no le sirve a nadie que no esté
  buscando qué fallo conocido probar.

## La página

Todas las fases las produce el compilador; la página solo decide cómo se ve
cada artefacto. Es la misma frontera que el proyecto mantiene entre `driver/`
y `cli/`. Es un módulo ES sin dependencias ni build.

### El editor

El editor son tres capas con la misma métrica: los números, la capa de
resaltado y un `textarea` transparente encima. La de resaltado va **en flujo**
y fija el tamaño del contenido (también el ancho de la línea más larga); el
`textarea` la cubre en absoluto. Así el cursor, la selección y el teclado
siguen siendo los del navegador: reimplementar un editor para poder resaltar
habría costado perder todo eso. Las tres capas comparten **un** scroller:
dos alturas calculadas por caminos distintos (estirar el `textarea` con su
`scrollHeight`) se desalinean en cuanto aparece un scroll. El gutter va
`sticky` para quedarse junto a su línea cuando una línea larga desplaza el
código en horizontal. Una línea vacía necesita un carácter o la caja no ocupa
su altura y el resaltado se desplaza de ahí en adelante.

El editor se colorea con los tokens del **lexer de verdad** (`POST /api/lex`,
una pasada, menos de un milisegundo), con retardo: cuando quien escribe hace
una pausa, no en cada tecla. Un resaltador propio volvería a decidir qué es
cada palabra, y entonces habría dos respuestas para la misma pregunta: el
editor pintando `move` como un identificador y el compilador leyéndolo como
una transferencia. Los tokens traen `ln`/`col`, así que no hay que buscar el
lexema en el texto (que se equivocaría donde aparece dos veces); lo que queda
entre dos tokens es espacio o comentario, lo único que el lexer no emite.
Tras compilar se reutilizan los tokens de la compilación, sin pedirlos otra
vez.

### Los colores

Los tokens se colorean por la **categoría que declara el compilador**
(`lang_info.token_categories`), no por una heurística de la página: una
expresión regular que decida si `INT` es un tipo o un literal se equivoca, y
`lang_info` existe precisamente *"para que la extensión coloree sin
reimplementar la gramática"*. Las categorías son las **del lenguaje**
—`memory`, `error_handling`, `declaration`— y no las genéricas de un
resaltador cualquiera, así que el color enseña algo de suriaX: `move` y `free`
se ven como lo que son.

Colores **planos**: ni un degradado, ni una sombra decorativa, ni un icono
dibujado. Lo que separa una zona de otra es una línea y un fondo sólido, que
es como se ven las herramientas que uno usa ocho horas seguidas; la jerarquía
la marcan el tamaño y el peso del texto. El color se reserva para lo que
**significa** algo: la severidad de un diagnóstico y la clase de un token. Si
todo tuviera color, el color no diría nada. La única animación es el anillo
que dice que el compilador sigue trabajando, y se mantiene (sin girar) para
quien pidió no ver movimiento, porque sigue necesitando saberlo.

El atributo `hidden` lo aplica el navegador con `display: none`, y cualquier
regla de clase que fije `display` lo anula: por eso se declara una vez, arriba
de `style.css`, para que ocultar algo signifique ocultarlo.

### Cada fase con su forma

| Fase | Forma | Por qué esa |
|---|---|---|
| Léxico | un token por fila, en columnas | Un token es una fila de datos (posición, clase, lexema, valor) y se lee comparándolo con los de al lado; en columnas se ve la corrida del programa. El valor solo sale cuando no es el lexema. Pasar el ratón subraya su línea en el fuente: la pregunta de esta fase es *¿de dónde salió esto?* |
| AST y AST-tipado | grafo de cajas | Un árbol indentado esconde la **forma**: cuánto se ramifica y dónde está el peso. Con la misma forma, el AST-tipado solo difiere en el `restype`, y eso lo hace evidente. |
| Símbolos | tabla + diagrama | El diagrama de clases (Mermaid, generado por el compilador) contesta qué tipos hay y cómo se relacionan. La tabla contesta qué nombres conoce el compilador, dónde nació cada uno y dónde se usa: datos por símbolo, que se buscan y se comparan. Árbol de scopes, tabla e inspector se miran juntos: el árbol acota, la tabla enumera y el inspector explica. |
| HIR y WebAssembly | dos vistas | Una para **leer el programa** y otra para **depurar el formato**: un solo volcado no responde bien a ninguna, el mismo motivo por el que `--hir-pretty` existe junto a `--hir-text`. |
| Enlace | lo que trajo cada unidad | Decir "se resolvió el import" no explica nada; ver que `IO.stdp` aporta `println`, que debajo hay un prototipo `__write__` cuyo cuerpo pone quien ejecuta, y que un hook viaja con su dueño, sí. |
| Depuración | tiempos y métricas | Solo con el botón *Depurar*: no se enseña una pestaña vacía a quien no la usa. |

El inspector de un símbolo no enseña un offset ni un tamaño: el frontend no
decide el layout (eso es del backend) e inventar un número sería enseñar algo
que el compilador no calculó. Enseña lo que este lenguaje sí sabe: si el valor
se transfirió y en qué línea, de qué tipo es un hook, sus usos uno por uno.

**Cada fase se entrega aunque las anteriores hayan fallado.** Un programa con
un error de sintaxis igual tiene tokens, y verlos es lo que explica el error.
Lo que no se pudo producir dice **por qué**, con los diagnósticos que lo
causaron: nunca aparece un panel vacío que parezca un artefacto válido.
Mientras el compilador trabaja, el panel lo dice: un artefacto viejo junto a
un botón recién pulsado parecería la respuesta nueva.

### Los diagnósticos

Un diagnóstico se enseña **en la pestaña de su fase**, con las cuatro cosas
que el proyecto exige de un error: qué falló (el mensaje), dónde (la línea del
fuente con una marca bajo la columna), por qué y qué hacer. Lo último sale del
catálogo del compilador, que publica el **docstring de cada clase de error**:
ese docstring ya se exigía bien escrito, así que publicarlo no cuesta
mantenerlo. Un fallo interno lleva su propio rótulo: si se enseñara como un
error del programa, quien lo escribió se pondría a buscar qué hizo mal.

### El grafo del AST

`static/grafo.js` dibuja las cajas en **HTML** y las aristas en un **SVG
detrás**. Dibujar el texto dentro del SVG habría costado poder seleccionarlo y
copiarlo, y habría obligado a medir cada cadena a mano; así el navegador mide
las cajas y el módulo solo las coloca.

Un JSON es un árbol, así que basta un *tidy tree* clásico y no un algoritmo de
grafos generales: la **columna** de un nodo es su profundidad; una **hoja**
ocupa la siguiente altura libre de su columna; un nodo **interno** se centra
sobre sus hijos y, si eso lo solapa con algo ya colocado en su columna, baja lo
justo arrastrando todo su subárbol, para no separar a un padre de sus hijos.
Un array de nodos no produce una caja intermedia: sus elementos cuelgan del
padre con la etiqueta `campo[i]`, porque una caja "items" que solo contiene
otras cajas sería una fila de ruido en cada nivel.

El reparto depende de cuánto ocupa cada caja, y eso solo lo sabe el navegador
cuando el elemento está montado: hasta entonces todas miden 0x0 y el resultado
es una pila en el origen. Por eso el reparto es un paso aparte (`montar`).

Un AST grande se pliega a partir de cierta profundidad. Se abre a tamaño
natural, arriba a la izquierda y encuadrado en la raíz (que, centrada sobre un
subárbol alto, cae muy abajo del origen); *Ajustar* encoge solo hasta un
mínimo legible, y a partir de ahí se navega con arrastre y rueda: un grafo que
no se lee no explica nada.

### El diagrama de símbolos

El diagrama se pinta con Mermaid, cargado bajo demanda: mientras llega, el
panel dice que está dibujando, porque un panel en blanco durante dos segundos
parece un fallo. Sin Mermaid, el panel enseña el texto del diagrama y por qué
no se dibujó. Mermaid se configura con la fuente **sans** de la página: mide
cada etiqueta con su tipografía y la dibuja con la que se le pase, y una
monoespaciada sale más ancha que lo medido (las líneas se partían y se
montaban unas sobre otras). Se mide con la fuente definitiva, y el SVG se deja
a tamaño natural: con el `max-width` que trae, un diagrama grande se encoge
hasta ser ilegible.

### Accesibilidad

Las pestañas siguen el patrón de WAI-ARIA (`tablist`/`tab`/`tabpanel`, flechas
del teclado); las dos vistas de una fase son un botón de dos posiciones
(`aria-pressed`) junto a su pestaña, porque pertenecen a la fase y no a la
página. El estado se anuncia (`role="status"`).

## Normas

Qué se sigue, en qué, y qué falta. "Seguir" aquí es adoptar lo que aplica a
un servicio de este tamaño; ninguna de estas es una certificación.

| Norma | Para qué | Estado |
|---|---|---|
| **HTTP — RFC 9110** | Que los códigos y métodos signifiquen lo que dicen. | Seguida: 200 solo si se atendió; 400, 404, 405 con `Allow`, 411, 413, 415, 500. |
| **Problem Details — RFC 9457** | Un formato de error que una herramienta puede leer. | Seguida en todos los 4xx/5xx de la API. |
| **OpenAPI 3.1** | Describir la API de forma que se pueda generar un cliente. | `openapi.json`; una prueba compara sus rutas, estados y campos obligatorios con las respuestas de verdad. No se ha pasado por un validador de OpenAPI externo. |
| **OWASP (Top 10 y cabeceras)** | No abrir huecos conocidos. | Parcial; ver abajo. |
| **WCAG 2.2 nivel AA** y **WAI-ARIA** | Que la página se pueda usar con teclado y lector de pantalla. | **Parcial.** Hecho: pestañas WAI-ARIA, estado anunciado, botones sin texto con nombre. Sin evaluar: contraste de color, orden de foco completo, el editor y el grafo del AST con lector de pantalla. |
| **Twelve-Factor** | Que se pueda desplegar sin tocar el código. | Seguido en lo que aplica: configuración por entorno, un proceso sin estado, registro por la salida de error, escucha en un puerto. |
| **ISO/IEC 25010** | Vocabulario para hablar de calidad. | Usado como guía en la sección "Calidad", no como evaluación. |

### Seguridad: lo hecho y lo que falta

Hecho, cada punto con su prueba:

- Escucha **solo en esta máquina** por defecto; publicarlo es una decisión.
- Solo se sirven archivos de `static/` (un `..` no sale del directorio).
- Cota de tamaño del fuente, de tiempo y de procesos simultáneos del target
  web, y de espera a un cliente lento.
- El cuerpo debe ser `application/json`.
- Ningún otro origen puede llamar a la API salvo el que se configure (CORS),
  y es uno, no `*`.
- `X-Content-Type-Options: nosniff` y `Referrer-Policy: no-referrer` en todo;
  `Cache-Control: no-store` y una política de contenido cerrada en la API (una
  respuesta de la API son datos: abierta como página, no puede cargar ni
  ejecutar nada).
- No se anuncia la versión de Python, y los fallos internos se publican sin
  trazas ni rutas (la traza queda en el registro del servidor).
- Sin dependencias de terceros en el servidor ni en el target web.
- La página lleva su política de contenido (CSP): todo de este servidor,
  salvo los scripts de `cdn.jsdelivr.net` (Mermaid) y los estilos en línea
  (los escribe Mermaid dentro del SVG). Sin `eval` ni scripts en línea.
- Mermaid se carga con la **versión exacta**, no con un rango: con un rango,
  el código de un tercero que entra en la página cambiaría el día que publican
  otra, sin que nadie aquí lo haya visto. Subirla es editar esa línea de
  `static/app.js` a propósito.
- Los mensajes del compilador se publican sin las rutas de la máquina.
- El target web se invoca con el perfil `playground`: lista blanca de
  librerías (ver "Qué puede usar un programa" en el README).

Falta:

- **Mermaid sigue siendo código de un tercero servido por un CDN.** Fijar la
  versión impide que cambie sin aviso, pero no comprueba su contenido: un
  `import()` dinámico no admite suma de integridad. Lo estricto es servir una
  copia propia, revisada.
- **Un programa puede importar lo que haya en la carpeta desde la que se
  arrancó el servidor** (`.libsrx`, paquetes o `.srcx`), porque el compilador
  busca primero junto al fuente y el del playground no tiene carpeta propia.
  No hay nada importable en la raíz del repositorio, y lo importado tampoco
  pasaría la lista blanca del target; pero sus firmas sí se verían en la
  pestaña de enlace.
- **Límite de peticiones por cliente.** No hay; se delega en la plataforma.
- **Aislamiento del compilador.** Corre en el proceso del servidor: una
  compilación que no termine retiene el candado y nadie más compila. Lo acota
  el tamaño del fuente; lo resolvería correrlo en un proceso aparte.

## Calidad

Con el vocabulario de la ISO/IEC 25010, lo que el diseño busca y cómo se
comprueba:

| Atributo | Qué se hizo | Cómo se sabe |
|---|---|---|
| **Fiabilidad** (tolerancia a fallos) | El fallo de un proveedor no se lleva al otro ni al servidor. | Pruebas que simulan cada fallo. |
| **Fiabilidad** (madurez) | El compilador se llama de uno en uno. | Medido: sin el candado, 10 de 90 compilaciones en paralelo dan un resultado distinto al de la serie; con él, la prueba de concurrencia pasa. |
| **Mantenibilidad** (modularidad) | Capas y adaptadores; cada archivo tiene una responsabilidad. | La tabla de "Capas y adaptadores". |
| **Mantenibilidad** (capacidad de prueba) | Cada adaptador tiene un punto donde se sustituye al proveedor. | Las pruebas no necesitan node. |
| **Compatibilidad** (interoperabilidad) | API descrita y versionada (`api`). | Prueba que ata la descripción a las respuestas. |
| **Portabilidad** (instalabilidad) | Sin dependencias; configuración por entorno. | Pruebas pasadas con un Python sin paquetes sobre una copia limpia. |
| **Seguridad** | Lo de la sección anterior. | Pruebas por punto. |
| **Usabilidad** (accesibilidad) | Pestañas con teclado, estado anunciado, nombres en los botones. | Comprobado a mano en Chrome; sin evaluación completa. |
| **Usabilidad** (protección ante errores) | Un fallo interno se rotula como tal y no como error del programa; una librería denegada da un diagnóstico, no cuarenta. | Pruebas del perfil; la página, a mano. |
| **Eficiencia** | No se ha medido nada del servidor. | — |

## Versionado de la API

El campo `api` de cada respuesta (`API_VERSION` en `capas/config.py`) y
`info.version` de la descripción valen lo mismo. Sube cuando un campo cambia
de significado o desaparece. **Añadir campos no la sube**: quien consume debe
ignorar los que no conozca. Los nombres de los cuatro estados son parte del
contrato.

## `suri`, el comando de terminal

`tools/suri/` es un **envoltorio**, no una segunda línea de comandos. Las
banderas son las del compilador y salen de un solo sitio
(`compiler/suriax_cli/args.py`, `build_parser`): aquí no se declara, traduce
ni inventa ninguna, y por eso `suri --help` y `python compiler/main.py --help`
imprimen lo mismo. Es la razón de que ese parser viva separado de `main()`:
que otro front lo reutilice sin arrastrar el resto.

Lo único que añade (`forward` en `command.py`) es la comodidad del atajo de la
raíz: compilar un fuente sin decir qué hacer con él lo ejecuta (`--run`), salvo
en los subcomandos que no ejecutan un fuente. Lo que va después de `--` es del
programa, y el `--run` se pone antes para que el programa no lo reciba como
argumento suyo. El comportamiento no se bifurca por la vía de entrada: es lo
mismo que hace `python main.py`.

El compilador se carga por ruta (`_cargar`) y no por `import`: no es un
paquete instalable y su `main.py` monta su propio `sys.path`. Se busca en
`SURIAX_ROOT`, en la raíz del repositorio (subiendo desde el paquete) y en el
directorio actual; si no aparece, se dice **qué rutas se probaron**: un "no
encontrado" sin ellas obliga a adivinar, el mismo error que el compilador
evita en sus diagnósticos de librerías.
