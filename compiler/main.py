#!/usr/bin/env python3
"""Entrypoint del compilador suriaX: prepara ``sys.path`` y cede el control a ``compiler.cli``.

    python compiler/main.py archivo.srcx
    python compiler/main.py archivo.srcx --emit-ast-json --emit-tokens
    python compiler/main.py --check          # verifica dependencias y configuracion
    python compiler/main.py --init-config    # genera .suriaX_config.yaml
"""

from __future__ import annotations

import os
import sys
import time

#: lo más cerca posible del arranque: ``--time`` mide también lo anterior a
#: la primera fase
ARRANQUE = time.perf_counter()

# 'compiler/' y la raíz del repositorio, para importar desde cualquier CWD
_V0_ROOT = os.path.abspath(os.path.dirname(__file__))
_REPO_ROOT = os.path.dirname(_V0_ROOT)
for _p in (_V0_ROOT, _REPO_ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# las pasadas son recursivas; el anidamiento excesivo es PAR (ExpressionTooDeepError)
sys.setrecursionlimit(10_000)

from compiler.cli import main  # noqa: E402  (después del bootstrap de sys.path)

__all__ = ["main"]


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
