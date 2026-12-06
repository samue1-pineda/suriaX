#!/usr/bin/env python3
"""Vuelca los tokens de un ``.srcx`` (por defecto ``sample.srcx``) y sus errores léxicos.

Uso:
    python run_lexer.py [archivo.srcx]

Si el archivo empieza con ``#test lexer`` el volcado lo hace el parser; si
no, lo hace este script.
"""

from __future__ import annotations

import os
import sys

# permitir ejecutar el script directamente: la raíz del repositorio en sys.path.
_REPO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", ".."))
_V0_ROOT = os.path.join(_REPO_ROOT, "compiler")
if _V0_ROOT not in sys.path:
    sys.path.insert(0, _V0_ROOT)

from compiler.lexer import source_reader          # noqa: E402
from compiler.lexer.lexer import Lexer            # noqa: E402
from compiler.parse.parser import Parser         # noqa: E402


def main(argv: list[str]) -> int:
    path = argv[1] if len(argv) > 1 else os.path.join(
        os.path.dirname(__file__), "sample.srcx"
    )

    if not os.path.isfile(path):
        print(f"archivo no encontrado: {path}", file=sys.stderr)
        return 2

    # 1. decodificacion UTF-8 -> str (fase previa al lexer)
    source = source_reader.read_file(path)

    # 2. lexer -> list[Token]
    lexer = Lexer(source, file=path)
    tokens = lexer.tokenize()

    # 3. parser: orquesta la directiva #test lexer
    parser = Parser(tokens)
    executed = parser.run_test_directive()

    if executed is None:
        # el archivo no pidio #test lexer; volcamos igual para la prueba.
        print(f"=== dump directo  ({len(tokens)} tokens) ===")
        for i, tok in enumerate(tokens):
            print(f"[{i:>3}] {tok!r}")

    # 4. reporte de errores lexicos recuperados
    if lexer.errors:
        print("\n=== errores lexicos ===")
        for err in lexer.errors:
            print(f"  {err.code}: {err.message}  ({err.loc})")
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
