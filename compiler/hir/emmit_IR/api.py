"""La API pública: construir el módulo, serializarlo y escribirlo."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from compiler.sema.symbol_table import SymbolTable
from typing import List, Optional, Tuple
from .emitter import _Emitter


SCHEMA_VERSION = 2


def build_module(
    program: ast.Program,
    table: SymbolTable,
    *,
    source_file: str = "",
    libraries: Optional[dict] = None,
    schema_version: int = SCHEMA_VERSION,
) -> Tuple[Optional[object], List]:
    """Construye el ``Module`` de un programa que pasó la Semántica sin errores.

    ``schema_version`` es 2 (pool de tipos) o 1 (derivado del 2 con
    ``schema_v1.to_schema_v1``); otro valor lanza ``ValueError``.
    ``libraries`` (``alias -> ruta fuente``) llena ``Module.libraries`` con
    una referencia ``<alias>.phir`` por unidad importada.
    Devuelve ``(Module, [])`` o ``(None, errores)``.
    """
    from ..schema_v1 import EMITTABLE_SCHEMAS, SCHEMA_V1, to_schema_v1
    if schema_version not in EMITTABLE_SCHEMAS:
        # la CLI ya lo restringe; esto cubre a quien llama a la API directo
        raise ValueError(
            f"schema_version {schema_version} no se puede emitir "
            f"(se emiten: {', '.join(map(str, EMITTABLE_SCHEMAS))})")
    emitter = _Emitter(source_file)
    module = emitter.emit_module(program, table)
    if libraries:
        for alias in libraries:
            ref = module.libraries.add()
            ref.alias = alias
            ref.phir = f"{alias}.phir"
    if emitter.errors:
        return None, emitter.errors
    if schema_version == SCHEMA_V1:
        module = to_schema_v1(module)
    return module, []


def module_to_text(module) -> str:
    """``Module`` -> formato de texto de protobuf (el de ``text_format``)."""
    from ..wire import message_to_text
    texto = message_to_text(module)
    return texto + "\n" if texto else ""


def serialize(module) -> bytes:
    """Serializa un ``Module`` a bytes, de forma determinista.

    Es el único sitio que llama a ``SerializeToString``: el orden de los
    ``map<>`` tiene que ser estable para que el mismo programa dé siempre el
    mismo ``.phir`` (``test/unit/test_hir_reproducible.py``).
    """
    return module.SerializeToString(deterministic=True)


def emit(
    program: ast.Program,
    table: SymbolTable,
    *,
    source_file: str = "",
) -> Tuple[Optional[bytes], List]:
    """Atajo: :func:`build_module` + serialización a bytes."""
    module, errors = build_module(program, table, source_file=source_file)
    if module is None:
        return None, errors
    return serialize(module), []


def emit_text(program: ast.Program, table: SymbolTable, *, source_file: str = "") -> Tuple[Optional[str], List]:
    """Atajo: :func:`build_module` + formato de texto (``#test hir``)."""
    module, errors = build_module(program, table, source_file=source_file)
    if module is None:
        return None, errors
    return module_to_text(module), []


# 'emitter' necesita SCHEMA_VERSION al ejecutar y no puede importarlo al
# cargar sin formar un ciclo con este archivo.
from . import emitter as _emitter_module  # noqa: E402
_emitter_module.SCHEMA_VERSION = SCHEMA_VERSION
