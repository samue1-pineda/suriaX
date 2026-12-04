"""El comando ``suri``: el compilador desde la terminal, sin rutas.

Es un envoltorio: las banderas salen de ``compiler/suriax_cli/args.py`` y aquí
no se declara ninguna.
"""

from .command import main

__all__ = ["main"]
