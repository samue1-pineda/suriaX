"""Un diagnóstico y un valor, en la forma que consume el playground."""

from __future__ import annotations

import json
from compiler.syntax.t_types import StringValue
from typing import Any, Dict


def _diag(error: Any, phase: str) -> Dict[str, Any]:
    """Un diagnóstico como dato plano, con la misma forma que el del LSP."""
    return {
        "code": getattr(error, "code", ""),
        "message": str(getattr(error, "message", error)),
        "line": getattr(error, "line", None) or getattr(error, "ln", 0) or 0,
        "column": getattr(error, "column", None) or getattr(error, "col", 0) or 0,
        "severity": getattr(error, "severity", "critical"),
        "phase": phase,
    }


def _value_of(value: Any) -> str:
    """El valor de un token, en texto y **sin repr de Python**.

    Importa para las cadenas: su valor no es texto plano sino los segmentos que
    el lexer separó, y ``repr`` los enseñaba como ``Str(['x ', Interp('a')])``
    —la estructura interna del compilador— en una página que mira alguien que
    no la conoce. Aquí salen como lo que significan: ``"x " + {a}``, que es
    exactamente lo que el análisis léxico decidió partir.
    """
    if isinstance(value, StringValue):
        piezas = [json.dumps(p, ensure_ascii=False) if isinstance(p, str)
                  else "{" + p.expr + "}" for p in value.parts]
        return " + ".join(piezas) if piezas else '""'
    return str(value)
