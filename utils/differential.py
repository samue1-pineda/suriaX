"""Prueba diferencial de todo el corpus: intérprete contra VM y target web.

Cada programa ``.srcx`` del repositorio se compila una vez a ``.phir`` y se
ejecuta en el intérprete (el oráculo) y en los otros motores. Para cada
motor el resultado es uno de estos:

- ``igual``: misma salida, mismo código de salida, mismos códigos de error;
- ``parcial``: el motor rechazó el programa con su código (``VM0xx``,
  ``WEBxxx``) o dijo que no lo cubre. Un motor parcial puede hacerlo
  (propuesta de referencia, 4.1), así que no es un fallo;
- ``distinto``: corrió y dio otra cosa. Es un fallo salvo que el programa
  figure en ``utils/differential_known.json`` con el id de su entrada en
  ``c_errorstfix.md``;
- ``tiempo``: el motor pasó el límite de tiempo y el intérprete no.

Un programa que no compila (por ejemplo, una prueba negativa) o en el que
el propio intérprete se pasa de tiempo no tiene oráculo y se cuenta aparte.

Uso::

    python utils/differential.py                 # VM y web, todo el corpus
    python utils/differential.py --engines vm    # solo la VM
    python utils/differential.py --filter caza3  # solo las rutas que contienen 'caza3'
    python utils/differential.py --list          # además, el resultado de cada programa

Sale con 0 si no hay divergencias nuevas ni entradas conocidas que ya se
arreglaron, 1 si las hay, y 2 si un motor pedido no está disponible.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "test"))

from helpers import hir_binary  # noqa: E402

KNOWN = os.path.join(REPO, "utils", "differential_known.json")
ISSUES = os.path.join(REPO, "c_errorstfix.md")
COMPILER = os.path.join(REPO, "main.py")
INTERPRETER = os.path.join(REPO, "runtime", "interpreter", "main.py")
WEB = os.path.join(REPO, "web", "main.ts")
CORPUS_DIRS = ["test", "docs", "stdlib", "selfhost"]
ENV = {**os.environ, "PYTHONUTF8": "1"}
COMPILE_TIMEOUT = 120
RUN_TIMEOUT = 60

_CODE = re.compile(r"\b(RT\d{3}|EXC\d{3}|ICE\d{3}|WEB\d{3}|VM\d{3})\b")
# el rechazo de un motor parcial: los códigos VM0xx, cualquier WEBxxx (todos
# son de la política de contención del target web) y los dos mensajes
_PARTIAL = re.compile(r"\b(VM0\d\d|WEB\d{3})\b|no cubre|rechazó el programa")


@dataclass
class Run:
    out: list
    code: int
    errors: list
    timed_out: bool = False
    partial: bool = False


@dataclass
class Result:
    program: str
    status: str                      # "ok", "no compila", "sin oráculo"
    engines: dict = field(default_factory=dict)   # motor -> igual/parcial/distinto/tiempo
    detail: dict = field(default_factory=dict)    # motor -> texto corto del primer cambio


def program_output(stdout: str) -> list:
    """Lo que imprimió el PROGRAMA, sin lo que dicen el compilador o la VM."""
    return [line for line in stdout.splitlines()
            if not line.startswith(("frontend OK", "HIR ", "[exit]", "[vm] main() -> "))
            and not (line.lstrip().startswith("unidad '") and " -> " in line)]


def _run(cmd: list, cwd: str) -> Run:
    try:
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, encoding="utf-8",
                              errors="replace", env=ENV, timeout=RUN_TIMEOUT,
                              stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return Run([], -1, [], timed_out=True)
    both = proc.stdout + proc.stderr
    return Run(program_output(proc.stdout), proc.returncode,
               sorted(set(_CODE.findall(both))), partial=bool(_PARTIAL.search(both)))


def _first_difference(oracle: Run, other: Run) -> str:
    if other.out != oracle.out:
        # strict=False: las listas pueden tener largos distintos; eso se reporta abajo
        for i, (a, b) in enumerate(zip(oracle.out, other.out, strict=False)):
            if a != b:
                return f"línea {i + 1}: {a!r} != {b!r}"
        return f"{len(oracle.out)} líneas != {len(other.out)} líneas"
    if other.code != oracle.code:
        return f"código de salida {oracle.code} != {other.code}"
    return f"códigos {oracle.errors} != {other.errors}"


def corpus(filter_text: str | None) -> list:
    found = []
    for top in CORPUS_DIRS:
        for root, dirs, files in os.walk(os.path.join(REPO, top)):
            dirs[:] = [d for d in dirs if d not in ("__pycache__", "dumps", "log", "node_modules")]
            for name in files:
                if name.endswith(".srcx"):
                    rel = os.path.relpath(os.path.join(root, name), REPO).replace(os.sep, "/")
                    if not filter_text or filter_text in rel:
                        found.append(rel)
    return sorted(found)


def _engine_commands(engines: list) -> dict:
    commands = {}
    if "vm" in engines:
        vm = hir_binary()
        commands["vm"] = (lambda phir, vm=vm: [vm, phir, "--run"]) if vm else None
    if "web" in engines:
        node = shutil.which("node")
        commands["web"] = (lambda phir, node=node: [node, WEB, phir, "--run"]) if node else None
    return commands


def check_program(rel: str, commands: dict) -> Result:
    source = os.path.join(REPO, rel)
    with tempfile.TemporaryDirectory(prefix="suriax-diff-", ignore_cleanup_errors=True) as tmp:
        # los hermanos van también: un proyecto importa los archivos de su carpeta
        for name in os.listdir(os.path.dirname(source)):
            if name.endswith(".srcx"):
                shutil.copyfile(os.path.join(os.path.dirname(source), name), os.path.join(tmp, name))
        prog = os.path.join(tmp, os.path.basename(source))
        phir = os.path.splitext(prog)[0] + ".phir"
        try:
            subprocess.run([sys.executable, COMPILER, prog, "--emit-hir", phir], cwd=tmp,
                           capture_output=True, encoding="utf-8", errors="replace", env=ENV,
                           timeout=COMPILE_TIMEOUT, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            return Result(rel, "no compila")
        if not os.path.isfile(phir):
            return Result(rel, "no compila")
        oracle = _run([sys.executable, INTERPRETER, phir, "--exec"], tmp)
        if oracle.timed_out:
            return Result(rel, "sin oráculo")
        result = Result(rel, "ok")
        for engine, build in commands.items():
            other = _run(build(phir), tmp)
            if other.timed_out:
                result.engines[engine] = "tiempo"
            elif (other.out, other.code, other.errors) == (oracle.out, oracle.code, oracle.errors):
                result.engines[engine] = "igual"
            elif other.partial and not oracle.partial:
                result.engines[engine] = "parcial"
            else:
                result.engines[engine] = "distinto"
                result.detail[engine] = _first_difference(oracle, other)
        return result


def _issue_ids() -> set:
    with open(ISSUES, encoding="utf-8") as fh:
        text = fh.read()
    return set(re.findall(r"\[([A-Z0-9]+-\d+)\]", text)) | set(re.findall(r"^\| (UB-\d+) \|", text, re.M))


def load_known() -> dict:
    """``{programa: {motor: id o "nd: motivo"}}``. "nd" marca un programa que
    no es determinista (hora, azar, rutas), donde comparar no tiene sentido.

    Las entradas ``WIN-n`` son de Windows: en otro sistema la divergencia no
    existe, así que ahí no se cargan (si no, se darían por arregladas)."""
    if not os.path.isfile(KNOWN):
        return {}
    with open(KNOWN, encoding="utf-8") as fh:
        known: dict = json.load(fh)
    if sys.platform != "win32":
        known = {prog: {e: m for e, m in marks.items() if not m.startswith("WIN-")}
                 for prog, marks in known.items()}
        known = {prog: marks for prog, marks in known.items() if marks}
    return known


def main(argv: list) -> int:
    parser = argparse.ArgumentParser(description="Prueba diferencial del corpus entero.")
    parser.add_argument("--engines", default="vm,web")
    parser.add_argument("--filter")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    args = parser.parse_args(argv)

    engines = [e.strip() for e in args.engines.split(",") if e.strip()]
    commands = _engine_commands(engines)
    missing = [e for e, c in commands.items() if c is None]
    if missing:
        print(f"no se puede correr: falta {', '.join(missing)} "
              "(la VM se construye con CMake; el target web necesita node 22 o superior)")
        return 2

    known = load_known()
    ids = _issue_ids()
    problems = []
    for prog, per_engine in known.items():
        for engine, mark in per_engine.items():
            if not mark.startswith("nd:") and mark not in ids:
                problems.append(f"  {prog} ({engine}): el id {mark} no existe en c_errorstfix.md")

    programs = corpus(args.filter)
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(lambda p: check_program(p, commands), programs))

    table = {e: {"igual": 0, "parcial": 0, "distinto": 0, "tiempo": 0, "conocido": 0} for e in commands}
    skipped = {"no compila": 0, "sin oráculo": 0}
    seen_known = set()
    for r in results:
        if r.status != "ok":
            skipped[r.status] += 1
            continue
        for engine, verdict in r.engines.items():
            mark = known.get(r.program, {}).get(engine)
            if mark is not None:
                seen_known.add((r.program, engine))
                if mark.startswith("nd:"):
                    continue
                if verdict in ("distinto", "tiempo"):
                    table[engine]["conocido"] += 1
                    continue
                problems.append(f"  {r.program} ({engine}): figura como {mark} pero dio '{verdict}'; "
                                "quita la entrada de differential_known.json y revisa la de c_errorstfix.md")
            table[engine][verdict] += 1
            if verdict in ("distinto", "tiempo"):
                problems.append(f"  {r.program} ({engine}): {verdict}"
                                + (f" — {r.detail[engine]}" if engine in r.detail else ""))
        if args.list:
            print(f"{r.program}: " + ", ".join(f"{e} {v}" for e, v in r.engines.items()))
    if not args.filter:
        for prog, per_engine in known.items():
            for engine in per_engine:
                if engine in commands and (prog, engine) not in seen_known:
                    problems.append(f"  {prog} ({engine}): figura en differential_known.json "
                                    "pero no se comparó (¿no compila o no existe?)")

    print(f"{len(programs)} programas; no compilan {skipped['no compila']}, "
          f"sin oráculo {skipped['sin oráculo']}")
    for engine, counts in table.items():
        print(f"  {engine:4s} " + ", ".join(f"{k} {v}" for k, v in counts.items()))
    if problems:
        print("PROBLEMAS:")
        print("\n".join(problems))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
