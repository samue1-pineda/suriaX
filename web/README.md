# Backend web de suriaX

Target WebAssembly (con un módulo JS como host) que consume el mismo `.phir`
que el resto del compilador: lector del HIR (`src/hir/`), contención
(`src/target/`), DCE (`src/opt/`), WIR (`src/wir/`) y emisores
(`src/codegen/`). `node web/main.ts <programa>.phir --run` lo ejecuta desde la
terminal; `node --test test/web/*.test.ts` corre sus pruebas.

El diseño y el porqué de cada decisión están en
[`docs/source/internals/web.md`](../docs/source/internals/web.md).
