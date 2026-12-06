"""Trinquete de ruff y mypy: ningún archivo puede tener más hallazgos que los anotados.

La deuda vieja (``utils/lint_budget.json``) se tolera; la nueva no. Un archivo
que no está en el presupuesto tiene presupuesto 0.

Uso::

    python utils/lint_budget.py            # falla si algún archivo empeoró
    python utils/lint_budget.py --update   # anota los conteos actuales (solo si nada empeoró)

Cuando un archivo mejora se dice, para bajar el presupuesto con ``--update``.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections import Counter

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUDGET = os.path.join(REPO, "utils", "lint_budget.json")
_MYPY_LINE = re.compile(r"^(.+?):\d+: error: ")


def _norm(path: str) -> str:
    return os.path.relpath(os.path.join(REPO, path), REPO).replace(os.sep, "/")


def _ruff() -> Counter:
    proc = subprocess.run([sys.executable, "-m", "ruff", "check", ".", "--output-format", "json"],
                          cwd=REPO, capture_output=True, text=True, encoding="utf-8")
    if proc.returncode not in (0, 1):
        raise RuntimeError(f"ruff no corrió: {proc.stderr.strip()}")
    return Counter(_norm(d["filename"]) for d in json.loads(proc.stdout))


def _mypy() -> Counter:
    proc = subprocess.run([sys.executable, "-m", "mypy", "--no-error-summary"], cwd=REPO,
                          capture_output=True, text=True, encoding="utf-8")
    if proc.returncode not in (0, 1):
        raise RuntimeError(f"mypy no corrió: {proc.stderr.strip() or proc.stdout[-400:]}")
    out: Counter = Counter()
    for line in proc.stdout.splitlines():
        m = _MYPY_LINE.match(line)
        if m:
            out[_norm(m.group(1))] += 1
    return out


def main(argv: list) -> int:
    actual = {"ruff": _ruff(), "mypy": _mypy()}
    presupuesto: dict = {}
    if os.path.isfile(BUDGET):
        with open(BUDGET, encoding="utf-8") as fh:
            presupuesto = json.load(fh)
    elif "--update" in argv:
        presupuesto = actual   # el primer presupuesto es la deuda de hoy
    peor, mejor = [], []
    for tool, conteo in actual.items():
        anotado = presupuesto.get(tool, {})
        for path in sorted(set(conteo) | set(anotado)):
            hoy, antes = conteo.get(path, 0), anotado.get(path, 0)
            if hoy > antes:
                peor.append(f"  {tool}: {path}: {antes} -> {hoy}")
            elif hoy < antes:
                mejor.append(f"  {tool}: {path}: {antes} -> {hoy}")
    total = {tool: sum(c.values()) for tool, c in actual.items()}
    print("hallazgos: " + ", ".join(f"{t} {n}" for t, n in total.items()))
    if peor:
        print("EMPEORÓ (arréglalo antes de seguir):")
        print("\n".join(peor))
        return 1
    if "--update" in argv:
        with open(BUDGET, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({t: dict(sorted(c.items())) for t, c in actual.items()}, fh, indent=1)
            fh.write("\n")
        print(f"presupuesto actualizado en {os.path.relpath(BUDGET, REPO)}")
    elif mejor:
        print("mejoró (baja el presupuesto con --update):")
        print("\n".join(mejor))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
