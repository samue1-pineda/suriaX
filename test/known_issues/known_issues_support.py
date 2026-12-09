"""Lo que comparten las pruebas de fallos conocidos.

Cada prueba de esta categoría reproduce UNA entrada abierta de
``c_errorstfix.md`` con el programa mínimo de ``programs/`` y afirma lo
CORRECTO, marcada con ``@known_issue(id, motivo)``: el runner la cuenta como
fallo conocido mientras el error siga, y falla la corrida el día que pase
con la marca puesta (ver ``test/helpers.py::known_issue``).

Lo correcto, aquí, es el oráculo del proyecto: el INTÉRPRETE. Una entrada de
la VM o del target web se prueba comparando con él el mismo ``.phir``,
ejecutado directo en el motor. No se usa ``--run compiler``: cuando la VM
rechaza un programa, cae al intérprete con un aviso, y la comparación
pasaría sin probar nada.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile

from helpers import hir_binary, link_lib, omitir

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_COMPILER = os.path.join(_REPO, "main.py")
_INTERP = os.path.join(_REPO, "runtime", "interpreter", "main.py")
_WEB = os.path.join(_REPO, "web", "main.ts")
PROGRAMS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "programs")
_ENV = {**os.environ, "PYTHONUTF8": "1"}
_CODIGO = re.compile(r"\b(RT\d{3}|EXC\d{3}|ICE\d{3}|WEB\d{3}|VM\d{3})\b")


def _salida(stdout: str) -> list:
    """Lo que imprimió el PROGRAMA, sin lo que dicen el compilador o la VM."""
    return [l for l in stdout.splitlines()
            if not l.startswith(("frontend OK", "HIR ", "[exit]", "[vm] main() -> "))
            and not (l.lstrip().startswith("unidad '") and " -> " in l)]


def _emitir(nombre: str, tmp: str) -> tuple:
    """Copia ``programs/<nombre>.srcx`` a ``tmp`` con la librería e intenta
    compilarlo a ``.phir``. Devuelve ``(ruta del .phir, proceso)``; el
    ``.phir`` no existe si no compiló."""
    fuente = os.path.join(PROGRAMS, nombre + ".srcx")
    assert os.path.isfile(fuente), f"no existe el programa {fuente}"
    destino = os.path.join(tmp, "prog.srcx")
    shutil.copyfile(fuente, destino)
    link_lib(tmp)
    phir = os.path.join(tmp, "prog.phir")
    emit = subprocess.run([sys.executable, _COMPILER, destino, "--emit-hir", phir],
                          cwd=tmp, capture_output=True, encoding="utf-8",
                          errors="replace", env=_ENV, timeout=300)
    return phir, emit


def _compilar(nombre: str, tmp: str) -> str:
    """Compila ``programs/<nombre>.srcx`` a ``.phir`` (las unidades de
    librería quedan al lado); que no compile es un error de la prueba."""
    phir, emit = _emitir(nombre, tmp)
    if not os.path.isfile(phir):
        # que no compile NO es el fallo conocido (la entrada es de un motor):
        # es otro error, y se reporta como tal
        raise RuntimeError(f"el programa '{nombre}' no compila: "
                           f"{emit.stdout[-600:]}{emit.stderr[-600:]}")
    return phir


def _interprete(phir: str, tmp: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, _INTERP, phir, "--exec"], cwd=tmp,
                          capture_output=True, encoding="utf-8", errors="replace",
                          env=_ENV, timeout=600)


def _iguales(motor: str, oraculo, otro) -> None:
    """El motor da lo mismo que el intérprete: salida, código de salida y
    códigos de error."""
    assert _salida(otro.stdout) == _salida(oraculo.stdout), (
        f"{motor}: otra salida", _salida(oraculo.stdout)[-6:],
        _salida(otro.stdout)[-6:], otro.stderr[-400:])
    assert otro.returncode == oraculo.returncode, (
        f"{motor}: otro código de salida", oraculo.returncode, otro.returncode,
        otro.stderr[-400:])
    assert sorted(set(_CODIGO.findall(otro.stderr + otro.stdout))) == \
        sorted(set(_CODIGO.findall(oraculo.stderr + oraculo.stdout))), (
        f"{motor}: otros códigos de error", oraculo.stderr[-300:], otro.stderr[-300:])


def vm_matches_interpreter(nombre: str) -> None:
    """``programs/<nombre>.srcx`` en la VM da lo mismo que en el intérprete."""
    vm = hir_binary()
    if vm is None:
        omitir("suriax-hir no está construido "
               "(cmake -S . -B build && cmake --build build --target suriax-hir)")
    with tempfile.TemporaryDirectory(prefix="suriax-known-") as tmp:
        phir = _compilar(nombre, tmp)
        oraculo = _interprete(phir, tmp)
        maquina = subprocess.run([vm, phir, "--run"], cwd=tmp, capture_output=True,
                                 encoding="utf-8", errors="replace", timeout=600)
    assert "no cubre" not in maquina.stderr + maquina.stdout, (
        "la VM no cubre el programa", maquina.stderr[-600:] or maquina.stdout[-600:])
    _iguales("la VM", oraculo, maquina)


def web_matches_interpreter(nombre: str) -> None:
    """``programs/<nombre>.srcx`` en el target web da lo mismo que en el
    intérprete."""
    node = shutil.which("node")
    if node is None:
        omitir("node no está en el PATH: el target web corre con node 22 o superior")
    with tempfile.TemporaryDirectory(prefix="suriax-known-") as tmp:
        phir = _compilar(nombre, tmp)
        oraculo = _interprete(phir, tmp)
        web = subprocess.run([node, _WEB, phir, "--run"], cwd=tmp, capture_output=True,
                             encoding="utf-8", errors="replace", timeout=600)
    _iguales("el target web", oraculo, web)


def rejected_at_compile(nombre: str, codigo: str | None = None) -> None:
    """``programs/<nombre>.srcx`` no compila, con ``codigo`` si se da. Un
    ICE no cuenta como rechazo: es un fallo del compilador, no la regla."""
    with tempfile.TemporaryDirectory(prefix="suriax-known-") as tmp:
        phir, emit = _emitir(nombre, tmp)
        compilo = os.path.isfile(phir)
    texto = emit.stdout + emit.stderr
    assert not compilo, ("compiló, y la norma lo rechaza", texto[-400:])
    assert "ICE" not in texto, ("se rechazó con un error interno, no con la regla", texto[-600:])
    if codigo is not None:
        assert codigo in texto, (f"se rechazó, pero sin {codigo}", texto[-600:])


def interpreter_gives(nombre: str, salida: list, codigo_salida: int) -> None:
    """``programs/<nombre>.srcx`` en el intérprete imprime ``salida`` y
    termina con ``codigo_salida``: lo que dice la norma decidida."""
    with tempfile.TemporaryDirectory(prefix="suriax-known-") as tmp:
        phir = _compilar(nombre, tmp)
        corrida = _interprete(phir, tmp)
    assert _salida(corrida.stdout) == salida, (
        "otra salida", salida, _salida(corrida.stdout)[-6:], corrida.stderr[-400:])
    assert corrida.returncode == codigo_salida, (
        "otro código de salida", codigo_salida, corrida.returncode, corrida.stderr[-400:])


def generate(modulo_globals: dict, casos, comprobar) -> None:
    """Una función ``test_<programa>`` por caso ``(id, programa, motivo)``,
    cada una con su marca de fallo conocido."""
    from helpers import known_issue
    for issue_id, programa, motivo in casos:
        def prueba(programa=programa):
            comprobar(programa)
        nombre = "test_" + re.sub(r"\W", "_", programa)
        prueba.__name__ = nombre
        prueba.__doc__ = f"{issue_id}: {motivo}"
        modulo_globals[nombre] = known_issue(issue_id, motivo)(prueba)
