"""Regenerar el modelo C++ del HIR, o comprobar que está al día (``--check``)."""

import os
import sys

from .generate import generate
from .paths import OUTPUT


def main(argv) -> int:
    texto = generate()
    if "--check" in argv:
        actual = ""
        if os.path.isfile(OUTPUT):
            with open(OUTPUT, encoding="utf-8") as fh:
                actual = fh.read()
        if actual != texto:
            print(f"{OUTPUT} esta desactualizado: corre 'python backend/tools/gen_hir_cpp.py'",
                  file=sys.stderr)
            return 1
        return 0
    with open(OUTPUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(texto)
    print(f"generado {OUTPUT}")
    return 0
