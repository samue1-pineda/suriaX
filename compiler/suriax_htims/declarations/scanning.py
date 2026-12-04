"""Recorrer archivos y juntar sus declaraciones."""

from __future__ import annotations

import ast
import os
from typing import List, Sequence, Tuple
from ..errors import EXT010, EXT011, EXT012, EXT024, ExtensionError
from .decorators import _decorator_name, _scan_decorator
from .hook_decl import HookDecl
from .literals import _literal_str
from .vocabulary import _PROJECT_CONST


def scan_file(path: str) -> Tuple[str, List[HookDecl], List[ExtensionError]]:
    """Escanea UN ``.py``: devuelve ``(proyecto, declaraciones, errores)``.

    ``proyecto`` es el valor de ``PROJECT`` a nivel de módulo, o ``''``.
    El archivo no se importa en ningún momento.
    """
    module = os.path.splitext(os.path.basename(path))[0]
    try:
        with open(path, "rb") as fh:
            source = fh.read()
    except OSError as exc:
        return "", [], [ExtensionError(
            EXT010, f"no se pudo leer la extensión: {exc}", file=path)]

    try:
        tree = ast.parse(source, filename=path)
    except (SyntaxError, ValueError) as exc:
        line = getattr(exc, "lineno", None) or 1
        column = getattr(exc, "offset", None) or 1
        return "", [], [ExtensionError(
            EXT011, f"la extensión no es Python válido: {exc.msg if isinstance(exc, SyntaxError) else exc}",
            file=path, line=line, column=column)]

    project = ""
    for node in tree.body:  # 'PROJECT' solo a nivel de módulo
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id == _PROJECT_CONST:
                value = _literal_str(node.value)
                if value:
                    project = value

    decls: List[HookDecl] = []
    errors: List[ExtensionError] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            nombre = _decorator_name(decorator)
            if nombre is None:
                continue
            decl, decl_errors = _scan_decorator(
                decorator, nombre, func_name=node.name, module=module,
                path=path)
            errors.extend(decl_errors)
            if decl is not None:
                decls.append(decl)

    # orden estable por posición: dos corridas dan la misma lista y los
    # diagnósticos de duplicado siempre señalan la MISMA repetición.
    decls.sort(key=lambda d: (d.line, d.column))
    return project, decls, errors


def scan_files(paths: Sequence[str]) -> Tuple[str, List[HookDecl], List[ExtensionError]]:
    """Escanea varios ``.py`` y consolida el resultado.

    Detecta lo que un archivo aislado no puede ver: el mismo ``(dueño,
    hook)`` declarado dos veces (EXT024) y dos ``PROJECT`` en conflicto
    (EXT012).
    """
    project = ""
    project_file = ""
    decls: List[HookDecl] = []
    errors: List[ExtensionError] = []
    by_key: dict[Tuple[str, str], HookDecl] = {}

    for path in paths:
        found_project, found_decls, found_errors = scan_file(path)
        errors.extend(found_errors)
        if found_project:
            if project and found_project != project:
                errors.append(ExtensionError(
                    EXT012, f"el nombre del proyecto se declara dos veces con "
                            f"valores distintos: '{project}' en "
                            f"{os.path.basename(project_file)} y "
                            f"'{found_project}' aquí",
                    file=path))
            else:
                project, project_file = found_project, path
        for decl in found_decls:
            previous = by_key.get(decl.key)
            if previous is not None:
                errors.append(ExtensionError(
                    EXT024, f"el hook '{decl.name}' de '{decl.owner}' ya está "
                            f"declarado en {os.path.basename(previous.file)}:"
                            f"{previous.line}",
                    file=decl.file, line=decl.line, column=decl.column))
                continue
            by_key[decl.key] = decl
            decls.append(decl)

    return project, decls, errors
