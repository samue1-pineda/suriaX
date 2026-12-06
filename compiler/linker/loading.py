"""``load_library``: carga una librería por su nombre (simple o punteado) con resolución, caché y paquetes."""

from __future__ import annotations

import os
from typing import List, Optional

try:
    from compiler.errors import SemanticError
except ImportError:  # pragma: no cover - ejecucion directa
    import SemanticError  # type: ignore

from . import cache
from .cache import clear_cache, nueva_compilacion
from .library import LoadedLibrary
from .loader import (NOTE_SRCX_AS_LIB, parse_and_collect, reubicar,
                     validated_alias)
from .packages import load_package
from .resolver import (LIBSRX_EXT, Found, _name_candidates, find_library,
                       search_paths)

_MAX_DOTTED_PARTS = 2  # '<paquete>.<submodulo>'


def load_library(
    lib: str,
    *,
    source_path: Optional[str],
    config: Optional[dict],
    errors: List,
    notes: Optional[List] = None,
    ln: int,
    col: int,
) -> Optional[LoadedLibrary]:
    """Carga (o recupera de la caché) ``lib`` — simple o punteada (``IO.print``).

    Nunca lanza: acumula diagnósticos en ``errors`` (y avisos en ``notes``) y
    devuelve ``None`` si la librería no es usable. ``ln``/``col`` ubican el
    ``#import`` que la pidió.
    """
    parts = lib.split(".")
    root_name = parts[0]
    dotted = len(parts) > 1

    paths = search_paths(source_path, config)
    # un nombre punteado solo lo satisface un paquete; el archivo que
    # importa nunca es la librería que pide (ver 'find_library')
    found = find_library(root_name, paths, packages_only=dotted,
                         skip=source_path)
    if found is None:
        what = "paquete" if dotted else ".libsrx, paquete o .srcx"
        propio = ""
        if source_path and not dotted and os.path.splitext(
                os.path.basename(source_path))[0].lower() == root_name.lower():
            # el único candidato era él mismo: decirlo, es la causa
            propio = (f"; se omitió '{os.path.basename(source_path)}' porque "
                      "es el archivo que importa, y un archivo no puede "
                      "importarse a sí mismo (¿se llama igual que la "
                      "librería que quiere usar?)")
        errors.append(SemanticError.LibraryNotFoundError(
            f"no se encontró '{root_name}' ({what}) "
            f"(rutas probadas: {', '.join(paths)}){propio}",
            line=ln, column=col,
        ))
        return None

    if found.kind == "srcx" and notes is not None:
        notes.append({
            "code": NOTE_SRCX_AS_LIB,
            "message": f"se está usando un .srcx como librería "
                       f"('{os.path.basename(found.path)}'); se recomienda "
                       "usar .libsrx para estas situaciones",
            "file": found.path, "line": ln, "column": col,
        })

    # un submódulo importa a un hermano mientras su paquete se carga: se
    # carga solo el hermano (recargar el paquete sería un ciclo)
    if dotted and found.kind == "package" and cache.is_loading(found.path):
        return _hermano(lib, parts, found, config, errors, notes, ln, col)

    root = _load_cached(root_name, found, config, errors, notes, ln, col)
    if root is None:
        return root
    if not dotted:
        # el paquete entero: también reporta sus submódulos rotos
        for nombre in sorted(root.fallidos):
            _reporta_fallido(root, nombre, errors, ln, col)
        return root
    return _descend(lib, parts, root, errors, ln, col)


def _reporta_fallido(root: LoadedLibrary, nombre: str, errors: List,
                     ln: int, col: int) -> None:
    """Reporta (una vez) los errores de un submódulo que no compiló, con el
    SEM010 en la línea del import que lo pide."""
    pendientes = root.fallidos.get(nombre) or []
    for error in pendientes:
        if isinstance(error, SemanticError.InvalidLibraryError) and \
                not getattr(error, "file", None):
            reubicar(error, ln, col)
    errors.extend(pendientes)
    root.fallidos[nombre] = []


def _hermano(lib: str, parts: List[str], found: Found, config, errors: List,
             notes, ln: int, col: int) -> Optional[LoadedLibrary]:
    """Carga SOLO el submódulo ``parts[1]`` de un paquete que se está cargando."""
    if len(parts) > _MAX_DOTTED_PARTS:
        return _descend(lib, parts, LoadedLibrary(alias=parts[0], path=found.path),
                        errors, ln, col)
    sub_path = None
    for nombre in _name_candidates(parts[1]):
        candidato = os.path.abspath(os.path.join(found.path, nombre + LIBSRX_EXT))
        if os.path.isfile(candidato):
            sub_path = candidato
            break
    if sub_path is None:
        errors.append(SemanticError.UnknownLibraryMemberError(
            f"el paquete '{parts[0]}' no tiene un submódulo '{parts[1]}'",
            line=ln, column=col,
        ))
        return None
    cached = cache.get(sub_path)
    if cached is not None:
        return validated_alias(cached, parts[1], errors, ln, col)
    if cache.has_failed(sub_path):
        return None
    if cache.is_loading(sub_path):
        errors.append(SemanticError.InvalidLibraryError(
            f"import circular entre submódulos de '{parts[0]}': '{lib}' ya se "
            "está cargando (dos submódulos se importan entre sí)",
            line=ln, column=col,
        ))
        return None
    cache.mark_loading(sub_path)
    try:
        sub = parse_and_collect(parts[1], sub_path, config, errors, notes,
                                ln, col, expect_package=False)
    finally:
        cache.unmark_loading(sub_path)
    if sub is None:
        cache.mark_failed(sub_path)
        return None
    # misma identidad de unidad que le dará 'load_package' al terminar
    sub.unit = f"{parts[0]}.{sub.alias}"
    cache.put(sub_path, sub)
    return validated_alias(sub, parts[1], errors, ln, col)


def _descend(lib: str, parts: List[str], root: LoadedLibrary, errors: List,
             ln: int, col: int) -> Optional[LoadedLibrary]:
    """Nombre punteado -> el submódulo del paquete, por ALIAS."""
    if len(parts) > _MAX_DOTTED_PARTS:
        errors.append(SemanticError.InvalidLibraryError(
            f"'{lib}': subpaquetes anidados no soportados todavía "
            "(máximo '<paquete>.<submódulo>')",
            line=ln, column=col,
        ))
        return None
    sub = root.subs.get(parts[1])
    if sub is None and parts[1] in root.fallidos:
        # existe pero no compiló: sus errores, no un "no tiene un submódulo"
        _reporta_fallido(root, parts[1], errors, ln, col)
        return None
    if sub is None:
        errors.append(SemanticError.UnknownLibraryMemberError(
            f"el paquete '{parts[0]}' no tiene un submódulo '{parts[1]}' "
            f"(disponibles: {', '.join(sorted(root.subs)) or 'ninguno'})",
            line=ln, column=col,
        ))
        return None
    return sub


def _load_cached(lib: str, found: Found, config, errors, notes,
                 ln: int, col: int) -> Optional[LoadedLibrary]:
    cached = cache.get(found.path)
    if cached is not None:
        return validated_alias(cached, lib, errors, ln, col)
    if cache.has_failed(found.path):
        # ya reportado: el consumidor registra un import opaco, que corta la
        # cascada de errores derivados
        return None

    if cache.is_loading(found.path):
        errors.append(SemanticError.InvalidLibraryError(
            f"import circular de librerías detectado al cargar '{lib}'",
            line=ln, column=col,
        ))
        return None

    cache.mark_loading(found.path)
    try:
        if found.kind == "package":
            library = load_package(lib, found.path, found.parent, config,
                                   errors, notes, ln, col)
        else:
            library = parse_and_collect(lib, found.path, config, errors, notes,
                                        ln, col, expect_package=False)
    finally:
        cache.unmark_loading(found.path)

    if library is None:
        cache.mark_failed(found.path)
        return None
    cache.put(found.path, library)
    # se valida el alias después de cachear: el archivo es válido aunque este
    # import lo llame mal, y un import posterior lo encuentra en caché
    return validated_alias(library, lib, errors, ln, col)
