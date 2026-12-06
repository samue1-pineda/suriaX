# `selfhost/` — la V1: el compilador de suriaX escrito en suriaX

El frontend, la Semántica y el emisor del HIR reescritos en suriaX; su meta es
emitir el mismo `.phir`, byte a byte, que la V0 (`compiler/`). `seed/` es la
semilla del bootstrap. Qué cubre, cómo está hecha, sus límites y el contrato
del HIR que reproduce: [`docs/source/internals/selfhost.md`](../docs/source/internals/selfhost.md).
