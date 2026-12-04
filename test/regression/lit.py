"""Pruebas de regresión al estilo de lit/FileCheck: un ``.srcx`` con sus expectativas dentro.

Directivas, en comentarios ``//``:

    // RUN: interp vm web     motores donde se ejecuta (``interp`` si no se dice)
    // CHECK: texto           una línea de la salida que contiene ``texto``, después de la anterior
    // CHECK-NEXT: texto      la línea inmediatamente siguiente contiene ``texto``
    // CHECK-NOT: texto       ninguna línea entre la coincidencia anterior y la siguiente lo contiene
    // EXIT: n                código de salida del programa (0 si no se dice)
    codigo;   // ERROR: SEM011    el compilador da ese error EN esa línea (la prueba solo compila);
                              varios códigos separados por espacio si hay más de uno
    codigo;   // WARNING: SEM030  igual, para un aviso
    // XFAIL: VM-8            fallo conocido en todos los motores: el id de su entrada en c_errorstfix.md
    // XFAIL: vm=VM-8 web=WEB-6   fallo conocido solo en esos motores
    // REQUIRES: vm           se omite, diciéndolo, si falta la VM (o ``node`` para web)

Con algún ``ERROR`` o ``WARNING`` la prueba solo compila, y los errores (y
los avisos, si se anotó alguno) tienen que ser EXACTAMENTE los anotados: uno
de más o de menos es un fallo. Sin ``ERROR``, el programa tiene que compilar
sin errores.
"""

from __future__ import annotations

import contextlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field

from helpers import hir_binary, link_lib, omitir

_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_COMPILER = os.path.join(_REPO, "compiler", "main.py")
_INTERP = os.path.join(_REPO, "runtime", "interpreter", "main.py")
_WEB = os.path.join(_REPO, "web", "main.ts")
_ENV = {**os.environ, "PYTHONUTF8": "1"}
_ENGINES = ("interp", "vm", "web")
_DIRECTIVE = re.compile(r"//\s*(RUN|CHECK|CHECK-NEXT|CHECK-NOT|EXIT|ERROR|WARNING|XFAIL|REQUIRES):\s*(.*?)\s*$")


@dataclass
class Spec:
    path: str
    engines: list = field(default_factory=list)
    checks: list = field(default_factory=list)     # (tipo, texto)
    exit: int = 0
    errors: list = field(default_factory=list)     # (linea, codigo)
    warnings: list = field(default_factory=list)   # (linea, codigo)
    xfail: dict = field(default_factory=dict)      # motor ('*' = todos) -> id
    requires: list = field(default_factory=list)


def parse(path: str) -> Spec:
    """Lee las directivas de un ``.srcx``. Una directiva desconocida o mal
    escrita es un error: si se ignorara, la prueba dejaría de comprobar algo
    sin decirlo."""
    spec = Spec(path)
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().split("\n")
    for number, line in enumerate(lines, 1):
        m = _DIRECTIVE.search(line)
        if not m:
            if re.search(r"//\s*[A-Z][A-Z-]+:", line):
                raise ValueError(f"{path}:{number}: directiva desconocida: {line.strip()}")
            continue
        kind, value = m.groups()
        if kind == "RUN":
            for engine in value.split():
                if engine not in _ENGINES:
                    raise ValueError(f"{path}:{number}: motor desconocido '{engine}'")
                spec.engines.append(engine)
        elif kind in ("CHECK", "CHECK-NEXT", "CHECK-NOT"):
            spec.checks.append((kind, value))
        elif kind == "EXIT":
            spec.exit = int(value)
        elif kind in ("ERROR", "WARNING"):
            target = spec.errors if kind == "ERROR" else spec.warnings
            target.extend((number, code) for code in value.split())
        elif kind == "XFAIL":
            for token in value.split():
                engine, _, issue = token.rpartition("=")
                spec.xfail[engine or "*"] = issue
        elif kind == "REQUIRES":
            spec.requires.extend(value.split())
    if not spec.engines:
        spec.engines = ["interp"]
    if (spec.errors or spec.warnings) and spec.checks:
        raise ValueError(f"{path}: una prueba con ERROR o WARNING solo compila; no puede tener CHECK")
    return spec


def check_output(spec: Spec, stdout: str) -> None:
    """FileCheck, lo justo: CHECK en orden, CHECK-NEXT en la línea siguiente,
    CHECK-NOT en el tramo hasta la siguiente coincidencia."""
    lines = stdout.splitlines()
    pos = 0
    pending_not: list = []
    last = -1
    for kind, text in spec.checks:
        if kind == "CHECK-NOT":
            pending_not.append(text)
            continue
        if kind == "CHECK-NEXT":
            idx = last + 1
            assert idx < len(lines) and text in lines[idx], (
                f"CHECK-NEXT: {text!r} no está en la línea {idx + 1}", lines[max(0, idx - 2):idx + 2])
        else:
            idx = next((i for i in range(pos, len(lines)) if text in lines[i]), None)
            assert idx is not None, (f"CHECK: {text!r} no aparece después de la línea {pos}",
                                     lines[pos:pos + 8])
        for bad in pending_not:
            hit = [l for l in lines[pos:idx] if bad in l]
            assert not hit, (f"CHECK-NOT: {bad!r} aparece", hit)
        pending_not = []
        pos = last = idx
        pos = idx + 1
    for bad in pending_not:
        hit = [l for l in lines[pos:] if bad in l]
        assert not hit, (f"CHECK-NOT: {bad!r} aparece", hit)


def _program_output(stdout: str) -> str:
    return "\n".join(l for l in stdout.splitlines()
                     if not l.startswith(("frontend OK", "HIR ", "[exit]", "[vm] main() -> "))
                     and not (l.lstrip().startswith("unidad '") and " -> " in l))


def _diagnostics(path: str, warnings: bool) -> list:
    """``[(linea, codigo)]`` de los errores (o de los avisos) que da la V0 al compilar ``path``."""
    sys.path[:0] = [p for p in (_REPO, os.path.dirname(_COMPILER)) if p not in sys.path]
    from compiler.driver.inspect import emit_diagnostics
    with contextlib.redirect_stdout(io.StringIO()):
        datos = emit_diagnostics(path)
    quiere = ("warning",) if warnings else None
    return sorted((d["line"], d["code"]) for d in datos["diagnostics"]
                  if (d.get("severity") in quiere if quiere
                      else d.get("severity") not in ("warning", "note", "info")))


def run(spec: Spec, engine: str) -> None:
    for req in spec.requires:
        if req == "vm" and hir_binary() is None:
            omitir("suriax-hir no está construido")
        if req == "node" and shutil.which("node") is None:
            omitir("node no está en el PATH")
    with tempfile.TemporaryDirectory(prefix="suriax-lit-") as tmp:
        source = os.path.join(tmp, os.path.basename(spec.path))
        shutil.copyfile(spec.path, source)
        link_lib(tmp)
        if spec.errors or spec.warnings:
            got = _diagnostics(source, warnings=False)
            assert got == sorted(spec.errors), (
                "errores distintos de los anotados", "esperados:", sorted(spec.errors), "obtenidos:", got)
            if spec.warnings:
                got = _diagnostics(source, warnings=True)
                assert got == sorted(spec.warnings), (
                    "avisos distintos de los anotados", "esperados:", sorted(spec.warnings),
                    "obtenidos:", got)
            return
        phir = os.path.join(tmp, "prog.phir")
        emit = subprocess.run([sys.executable, _COMPILER, source, "--emit-hir", phir], cwd=tmp,
                              capture_output=True, encoding="utf-8", errors="replace", env=_ENV,
                              timeout=300)
        assert os.path.isfile(phir), ("no compila", emit.stdout[-800:], emit.stderr[-800:])
        if engine == "interp":
            cmd = [sys.executable, _INTERP, phir, "--exec"]
        elif engine == "vm":
            vm = hir_binary()
            if vm is None:
                omitir("suriax-hir no está construido")
            cmd = [vm, phir, "--run"]
        else:
            node = shutil.which("node")
            if node is None:
                omitir("node no está en el PATH")
            cmd = [node, _WEB, phir, "--run"]
        proc = subprocess.run(cmd, cwd=tmp, capture_output=True, encoding="utf-8",
                              errors="replace", env=_ENV, timeout=600)
    assert proc.returncode == spec.exit, (f"{engine}: código de salida", spec.exit, proc.returncode,
                                          proc.stderr[-600:])
    check_output(spec, _program_output(proc.stdout))
