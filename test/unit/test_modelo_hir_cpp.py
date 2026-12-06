"""El modelo C++ del HIR (``hir_modelo.hpp``, generado por
``utils/gen_hir_cpp.py`` y versionado) está al día con ``hir.proto``.

Un campo nuevo que el modelo no conoce se saltaría al leer el ``.phir`` y la
VM ejecutaría otro programa sin decir nada. Se regenera en memoria y se
compara byte a byte, sin binario ni compilador de C++.
"""

from __future__ import annotations

import os
import subprocess
import sys

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_GENERADOR = os.path.join(_REPO, "utils", "gen_hir_cpp.py")


def test_el_modelo_cpp_del_hir_coincide_con_el_esquema():
    proc = subprocess.run([sys.executable, _GENERADOR, "--check"],
                          capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=120)
    assert proc.returncode == 0, (
        "el modelo C++ del HIR no corresponde al .proto: "
        "corre 'python utils/gen_hir_cpp.py' y haz commit de los dos "
        f"juntos\n{proc.stderr}")
