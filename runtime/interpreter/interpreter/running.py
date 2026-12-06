"""Ejecutar un programa: run()."""

from __future__ import annotations

from typing import Optional
from ..errors import MissingEntryError, SuriaXRuntimeError
from ..evaluator import Evaluator, Thrown
from ..loader import Image
from .module_level import _build_globals, _destroy_globals, _run_module_level
from .uncaught import _describe_uncaught


def run(image: Image, config: Optional[dict] = None,
        events: Optional[list] = None, depurador=None) -> int:
    """Ejecuta la imagen y devuelve el código de salida: el ``int`` de la entrada, 0, o 70 (EX_SOFTWARE) si hubo un error sin atrapar.

    Sin función ``main`` (y sin otra entrada pedida) el nivel de módulo es el
    programa. ``events``: lista donde acumular la traza en vez de imprimirla.
    """
    import sys

    from ..memory import native
    if native.AVAILABLE:
        native.reset()

    interp_cfg = ((config or {}).get("interpreter") or {})
    entry_name = interp_cfg.get("entry", "main")
    # el argumento 0 es el archivo que se ejecuta, como argv[0]
    from .. import intrinsics
    intrinsics.fijar_argumentos(interp_cfg.get("argumentos") or [image.main.path])
    evaluator = Evaluator(
        image,
        trace=bool(interp_cfg.get("trace_memory", False)),
        trace_exec=bool(interp_cfg.get("trace_exec", False)),
        max_steps=int(interp_cfg.get("max_steps", 0) or 0),
        events=events,
        depurador=depurador,
    )

    every = [*image.units.values(), image.main]
    # si el error sale de destruir los globales no se vuelve a intentar: el
    # destructor que falló correría otra vez
    destroying = False
    try:
        for unit in every:
            unit.globals_frame = _build_globals(unit)
        for unit in every:
            _run_module_level(unit, evaluator)

        entry = image.main.functions.get(entry_name)
        if entry is None:
            if entry_name == "main":
                # modo guion: el nivel de módulo fue el programa
                destroying = True
                _destroy_globals(every, evaluator)
                return 0
            available = ", ".join(sorted(image.main.functions)) or "(ninguna)"
            raise MissingEntryError(
                f"la función de entrada '{entry_name}' no existe en el módulo "
                f"principal (funciones: {available}); ajusta "
                "'interpreter.entry' en .suriaX_config.yaml o usa --entry"
            )
        result = evaluator.call_function(image.main, entry, [])
        # antes de entregar el código: un destructor que falla lo vuelve 70
        destroying = True
        _destroy_globals(every, evaluator)
    except (Thrown, SuriaXRuntimeError) as fallo:
        # el error se escribe primero: lo que digan los destructores después
        # no puede taparlo
        print(_describe_uncaught(fallo, evaluator), file=sys.stderr)
        if not destroying:
            try:
                _destroy_globals(every, evaluator)
            except (Thrown, SuriaXRuntimeError) as otro:
                print(f"además, al destruir los globales: "
                      f"{_describe_uncaught(otro, evaluator)}", file=sys.stderr)
        return 70

    return result if isinstance(result, int) and not isinstance(result, bool) else 0
