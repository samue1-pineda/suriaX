"""Trinquete de ruff, mypy y buf: ningún archivo puede tener más hallazgos que los anotados.

La deuda vieja (``utils/lint_budget.json``) se tolera; la nueva no. Un archivo
que no está en el presupuesto tiene presupuesto 0.

Uso::

    python utils/lint_budget.py              # falla si algún archivo empeoró
    python utils/lint_budget.py --update     # anota los conteos actuales (solo si nada empeoró)
    python utils/lint_budget.py --only buf   # solo esas herramientas (separadas por comas)

En buf la clave es ``archivo:REGLA``: el esquema es un solo archivo y lo que
interesa es qué regla empeoró.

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


def _buf() -> Counter:
    proc = subprocess.run(["buf", "lint", "--error-format=json"], cwd=REPO,
                          capture_output=True, text=True, encoding="utf-8")
    if proc.returncode not in (0, 100):   # 100: corrió y encontró hallazgos
        raise RuntimeError(f"buf no corrió: {proc.stderr.strip() or proc.stdout[-400:]}")
    out: Counter = Counter()
    for line in proc.stdout.splitlines():
        if line.startswith("{"):
            hallazgo = json.loads(line)
            out[f"{_norm(hallazgo['path'])}:{hallazgo['type']}"] += 1
    return out


TOOLS = {"ruff": _ruff, "mypy": _mypy, "buf": _buf}


def main(argv: list) -> int:
    nombres = list(TOOLS)
    if "--only" in argv:
        nombres = argv[argv.index("--only") + 1].split(",")
        desconocidas = [n for n in nombres if n not in TOOLS]
        if desconocidas:
            print(f"herramienta desconocida: {', '.join(desconocidas)}")
            return 2
    actual = {n: TOOLS[n]() for n in nombres}
    presupuesto: dict = {}
    if os.path.isfile(BUDGET):
        with open(BUDGET, encoding="utf-8") as fh:
            presupuesto = json.load(fh)
    if "--update" in argv:
        # el primer presupuesto de una herramienta es su deuda de hoy
        for tool, conteo in actual.items():
            presupuesto.setdefault(tool, dict(conteo))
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
        # las herramientas que no corrieron conservan su presupuesto
        nuevo = {**presupuesto, **{t: dict(sorted(c.items())) for t, c in actual.items()}}
        with open(BUDGET, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(nuevo, fh, indent=1)
            fh.write("\n")
        print(f"presupuesto actualizado en {os.path.relpath(BUDGET, REPO)}")
    elif mejor:
        print("mejoró (baja el presupuesto con --update):")
        print("\n".join(mejor))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
