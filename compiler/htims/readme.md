# compiler/htims

HTIMS: descubre y valida, antes del léxico, las extensiones del proyecto
(`extends.srcx` y la lista `extensions:` del yaml), para que el proyecto
pueda declarar sus propios hooks. Nunca ejecuta el `.py` del usuario.

Manifiesto, decoradores, códigos `EXT0xx` y fronteras:
[docs/source/internals/linker.md](../../docs/source/internals/linker.md#htims-extensiones-del-proyecto).
