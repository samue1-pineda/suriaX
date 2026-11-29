"""Ejecutar las pruebas (test fn): run_tests() y el fallo de cada una."""

from __future__ import annotations

from typing import Optional
from ..enviroment.environment import Frame
from ..errors import SuriaXRuntimeError
from ..evaluator import Evaluator, ExpectFallido, Thrown
from ..loader import Image
from ..values import format_value
from .module_level import _build_globals, _destroy_globals, _run_module_level


def run_tests(image: Image, config: Optional[dict] = None,
              depurador=None) -> int:
    """Ejecuta los bloques ``test "..." { }`` del módulo PRINCIPAL.

    Cada prueba corre AISLADA: con sus globales RECIÉN iniciadas (las de
    todas las unidades: se vuelve a correr el nivel de módulo) y destruidas
    al terminarla. Así el resultado de una prueba no depende de cuáles
    corrieron antes (decisión del mantenedor); antes se compartían, y una
    prueba que cambiaba una global hacía fallar a la siguiente.

    Un ``throw`` no capturado, un ``expect`` que no se cumple o un error de
    ejecución la marca como FALLIDA (no aborta la corrida: sigue con las
    demás); también un fallo al iniciar o al destruir sus globales. Aciertos
    y fallos salen por el MISMO canal (la salida estándar), en el orden en que
    corren: antes los fallos iban a la de error y en una tubería se
    desordenaban. Devuelve 0 si todas pasan, 1 si alguna falla — el contrato
    del runner de pruebas (``test/main.py``)."""
    import sys

    from ..memory import native
    if native.AVAILABLE:
        native.reset()      # como 'run': las celdas de ESTA corrida

    interp_cfg = ((config or {}).get("interpreter") or {})
    evaluator = Evaluator(
        image,
        trace=bool(interp_cfg.get("trace_memory", False)),
        trace_exec=bool(interp_cfg.get("trace_exec", False)),
        max_steps=int(interp_cfg.get("max_steps", 0) or 0),
        depurador=depurador,
    )
    every = [*image.units.values(), image.main]

    tests = image.main.tests
    passed = 0
    failed = 0
    if not tests:
        print("no hay bloques 'test' en el módulo principal")
    for test in tests:
        detalle = _run_isolated_test(evaluator, every, test)
        if detalle is None:
            print(f"  PASS  {test.name}")
            passed += 1
        else:
            print(f"  FAIL  {test.name}  ({detalle})")
            failed += 1
        # lo que la prueba escribió por la salida de error (un 'stdp.eprint')
        # no puede adelantarse a su resultado en una consola
        sys.stdout.flush()

    if tests:
        print(f"\ntests: {passed} pasaron, {failed} fallaron")
    return 1 if failed else 0


def _run_isolated_test(evaluator: Evaluator, units: list, test) -> Optional[str]:
    """Corre UNA prueba con globales propias: ``None`` si pasó, o por qué
    falló.

    1. globales nuevas en cada unidad y su nivel de módulo, como al empezar
       un programa (librerías primero);
    2. la prueba y sus cláusulas (``_run_test_case``);
    3. sus globales mueren al terminar, en orden inverso, con la regla de
       ``run``: pase o falle, y falle como falle (``expect``, ``throw``,
       ``EXCxxx`` o un ``RT``).
    """
    for unit in units:
        unit.globals_frame = _build_globals(unit)
    detalle = None
    try:
        for unit in units:
            _run_module_level(unit, evaluator)
    except (Thrown, SuriaXRuntimeError) as fallo:
        detalle = f"al iniciar los globales: {_describe_failure(fallo, evaluator)}"
    else:
        # el programa principal es la ultima unidad (se inicia al final)
        detalle = _run_test_case(evaluator, test, units[-1].globals_frame)
    try:
        _destroy_globals(units, evaluator)
    except (Thrown, SuriaXRuntimeError) as fallo:
        previo = f"{detalle}; además falló" if detalle else "falló"
        detalle = (f"{previo} al destruir sus globales: "
                   f"{_describe_failure(fallo, evaluator)}")
    return detalle


def _run_test_case(evaluator: Evaluator, test, globales: Frame) -> Optional[str]:
    """Corre UNA prueba: ``None`` si pasó, o por qué falló.

    Falla con un ``expect`` que no se cumple, un ``throw`` que nadie atrapa o
    un error de ejecucion. ``errfinally`` corre solo si fallo; ``finally``,
    siempre y despues. Cada clausula corre en su propio ambito sobre los
    globales (no ve los locales del cuerpo, que ya murieron). Si una clausula
    falla a su vez, la prueba falla y se dice cual fue."""
    fallo = _failure_of(evaluator, test.body, globales)
    detalle = _describe_failure(fallo, evaluator) if fallo is not None else None
    if fallo is not None and test.HasField("errfinally"):
        en_clausula = _failure_of(evaluator, test.errfinally, globales)
        if en_clausula is not None:
            detalle += ("; ademas fallo su 'errfinally': "
                        f"{_describe_failure(en_clausula, evaluator)}")
    if test.HasField("finally_block"):
        en_clausula = _failure_of(evaluator, test.finally_block, globales)
        if en_clausula is not None:
            previo = f"{detalle}; ademas fallo" if detalle else "fallo"
            detalle = (f"{previo} su 'finally': "
                       f"{_describe_failure(en_clausula, evaluator)}")
    return detalle


def _failure_of(evaluator: Evaluator, bloque, globales: Frame):
    """Ejecuta ``bloque``; ``None`` si termino bien, o el fallo que lo cortó
    (``ExpectFallido``, ``Thrown`` o un error de ejecución)."""
    try:
        evaluator._exec_block(bloque, Frame(parent=globales))
    except (ExpectFallido, Thrown, SuriaXRuntimeError) as exc:
        return exc
    return None


def _describe_failure(fallo, evaluator: Evaluator) -> str:
    """El porqué de una prueba fallida, en una línea."""
    if isinstance(fallo, ExpectFallido):
        return fallo.mensaje()
    if isinstance(fallo, Thrown):
        archivo = evaluator.unit_file(fallo.unit)
        donde = f"{archivo}:" if archivo else ""
        return (f"throw {format_value(fallo.value)} sin atrapar  "
                f"[{donde}{fallo.ln}:{fallo.col}]")
    return str(fallo)
