"""El esquema 1 del HIR: escribirlo (rollback) y normalizarlo al esquema 2.

Entre el esquema 1 y el 2 cambió UNA sola cosa: el pool de tipos. En el 1
cada nodo llevaba su ``Type`` inline (``Expr.restype``, ``VarDecl.type``...);
en el 2 el ``Module`` lleva el pool (``Module.types``) y los nodos un índice
(``Expr.type_id``...). Ver la cabecera de ``proto/hir.proto`` y
``docs/source/internals/hir_schema_v2.md``.

Como el esquema está VERSIONADO, el 1 puede seguir funcionando. Este módulo
es todo lo que hace falta en Python para eso, en dos direcciones:

- :func:`to_schema_v1` (el emisor, ``--hir-schema 1``): toma el ``Module`` del
  esquema 2 que construye ``emmit_IR`` y "despliega" el pool: cada índice se
  sustituye por una copia del tipo, inline. Es un paso APARTE a propósito: el
  emisor sigue teniendo un solo camino (el del 2), y el 1 se deriva de él, así
  que no hay dos emisores que puedan divergir.
- :func:`normalize_v1` (el intérprete, al cargar): hace lo contrario. Construye
  el pool desde los tipos inline y rellena los índices; desde ahí el
  intérprete sigue igual que con un ``.phir`` del 2. Un solo camino de
  ejecución.

Los campos de tipo de cada mensaje están en :data:`TYPE_FIELDS`, y es la ÚNICA
lista: el recorrido es genérico sobre el esquema (``schema.py`` lo lee del
propio ``.proto``) y baja solo por los mensajes que pueden contener alguno.

**El orden del pool.** Al normalizar, los tipos entran al pool en el MISMO
orden en que los registra el emisor (``_Emitter._type_id``): el recorrido
visita los campos por número, y el campo de tipo de cada mensaje en la
posición del MENOR de sus dos tags (el del índice y el inline). Con esa regla
el orden coincide con el del emisor en todos los mensajes (``LambdaExpr``:
parámetros, retorno, cuerpo; ``FunctionDecl``: igual; ``Expr``: su tipo antes
que sus hijos). No cambia lo que el programa significa —un índice es solo una
dirección en una tabla—, pero hace que normalizar el ``.phir`` v1 de un
programa dé, byte a byte, el del v2 (salvo ``schema_version``), y eso es lo que
lo hace COMPROBABLE (``test/unit/test_hir_schema_v1.py``).

**Sin errores silenciosos.** Un ``.phir`` v1 con pool o con algún índice es un
archivo mal formado (mezcla los dos esquemas), no "casi un v2": se rechaza con
:class:`SchemaV1Error`. Un índice fuera del pool al desplegar, igual.
"""

# Este paquete reemplaza al modulo schema_v1.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .versions import SCHEMA_V1, SCHEMA_V2, EMITTABLE_SCHEMAS, TYPE_FIELDS, SchemaV1Error
from .plans import _Step, _plans, _build_plans, _plan, _recorrer
from .downgrade import to_schema_v1
from .normalize import _from_pool, normalize_v1
from .type_pool import type_key, _mix, with_type_pool

__all__ = ["SCHEMA_V1", "SCHEMA_V2", "EMITTABLE_SCHEMAS", "TYPE_FIELDS", "SchemaV1Error", "to_schema_v1", "normalize_v1", "with_type_pool", "type_key"]
