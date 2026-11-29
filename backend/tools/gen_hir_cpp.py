"""Genera ``backend/include/suriax/hir/hir_modelo.hpp`` desde ``hir.proto``.

Es la entrada; el generador vive en ``backend/tools/hir_cpp_gen/`` (ver su
``__init__.py``: qué hace cada archivo y por qué el modelo se genera).

Uso::

    python backend/tools/gen_hir_cpp.py            # regenera el encabezado
    python backend/tools/gen_hir_cpp.py --check    # falla si está desactualizado
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from hir_cpp_gen import generate, main  # noqa: E402

__all__ = ["generate", "main"]

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
