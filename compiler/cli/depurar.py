"""Lee las banderas de la terminal escritas en la configuración del depurador (``--dap``).

El depurador (``runtime/interpreter/dap``) no conoce la CLI; este módulo,
que conoce a los dos, traduce ``"flags": ["--test"]`` a lo que hay que
pedir al compilar y al ejecutar.
"""

from __future__ import annotations

import contextlib
import io
from typing import Dict, List

from .args import build_parser

#: banderas válidas al depurar: volcados y las que cambian cómo se ejecuta.
#: El resto (las que no compilan un programa o lo mandan a la VM) se rechaza
#: diciendo por qué.
_AL_COMPILAR = ("emit_ast_json", "emit_tokens", "emit_hir", "hir_pretty",
                "dump_symbols", "hir_text")
_AL_EJECUTAR = {"trace_exec": "trace_exec", "trace_memory": "trace_memory",
                "pruebas": "pruebas"}


def banderas(programa: str, escritas: List[str]) -> Dict[str, dict]:
    """Las banderas escritas, leídas con el mismo analizador que la terminal.

    Devuelve ``{"compilar": {...}, "ejecutar": {...}}``: los argumentos de
    ``CompileOptions`` y los de ``driver.execute``. Lanza ``ValueError`` con
    un mensaje para quien escribió la configuración.
    """
    escritas = [str(b) for b in escritas]
    parser = build_parser()
    vacio = parser.parse_args([programa])
    dicho = io.StringIO()
    try:
        with contextlib.redirect_stderr(dicho), contextlib.redirect_stdout(dicho):
            pedido = parser.parse_args([programa, *escritas])
    except SystemExit:
        motivo = (dicho.getvalue().strip().splitlines() or ["?"])[-1]
        raise ValueError(f"banderas no válidas en 'flags': {motivo}") from None
    if pedido.source != programa:
        raise ValueError("'flags' no puede nombrar otro programa: el que se "
                         "depura es 'program'")

    compilar, ejecutar, sobran = {}, {}, []
    for nombre, valor in vars(pedido).items():
        if nombre == "source" or valor == getattr(vacio, nombre, None):
            continue
        if nombre in _AL_COMPILAR:
            compilar[nombre] = valor
        elif nombre in _AL_EJECUTAR:
            ejecutar[_AL_EJECUTAR[nombre]] = valor
        else:
            sobran.append("--" + nombre.replace("_", "-"))
    if sobran:
        raise ValueError(
            f"{', '.join(sorted(sobran))}: esa bandera no se puede usar al "
            "depurar (no compila y ejecuta un programa en el intérprete). "
            "Valen las que piden un volcado (--emit-hir, --hir-pretty, "
            "--emit-ast-json, --emit-tokens, --dump-symbols-table, --hir-text) "
            "y --test, --trace-exec y --trace-memory")
    return {"compilar": compilar, "ejecutar": ejecutar}


__all__ = ["banderas"]
