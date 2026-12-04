# Tipos y tokens de suriaX

Este documento se reemplazó por la **referencia del lenguaje** del sitio de
documentación, que es ahora la única descripción del lenguaje (y la de la
librería estándar). Su contenido anterior queda en el historial de git.

Lo que estaba aquí está en:

- Los tokens: identificadores, palabras reservadas, literales, operadores: [Análisis léxico](../../docs/source/reference/lexical.rst).
- Los tipos y lo que se puede hacer con cada uno: [Modelo de datos](../../docs/source/reference/datamodel.rst).
- La gramática completa: [docs/source/reference/grammar.ebnf](grammar.ebnf).

## Vocabulario de tokens

Esto sí sigue aquí, porque no es del lenguaje sino del compilador por dentro:
el **nombre** de cada token, el que aparece en `--emit-tokens`, en `#test lexer`
y en algunos mensajes de error. Su definición ejecutable es `TokenType` en
[`compiler/suriax_ast/t_types/`](../../compiler/suriax_ast/t_types/), y una prueba
(`test/unit/test_docs_al_dia.py`) exige que esta tabla los nombre todos.

| Token | Lexema |
|---|---|
| `IDENTIFIER` | un nombre (`total`, `ñandú`) |
| `CHAR_LIT` | `'a'` |
| `INT_LIT` | `42`, `0xFF` |
| `FLOAT_LIT` | `2.5`, `1e3` |
| `STRING_LIT` | `"hola"` |
| `TRUE` | `true` |
| `FALSE` | `false` |
| `NULL` | `null` |
| `VOID` | `void` |
| `BOOL` | `bool` |
| `TYPE` | `type` |
| `INT` | `int` |
| `FLOAT` | `float` |
| `CHAR` | `char` |
| `STR` | `str` |
| `CONST` | `const` |
| `MUTABLE` | `mutable` |
| `VAR` | `var` |
| `FUNCTION` | `fn` |
| `STRUCT` | `struct` |
| `ENUM` | `enum` |
| `SIZEOF` | `sizeof` |
| `DUNDER` | un nombre `__x__` |
| `PUBLIC` | `public` |
| `PRIVATE` | `private` |
| `INTERNAL` | `internal` |
| `HOOK` | `hook` |
| `DUNDER_KW` | `dunder` |
| `IF` | `if` |
| `ELSE` | `else` |
| `WHILE` | `while` |
| `RETURN` | `return` |
| `MATCH` | `match` |
| `CASE` | `case` |
| `BREAK` | `break` |
| `CONTINUE` | `continue` |
| `TEST` | `test` |
| `MOVE` | `move` |
| `FREE` | `free` |
| `POINTER` | `ptr` |
| `ADDRESS` | `&` |
| `NULLABLE` | `?` |
| `CAST` | `cast` |
| `ERRORTYPE` | `error` |
| `TRY` | `try` |
| `CATCH` | `catch` |
| `THROW` | `throw` |
| `FINALLY` | `finally` |
| `ASSIGN` | `=` |
| `PLUS` | `+` |
| `MINUS` | `-` |
| `MULTIPLY` | `*` |
| `DIVIDE` | `/` |
| `MODULO` | `%` |
| `PLUS_ASSIGN` | `+=` |
| `MINUS_ASSIGN` | `-=` |
| `STAR_ASSIGN` | `*=` |
| `SLASH_ASSIGN` | `/=` |
| `PERCENT_ASSIGN` | `%=` |
| `INCREMENT` | `++` |
| `DECREMENT` | `--` |
| `EQUAL` | `==` |
| `NOT_EQUAL` | `!=` |
| `LESS` | `<` |
| `LESS_EQUAL` | `<=` |
| `GREATER` | `>` |
| `GREATER_EQUAL` | `>=` |
| `ARROW` | `->` |
| `AND` | `and` |
| `OR` | `or` |
| `NOT` | `not` |
| `L_PAREN` | `(` |
| `R_PAREN` | `)` |
| `L_BRACE` | `{` |
| `R_BRACE` | `}` |
| `L_BRACKET` | `[` |
| `R_BRACKET` | `]` |
| `DOT` | `.` |
| `COMMA` | `,` |
| `SEMICOLON` | `;` |
| `COLON` | `:` |
| `DECORATOR` | `@` |
| `DIRECTIVE` | `#` |
| `RAW_BLOCK` | el `{...}` de `#extern cpp` |
| `ERROR` | un trozo que el lexer no reconoce |
| `EOF` | el final del archivo |
| `WITH` | `with` |
| `PIPE` | `\|` |
| `CARET` | `^` |
| `TILDE` | `~` |
| `SHIFT_LEFT` | `<<` |
| `SHIFT_RIGHT` | `>>` (lo forma el parser con dos `>`) |
| `AMP_ASSIGN` | `&=` |
| `PIPE_ASSIGN` | `\|=` |
| `CARET_ASSIGN` | `^=` |
| `SHIFT_LEFT_ASSIGN` | `<<=` |
| `SHIFT_RIGHT_ASSIGN` | `>>=` (lo forma el parser) |
| `BYTE` | `byte` |
| `EXPECT` | `expect` |
| `ERRFINALLY` | `errfinally` |
| `NULL_COALESCE` | `??` (lo forma el parser con dos `?`) |
| `LAMBDA` | `lambda` |
