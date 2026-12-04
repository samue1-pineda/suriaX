"""La API pública: construir el módulo, serializarlo y escribirlo."""

from __future__ import annotations

from suriax_ast import ast_nodes as ast
from suriax_sema.symbol_table import SymbolTable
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
    """Construye el message ``Module`` del programa VALIDADO (sin serializar).

    ``schema_version`` elige el esquema (``--hir-schema``): el 2 (por defecto,
    con pool de tipos) o el 1 (tipos inline, sin pool). El emisor construye
    SIEMPRE el 2; el 1 se deriva de él en un paso aparte
    (``schema_v1.to_schema_v1``), así que no hay dos emisores que puedan
    divergir.

    Precondición (la garantiza el llamador, ver ``compiler/main.py``): la fase
    Semántica terminó SIN errores — nunca se cruza la frontera con un
    programa inválido. Devuelve ``(Module, [])`` o ``(None, errores)``.

    ``libraries`` (``alias -> ruta fuente``, de ``semantic.analyze``) llena
    ``Module.libraries``: cada unidad importada se REFERENCIA por su
    ``<alias>.phir`` (emitido aparte, ver ``compiler/main.py``) — los exports no
    se re-embeben en este módulo (Symbol IMPORT opaco).

    Es la primitiva de la fase: :func:`emit` (binario ``.phir``) y
    :func:`module_to_text` (``.phir.txt`` / ``#test hir``) derivan de un
    MISMO ``Module`` — un solo recorrido del árbol aunque se pidan ambos.
    """
    from ..schema_v1 import EMITTABLE_SCHEMAS, SCHEMA_V1, to_schema_v1
    if schema_version not in EMITTABLE_SCHEMAS:
        # fail-fast: la CLI ya lo restringe, pero un llamador de la API no
        # puede pedir un esquema que nadie sabe leer y recibir otro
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
    """``Module`` -> formato de TEXTO de protobuf (debugging del formato).

    El formato es el de ``text_format`` de protobuf, escrito por
    ``wire.message_to_text``: era la ultima llamada que ataba el proyecto a
    la libreria (ver ``stubs.py``).
    """
    from ..wire import message_to_text
    texto = message_to_text(module)
    return texto + "\n" if texto else ""


def serialize(module) -> bytes:
    """Serializa un ``Module`` a bytes. **Único** sitio del repositorio que
    llama a ``SerializeToString``.

    Usa la serialización DETERMINISTA de protobuf porque los ``map<>`` de la
    ``SymbolTable`` se escriben en orden no especificado: sin esto, compilar
    dos veces el mismo archivo daba artefactos con los mismos datos y bytes
    distintos. Eso invalidaba los golden ``.phir``, cualquier caché por hash y
    el diferencial que ``docs/source/internals/hir_schema_v2.md`` necesita para demostrar que un
    cambio del emisor no alteró la salida. Lo sostiene
    ``test/unit/test_hir_reproducible.py``, incluido un test que compila en
    tres procesos y compara hashes.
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


# Nombres que archivos anteriores de este paquete usan al ejecutar y que
# no podían importar al cargar sin formar un ciclo: se los da este archivo.
from . import emitter as _emitter_module  # noqa: E402
_emitter_module.SCHEMA_VERSION = SCHEMA_VERSION
