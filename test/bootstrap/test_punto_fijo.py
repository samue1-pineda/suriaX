"""El punto fijo: la V1 se compila a sí misma y da lo mismo.

Etapas: la V0 compila la V1 (A); A, en la VM, compila el mismo fuente (B, y
``B == A``); B compila otra vez (C, y ``C == B``). Cada etapa compara todas
las unidades. Límite por etapa: ``SURIAX_LIMITE_ETAPA`` (segundos, 600 por
defecto). Con una VM de sanitizador se omite.
"""

from __future__ import annotations

import os
import re
import sys

_AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _AQUI)

sys.path.insert(0, os.path.dirname(_AQUI))

from helpers import omitir, vm_sanitizada  # noqa: E402
from test_bootstrap_v1 import _STDLIB, _correr, _igual, _v1  # noqa: E402

#: el límite de cada etapa, en segundos
_LIMITE = float(os.environ.get("SURIAX_LIMITE_ETAPA", "600"))


def _etapa(vm: str, compilador: str, salida: str, cwd: str) -> str:
    """Corre el compilador ``compilador`` (un .phir) sobre ``main.srcx`` y deja
    sus unidades en la carpeta ``salida``. Devuelve el informe de memoria."""
    os.makedirs(os.path.join(cwd, salida), exist_ok=True)
    hecho = _correr([vm, compilador, "--run", "--quiet", "--pasos", "0", "--memoria",
                     "--", "main.srcx", os.path.join(salida, "main.srcx.phir"),
                     "--stdlib", _STDLIB], cwd, _LIMITE)
    assert hecho.returncode == 0, (
        f"'{compilador}' no se compila a sí mismo:\n{hecho.stdout[-2000:]}{hecho.stderr[-2000:]}")
    return hecho.stderr


def _iguales(antes: str, despues: str, cwd: str, vm: str) -> None:
    unidades = sorted(os.listdir(os.path.join(cwd, antes)))
    otras = sorted(os.listdir(os.path.join(cwd, despues)))
    assert unidades == otras, f"otras unidades.\n  {antes}: {unidades}\n  {despues}: {otras}"
    for unidad in unidades:
        _igual(unidad, os.path.join(antes, unidad), os.path.join(despues, unidad), vm, cwd)


def test_la_v1_compilada_por_si_misma_da_lo_mismo():
    tmp, vm = _v1()                     # etapa 1: 'dumps/' es A (la V0)
    if vm_sanitizada(vm):
        omitir(f"'{vm}' es la VM de un sanitizador: el punto fijo tarda unas 2 h "
               "por etapa (ASan en Debug). Se corre a mano en cada hito, con "
               "SURIAX_LIMITE_ETAPA alto")
    informe = _etapa(vm, os.path.join("dumps", "main.srcx.phir"), "etapa2", tmp)
    _iguales("dumps", "etapa2", tmp, vm)                 # B == A
    # sin fugas: todo objeto y toda cadena que crea la V1 se libera
    vivos = re.search(r"objetos creados \d+, liberados \d+, vivos al terminar (\d+)", informe)
    assert vivos is not None and vivos.group(1) == "0", informe[-600:]
    _etapa(vm, os.path.join("etapa2", "main.srcx.phir"), "etapa3", tmp)
    _iguales("etapa2", "etapa3", tmp, vm)                # C == B: el punto fijo
