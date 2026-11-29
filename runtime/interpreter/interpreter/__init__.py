"""ORQUESTADOR del intérprete: monta la imagen y ejecuta la entrada (secc. 4).

``run(image, config)``:

 1. construye el frame GLOBAL de cada unidad (funciones, enums e items,
    metatipos) — libs primero, main al final;
 2. ejecuta los statements de nivel de módulo de cada unidad en orden de
    declaración (bindings de imports, variables globales);
 3. localiza la función de entrada (``interpreter.entry`` del yaml,
    ``main`` por defecto) en el módulo principal y la llama;
 4. devuelve el exit code (retorno ``int`` de la entrada, o 0).

Flujo unidireccional ``loader -> interpreter -> evaluator``: este módulo no
conoce la CLI ni ``config/`` (recibe el dict ya cargado).
"""

# Este paquete reemplaza al modulo interpreter.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .module_level import _SK_STRUCT, _build_globals, _run_module_level, _execute_module_items, _destroy_globals
from .uncaught import _program_exception_classes, _as_program_exception, _describe_uncaught
from .running import run
from .testing import run_tests, _run_isolated_test, _run_test_case, _failure_of, _describe_failure

__all__ = ["run", "run_tests"]
