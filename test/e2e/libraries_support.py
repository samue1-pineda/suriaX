"""Lo compartido por los ``test_libraries_*.py``: importar y usar librerías y
paquetes de punta a punta.

Cada prueba escribe su propio árbol de proyecto en un temporal
(``helpers.run_project``): se prueba el mecanismo, no el contenido de la
stdlib. Una unidad se identifica por su nombre calificado (``IO.stdp``), y así
dos paquetes pueden publicar submódulos homónimos.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


W = "fn __write__(str s) -> void;\n"

#: un paquete 'text' con DOS submódulos: el caso que exige nombres calificados.
PKG = {
    "lib/text/main.libsrx": "#export package as text\n",
    "lib/text/upper.libsrx": W + """
fn shout(str s) -> void { __write__(s); __write__("!\\n"); }
fn twice(int n) -> int { return n * 2; }
#export as upper
""",
    "lib/text/lower.libsrx": W + """
fn whisper(str s) -> void { __write__(s); __write__("...\\n"); }
#export as lower
""",
}


def _main(body: str, extra: str = "") -> dict:
    return {**PKG, "main.srcx": extra + "\nfn main() -> int {\n" + body +
            "\n    return 0;\n};\n"}
