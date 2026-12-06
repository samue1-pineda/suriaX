# compiler/sema — fase Semántica

Recibe el AST tipado y produce la tabla de símbolos y los diagnósticos en tres
pasadas: `collect/` (declaraciones de nivel superior), `scope_resolver.py` +
`resolution/` (scopes, tipos, propiedad y hooks) y `memory_check/` (`move` y
`free`). La entrada es `analyze()` en `semantic.py`.

El diseño y el porqué de cada decisión están en
[`docs/source/internals/semantic.md`](../../docs/source/internals/semantic.md).
