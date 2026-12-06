"""Escaneo estático de las declaraciones de hooks en los ``.py`` de ``calls_dir``.

Lee cada archivo con ``ast.parse``, sin importarlo ni ejecutarlo, así que
todo argumento de un decorador tiene que ser un literal (``EXT025``).
"""

from __future__ import annotations

from .vocabulary import _PURE, _EXTENDS, _DECORATORS, _PROJECT_CONST, _ARGS, _ARGS_CXX, RESERVED_HOOKS
from .hook_decl import HookDecl
from .literals import _literal_str, _literal_str_list, _literal_bool
from .decorators import _decorator_name, _valid_hook_name, _scan_decorator
from .scanning import scan_file, scan_files

__all__ = ["RESERVED_HOOKS", "HookDecl", "scan_file", "scan_files"]
