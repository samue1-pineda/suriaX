"""Escaneo ESTÁTICO de las declaraciones de hooks en Python (``calls_dir``).

El usuario declara sus hooks en Python::

    from htims import hook

    PROJECT = "MiJuego"

    @hook("__gravity__", owner="Body",
          params=["Body ptr mutable", "float"], returns="void",
          logic="gravity_cpp")
    def gravity(body, dt):
        ...

y este módulo los extrae **sin importar ni ejecutar el archivo**: lo lee con
``ast.parse`` y mira la forma del decorador. Es la diferencia entre leer una
declaración y correr código arbitrario del proyecto en tiempo de compilación
— compilar un ``.srcx`` jamás debe ejecutar el ``.py`` de nadie.

Corolario del escaneo estático: **todo argumento del decorador tiene que ser
un literal**. ``owner=NOMBRE_CALCULADO`` no es declarable (EXT025); no es una
limitación del parser, es la condición para no ejecutar nada.

La firma se escribe en tipos del LENGUAJE (``"Body ptr mutable"``, no un tipo
de Python) porque su destinatario es la Semántica de suriaX: es la misma
firma que tendrá que validar contra el ``hook fn __gravity__(...)`` escrito
en ``.srcx``. Aquí solo se comprueba que esté PRESENTE y sea una cadena; el
parseo del tipo pertenece al frontend, que es quien tiene la gramática.
"""

# Este paquete reemplaza al modulo declarations.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .vocabulary import _PURE, _EXTENDS, _DECORATORS, _PROJECT_CONST, _ARGS, _ARGS_CXX, RESERVED_HOOKS
from .hook_decl import HookDecl
from .literals import _literal_str, _literal_str_list, _literal_bool
from .decorators import _decorator_name, _valid_hook_name, _scan_decorator
from .scanning import scan_file, scan_files

__all__ = ["RESERVED_HOOKS", "HookDecl", "scan_file", "scan_files"]
