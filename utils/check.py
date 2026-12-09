"""Corre todas las verificaciones del repositorio y dice cuáles no pudo correr.

Uso::

    python utils/check.py             # todo
    python utils/check.py --rapido    # sin backend, bootstrap, diferencial ni documentación

Sale con 0 si todo corrió y pasó, 1 si algo falló y 2 si nada falló pero
alguna verificación no se pudo correr (falta la herramienta): una
verificación que no corrió no cuenta como pasada.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable


def _tool(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    try:
        __import__(name.replace("-", "_"))
        return name
    except ImportError:
        return None


def _checks(rapido: bool) -> list:
    """``(nombre, comando o None, motivo si no se puede correr)``."""
    out: list[tuple[str, list[str] | None, str | None]] = []
    out.append(("suite", [PY, "test/main.py"] if rapido else [PY, "test/main.py", "--todo"], None))
    out.append(("modelo C++ del HIR al día", [PY, "utils/gen_hir_cpp.py", "--check"], None))
    lint = _tool("ruff") and _tool("mypy")
    out.append(("ruff y mypy (sin deuda nueva)",
                [PY, "utils/lint_budget.py", "--only", "ruff,mypy"] if lint else None,
                "falta ruff o mypy"))
    out.append(("buf lint del HIR (sin deuda nueva)",
                [PY, "utils/lint_budget.py", "--only", "buf"] if shutil.which("buf") else None,
                "falta buf"))
    node = shutil.which("node")
    out.append(("pruebas del target web", [node, "--test", *_web_tests()] if node else None,
                "falta node"))
    tsc = shutil.which("tsc")
    out.append(("tsc (target web)",
                [tsc, "--noEmit", "-p", "web", "--module", "preserve", "--moduleResolution", "bundler"]
                if tsc else None, "falta tsc (TypeScript)"))
    if not rapido:
        # todo el corpus en los tres motores: tarda, por eso solo en la corrida completa
        out.append(("diferencial intérprete/VM/web",
                    [PY, "utils/differential.py"] if node else None, "falta node"))
        sphinx = _tool("sphinx-build")
        out.append(("documentación (sphinx -W)",
                    [PY, "-m", "sphinx", "-W", "-b", "html", "docs/source", "docs/build/html"]
                    if sphinx else None, "falta sphinx"))
    return out


def _web_tests() -> list:
    carpeta = os.path.join(REPO, "test", "web")
    return sorted(os.path.join("test", "web", f) for f in os.listdir(carpeta) if f.endswith(".test.ts"))


def main(argv: list) -> int:
    rapido = "--rapido" in argv
    resultados = []
    for nombre, cmd, motivo in _checks(rapido):
        if cmd is None:
            resultados.append((nombre, "NO CORRIÓ", motivo, 0.0))
            continue
        inicio = time.perf_counter()
        proc = subprocess.run(cmd, cwd=REPO)
        dur = time.perf_counter() - inicio
        resultados.append((nombre, "pasó" if proc.returncode == 0 else "FALLÓ",
                           f"salida {proc.returncode}", dur))
    print("\n" + "=" * 72)
    for nombre, estado, detalle, dur in resultados:
        print(f"  {estado:10s} {nombre:32s} {detalle}  ({dur:.0f} s)")
    if any(e == "FALLÓ" for _, e, _, _ in resultados):
        return 1
    if any(e == "NO CORRIÓ" for _, e, _, _ in resultados):
        print("\nAlgo no se pudo correr: instálalo antes de dar el cambio por verificado.")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
