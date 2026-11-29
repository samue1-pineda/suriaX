"""Fase 5 — Emisor del HIR: AST validado + SymbolTable -> protobuf (bytes).

Implementa el plan de ``PROTOBUF_BRIDGE.md`` secc. 2: **emisor explícito por
clase** (no reflexivo — el mapeo tiene casos especiales que la reflexión
complica más de lo que ahorra), un solo recorrido O(n) del árbol con
despacho por ``type(node)`` (mismo patrón de tabla que todo el frontend), y
cada hijo escrito DENTRO del message de su padre (cero copias intermedias).

Contrato con el resto del pipeline (mismo que ``semantic.analyze``): el
emisor **no lanza** por construcciones del programa — acumula
``HIRError`` y devuelve ``(bytes | None, errores)``. Solo hay bytes si no
hubo NINGÚN error: un HIR parcial no cruza la frontera (fail-fast).

**POOL DE TIPOS** (``SCHEMA_VERSION == 2``). Un programa mediano emitía
decenas de miles de mensajes ``Type`` sobre unas pocas decenas de formas
distintas (medido en ``utils/bench/bench_hir.py``: 21 065 mensajes de 43 formas, el
20 % del artefacto). Ahora cada tipo viaja UNA vez en ``Module.types`` y los
nodos lo referencian por índice (``Expr.type_id`` y hermanos). La
``SymbolTable`` NO participa: es el 4 % de los bytes y la parte que una
persona lee al depurar (ver :meth:`_Emitter._type_id`).

Las construcciones del modelo por REGIONES se retiraron del lenguaje en
v0.2.0; el emisor ya no necesita rechazarlas. Un nodo sin handler se sigue
rechazando con ``HIR005`` (:meth:`_Emitter._error_unsupported`), que es el
fail-fast contra un AST que la Semántica acepta y el esquema no transporta.

La dependencia ``google.protobuf`` se carga de forma PEREZOSA (``stubs.py``):
importar este módulo no la exige, ejecutar :func:`emit` sí.
"""

# Este paquete reemplaza al modulo emmit_IR.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .kinds import _PROTO_TYPE_KIND_NAMES, _py_type_kinds, _py_symbol_kinds, _py_hook_kinds
from .emitter import _Emitter
from .api import SCHEMA_VERSION, build_module, module_to_text, serialize, emit, emit_text

__all__ = ["build_module", "serialize", "module_to_text", "emit", "emit_text", "SCHEMA_VERSION"]
