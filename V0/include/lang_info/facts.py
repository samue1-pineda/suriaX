"""Hechos del compilador: fases del pipeline, severidades y nombres de hook."""

from __future__ import annotations

from typing import List


def _pipeline_stages() -> List[str]:
    """Fases que ``--emit-stage`` (y ``#test <fase>``) sabe volcar.

    Publicarlas evita que un consumidor -- el visualizador de la extension --
    tenga que llevar su propia lista: una fase nueva aparece sola.
    """
    try:
        from src.frontend.parser.parser import Parser
    except ImportError:  # pragma: no cover - ejecucion directa
        return []
    return Parser.available_stages()


def _severities() -> list:
    """Escala de severidad de diagnósticos, de menor a mayor gravedad."""
    try:
        from error_handler.error import Severity
    except ImportError:  # pragma: no cover
        from error import Severity  # type: ignore
    ordered = sorted(Severity.ORDER, key=lambda s: Severity.ORDER[s])
    return [{"name": s, "rank": Severity.ORDER[s]} for s in ordered]


def _hook_names() -> List[str]:
    """Nombres de hook del SET FIJO (``__x__``), fuente ``semantic/hooks/``."""
    try:
        from src.frontend.semantic.hooks import HOOK_SPECS
    except ImportError:  # pragma: no cover
        try:
            from frontend.semantic.hooks import HOOK_SPECS  # type: ignore
        except ImportError:
            return []
    return sorted(f"__{name}__" for name in HOOK_SPECS)
