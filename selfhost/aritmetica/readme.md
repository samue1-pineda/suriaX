# `selfhost/aritmetica/` — las dos primeras etapas, escritas en suriaX

Un **lexer y un parser de verdad** sobre expresiones enteras con precedencia,
escritos en el lenguaje. Es la primera pieza de la V1 (ver
[`selfhost/readme.md`](../readme.md)): el compilador empezando a escribirse a sí
mismo.

```
"12 + 34 * 2"  ->  tokens  ->  descenso recursivo  ->  80
```

```bash
suri selfhost/aritmetica/calc.srcx
```

| archivo | qué es |
|---|---|
| `frontend.libsrx` | `enum TType`, `struct Token`, `tokenizar`, y el parser (`expresion` / `termino` / `factor`) |
| `calc.srcx` | el conductor: expresiones válidas, errores y un volcado de tokens |
| `main.libsrx` | cierra el paquete |

No lleva pruebas del suite a propósito: es código de la V1, no del compilador
que la compila.

## Qué demostró

Lo que **sí** aguanta el lenguaje, tal como está:

- `enum` con valores explícitos como clases de token, comparables con `==` y
  con `match`, y `cast<int>` para agrupar por familia (`t / 10`);
- `struct` con campos de tipos distintos como registro de token;
- `Vector<Token>` — un contenedor genérico de un tipo del usuario;
- recorrer una cadena con `s[i]` y `len(s)`, en **code points**;
- estado mutable compartido por niveles con `Parser ptr mutable`, que es el
  `self` de un método escrito a mano;
- recursión mutua entre `expresion`, `termino` y `factor`;
- diagnósticos con posición: qué se esperaba, qué llegó y en qué columna.

## Qué le faltó

Encontrado escribiéndolo, no leyendo el compilador:

| límite | consecuencia aquí |
|---|---|
| **Un submódulo no podía importar a un hermano de su paquete** *(corregido en la 0.4.1)* | El linker buscaba el paquete empezando en la carpeta del submódulo, que está dentro de él, y no lo encontraba (`SEM009`); el propio `calc.srcx` tampoco corría desde aquí. Por eso `tokens`, `scanner` y `parser` están en **un solo archivo** en vez de en tres, que es como los tiene la V0. Ya se pueden separar. |
| **`error` es palabra reservada** | El campo del parser se llama `fallo`. Razonable —`error T` es un tipo—, pero el diagnóstico dice *"se esperaba un nombre, se encontro ERRORTYPE"* y no que el nombre esté reservado. |
| **`.name` de un enum es constante** | Se resuelve al compilar, así que vale sobre `TType.PLUS.name` pero no sobre una variable: `nombre_de` tiene que escribir el `match` de diez ramas. |
| **Sin punteros a función** *(resuelto en la 0.4.1)* | Una tabla de precedencias dirigida por datos no se podía escribir; la precedencia quedó codificada en qué nivel llama a cuál (que aquí es legible, pero no escala a un lenguaje entero). Hoy las funciones con nombre son valores (`fn(A) -> R`) y hay lambdas que no escapan: la tabla ya se puede escribir. |
| **Sin E/S de ficheros** *(resuelto en la 0.4.1)* | El fuente a analizar se escribe en el programa. Hoy `sistema.archivos.leer` lee un archivo y `sistema.proceso.argumento` da los argumentos del programa. |
