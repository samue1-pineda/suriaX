"""Canales de CONSULTA: lo que un editor o un visualizador le pregunta al
compilador sin pedirle que compile un artefacto.

Son tres preguntas distintas y ninguna produce un ``.phir``:

- ``emit_stage``        — enséñame UNA fase de este archivo (lo que hace
  ``#test <fase>``, pero pedido desde fuera, para que el visualizador no
  obligue al usuario a escribir una directiva);
- ``emit_diagnostics``  — dime TODO lo que está mal en este buffer, en JSON;
- ``emit_extensions``   — dime qué extensiones (HTIMS) tiene este proyecto.

Viven en el driver y no en la CLI porque la pregunta es del compilador; la
CLI solo elige que la respuesta salga por stdout. ``emit_diagnostics`` y
``emit_extensions`` devuelven el dato y quien llama lo serializa; ``emit_stage``
escribe por el volcador del parser, que ya es un contrato aparte.
"""

# Este paquete reemplaza al modulo inspect.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .extensions import emit_extensions
from .stage import emit_stage
from .extents import _token_extents, _with_extent, _with_file
from .index import emit_index
from .diagnostics import emit_diagnostics

__all__ = ["emit_stage", "emit_diagnostics", "emit_index", "emit_extensions"]
