"""Hooks de tipo (``hook fn __foo__``): vocabulario, dueño y validación de firma.

Añadir un hook es añadir una entrada a :data:`HOOK_SPECS`; el lexer y el
parser no validan nombres.
"""

from __future__ import annotations

from .vocabulary import HookKind, HookSpec, HOOK_SPECS, KNOWN_HOOKS, CALL_HOOKS, classify_hook
from .owner import hook_owner_type_name, _nominal_ptr_target, _nominal_target
from .validation import validate_hook, _validate_declared

__all__ = ["HookKind", "HookSpec", "HOOK_SPECS", "KNOWN_HOOKS", "CALL_HOOKS", "classify_hook", "validate_hook", "hook_owner_type_name"]
