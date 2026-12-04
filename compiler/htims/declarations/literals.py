"""Leer literales del AST de Python (str, lista de str, bool)."""

from __future__ import annotations

import ast
from typing import List, Optional


def _literal_str(node: ast.expr) -> Optional[str]:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _literal_str_list(node: ast.expr) -> Optional[List[str]]:
    if not isinstance(node, (ast.List, ast.Tuple)):
        return None
    out: List[str] = []
    for item in node.elts:
        text = _literal_str(item)
        if text is None:
            return None
        out.append(text)
    return out


def _literal_bool(node: ast.expr) -> Optional[bool]:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, bool) else None
