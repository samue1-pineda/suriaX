"""Pasada 1 de la Semántica: registra en el scope global lo declarado en el nivel superior.

Funciones, tipos, globales, hooks, dunders, traits e imports (resueltos
contra su ``.libsrx``), sin entrar en ningún cuerpo.
"""

from __future__ import annotations

from .registry import _resolve_bounds, _canonical, _register_type, _declare_type_params, _declare_type
from .functions import _collect_function, _collect_global_var
from .hooks import _SIMPLE_ENUM_NATIVE_HOOKS, _value_hooks_on_simple_enums, _collect_dunder, _collect_hook, _returned_literal
from .traits import _record_conformance, _collect_trait
from .types import _collect_struct, _collect_type_decl, _item_value, _collect_enum
from .imports import _collect_import_binding, _collect_import_dir, _collect_from_dir, _same_package, _visible_members, define_import
from .dispatch import run, _COLLECT_DISPATCH

__all__ = ["run", "define_import"]
