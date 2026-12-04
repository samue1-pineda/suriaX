"""Loader del intérprete: deserializa y VALIDA un ``.phir`` (Module protobuf).

Primera pieza real de la Fase 5.5 (``ARQUITECTURA.md`` secc. 4/13-1): el
punto donde el HIR emitido por el frontend (``compiler/suriax_hir/emmit_IR/``)
entra al mundo del intérprete. Responsabilidades — y nada más:

 - leer los bytes de un ``.phir`` y parsearlos como ``Module``;
 - **fail-fast de esquema**: ``schema_version`` fuera de
   :data:`SUPPORTED_SCHEMA_VERSIONS` se rechaza con error claro ANTES de
   tocar el contenido (nunca interpretar bytes con un layout desconocido);
 - **normalizar el esquema 1** (tipos inline, sin pool) a la forma de hoy
   (``compiler/suriax_hir/schema_v1.normalize_v1``): desde ahí el intérprete tiene un
   solo camino, el del esquema 2;
 - indexar los hooks (``Module.symbols.hooks`` -> dict ``(owner, kind)``)
   en O(1), el mismo re-enlace que hará ``hook/dispatch.py``;
 - producir el resumen legible del módulo (``summarize``) que usa la CLI.

El tree-walk (evaluator/environment/values) NO vive aquí: flujo
unidireccional ``loader -> interpreter -> evaluator`` (secc. 4). Reusa los
stubs de ``compiler/suriax_hir/stubs.py`` — un solo lugar sabe generar/cargar
``hir_pb2`` en todo el proyecto.
"""

# Este paquete reemplaza al modulo loader.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .module import SUPPORTED_SCHEMA_VERSIONS, HIRLoadError, load_module
from .unit import index_hooks, Unit
from .image import Image, _type_params_of, load_image
from .summary import summarize

__all__ = ["SUPPORTED_SCHEMA_VERSIONS", "HIRLoadError", "load_module", "index_hooks", "format_type", "summarize", "Unit", "Image", "load_image"]
