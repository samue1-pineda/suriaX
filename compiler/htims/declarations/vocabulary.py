"""El vocabulario de las declaraciones: decoradores, argumentos y hooks reservados."""

from __future__ import annotations

from typing import Tuple

#: Decoradores reconocidos (``@signature(...)`` o ``@htims.signature(...)``);
#: ``hook`` es el alias obsoleto de ``signature``.
_PURE = ("signature", "hook")

_EXTENDS = ("signature_extends",)

_DECORATORS = _PURE + _EXTENDS

#: constante de módulo que da nombre al proyecto.
_PROJECT_CONST = "PROJECT"

#: argumentos comunes a los dos decoradores.
_ARGS = ("name", "owner", "params", "returns")

#: los que solo acepta ``@signature_extends`` (el contrato con C++).
_ARGS_CXX = ("cxx", "logic")

#: Vocabulario fijo del compilador (``HOOK_SPECS`` de ``compiler/sema/hooks``).
#: Duplicado para no importar la Semántica;
#: ``test/unit/test_htims_declarations.py`` comprueba que coinciden.
RESERVED_HOOKS: Tuple[str, ...] = (
    "__free__", "__sizeof__", "__print__", "__len__",
    "__cast__", "__index__", "__index_set__", "__eq__",
    "__min__", "__max__", "__hash__", "__cmp__",
)
