# compiler/parse

El análisis sintáctico de suriaX: de la `list[Token]` del lexer al AST
(descenso recursivo LL(k≤2) para sentencias y Pratt para expresiones, con
recuperación en modo pánico) y la fase AST-tipado.

El diseño y el porqué de cada decisión están en
[docs/source/internals/frontend.md](../../docs/source/internals/frontend.md).
