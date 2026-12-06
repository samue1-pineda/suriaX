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
    """Ejecuta los bloques ``test "..." { }`` del módulo principal; 0 si todas pasan, 1 si alguna falla.

    Cada prueba corre aislada, con globales recién iniciadas y destruidas al
    terminar. Aciertos y fallos salen por la salida estándar, en orden.
    """
    import sys

    from ..memory import native
    if native.AVAILABLE:
        native.reset()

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
        # lo que la prueba escribió por stderr no puede adelantarse a su resultado
        sys.stdout.flush()

    if tests:
        print(f"\ntests: {passed} pasaron, {failed} fallaron")
    return 1 if failed else 0


def _run_isolated_test(evaluator: Evaluator, units: list, test) -> Optional[str]:
    """Corre una prueba con globales propias: ``None`` si pasó, o por qué falló."""
    for unit in units:
        unit.globals_frame = _build_globals(unit)
    detalle = None
    try:
        for unit in units:
            _run_module_level(unit, evaluator)
    except (Thrown, SuriaXRuntimeError) as fallo:
        detalle = f"al iniciar los globales: {_describe_failure(fallo, evaluator)}"
    else:
        # el programa principal es la última unidad
        detalle = _run_test_case(evaluator, test, units[-1].globals_frame)
    try:
        _destroy_globals(units, evaluator)
    except (Thrown, SuriaXRuntimeError) as fallo:
        previo = f"{detalle}; además falló" if detalle else "falló"
        detalle = (f"{previo} al destruir sus globales: "
                   f"{_describe_failure(fallo, evaluator)}")
    return detalle


def _run_test_case(evaluator: Evaluator, test, globales: Frame) -> Optional[str]:
    """Corre el cuerpo y sus cláusulas: ``None`` si pasó, o por qué falló.

    ``errfinally`` corre solo si falló; ``finally``, siempre y después. Cada
    cláusula corre en su propio ámbito sobre los globales.
    """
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
    """Ejecuta ``bloque``: ``None`` si terminó bien, o el fallo que lo cortó."""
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
