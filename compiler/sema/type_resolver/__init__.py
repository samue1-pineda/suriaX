"""Enlace de los tipos escritos (``TypeBinder``), colaborador de la resolución de scopes.

Valida que cada nominal escrito apunte a un tipo del scope actual (o
``AST005``), lo canonicaliza y enlaza ``__sizeof__`` en ``sizeof(T)``.
"""

from __future__ import annotations

from .binder import TypeBinder

__all__ = ["TypeBinder"]
