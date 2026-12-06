"""Orquestador del intérprete: monta los globales de la imagen y ejecuta la entrada o las pruebas.

API: :func:`run` y :func:`run_tests`.
"""

from __future__ import annotations

from .module_level import _SK_STRUCT, _build_globals, _run_module_level, _execute_module_items, _destroy_globals
from .uncaught import _program_exception_classes, _as_program_exception, _describe_uncaught
from .running import run
from .testing import run_tests, _run_isolated_test, _run_test_case, _failure_of, _describe_failure

__all__ = ["run", "run_tests"]
