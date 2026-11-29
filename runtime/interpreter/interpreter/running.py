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
    """Ejecuta la imagen. Los errores de runtime (``RTxxx``) se reportan a
    stderr con su posición y devuelven exit code 70 (EX_SOFTWARE).

    ``events``: lista donde ACUMULAR la traza en vez de imprimirla (la usa
    ``--debug`` para volcarla al reporte); ``None`` = traza a consola."""
    import sys

    # recicla el backend de memoria (nativo o Python) al empezar cada run: los
    # handles son monotonicos DENTRO de un run; entre runs del mismo proceso se
    # reinician para no acumular celdas de ejecuciones previas.
    from ..memory import native
    if native.AVAILABLE:
        native.reset()

    interp_cfg = ((config or {}).get("interpreter") or {})
    entry_name = interp_cfg.get("entry", "main")
    # 'sistema.argumento(i)': el 0 es el archivo que se ejecuta (como argv[0])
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
    # ¿ya se estan destruyendo las globales? Si el error sale DE ahi, no se
    # vuelve a intentar: el destructor que fallo correria otra vez.
    destroying = False
    try:
        # 1-2. globales + nivel de modulo: libs primero, main al final
        for unit in every:
            unit.globals_frame = _build_globals(unit)
        for unit in every:
            _run_module_level(unit, evaluator)

        # 3. entrada. Dos modos, sin ambigüedad:
        #   - MODO SCRIPT: no hay 'main' y nadie pidió otra entrada -> las
        #     sentencias de nivel de módulo que acaban de correr (paso 2) SON
        #     el programa; termina 0. Es lo que hace 'ejecutable' a un .srcx
        #     estilo guion (sin 'fn main'), como test_.srcx.
        #   - ENTRADA EXPLÍCITA AUSENTE: si se pidió una entrada concreta
        #     ('--entry fn' o 'interpreter.entry' != 'main') y no existe, es un
        #     error real (RT009): el usuario nombró algo que no está.
        entry = image.main.functions.get(entry_name)
        if entry is None:
            if entry_name == "main":
                # script: el nivel de módulo fue el programa, y al terminar
                # mueren sus globales como al volver de 'main'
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
        # 'main' volvio: terminacion NORMAL. Los globales mueren aqui, despues
        # de los locales de 'main' y antes de entregar el codigo de salida (un
        # destructor que falla lo convierte en un 70).
        destroying = True
        _destroy_globals(every, evaluator)
    except (Thrown, SuriaXRuntimeError) as fallo:
        # un 'throw' que escapó de todo 'try/catch', una excepción EXCxxx que
        # nadie atrapó o un RT. El error se dice PRIMERO: lo que escriban
        # después los destructores no puede taparlo.
        print(_describe_uncaught(fallo, evaluator), file=sys.stderr)
        if not destroying:
            # los locales ya murieron al desenrollar; mueren también las
            # globales, sea cual sea el error (ver '_destroy_globals')
            try:
                _destroy_globals(every, evaluator)
            except (Thrown, SuriaXRuntimeError) as otro:
                print(f"además, al destruir los globales: "
                      f"{_describe_uncaught(otro, evaluator)}", file=sys.stderr)
        return 70

    # 4. exit code
    return result if isinstance(result, int) and not isinstance(result, bool) else 0
