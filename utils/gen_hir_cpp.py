"""Genera ``backend/include/hir/hir_modelo.hpp`` desde ``hir.proto``.

El generador vive en ``utils/hir_cpp_gen/``.

Uso::

    python utils/gen_hir_cpp.py            # regenera el encabezado
    python utils/gen_hir_cpp.py --check    # falla si está desactualizado
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from hir_cpp_gen import generate, main  # noqa: E402

__all__ = ["generate", "main"]

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
