"""Las etapas de una compilación, una responsabilidad por archivo.

Cada archivo es un mixin de :class:`~compiler.driver.pipeline.compilation.Compilation`
y trabaja sobre su estado (``self.config``, ``self.tokens``, ``self.table``...):

==============  ==========================================================
``setup``       configuración, extensiones (HTIMS), plan de salidas, log,
                dependencias
``source``      lectura UTF-8, léxico, volcado de tokens, ``#test``
``frontend``    AST -> AST-tipado -> Semántica; métricas, notas, diagnósticos
``dumps``       volcados opcionales: AST-tipado (JSON) y símbolos (Mermaid)
``hir``         ``.phir`` del programa, sus vistas y las unidades ``.libsrx``
==============  ==========================================================

Si un volcado sale mal, el archivo es ``dumps``; si el ``.phir`` de una
librería no aparece, ``hir`` (y ``library_units`` un nivel arriba).
"""

from .dumps import DumpStages
from .frontend import FrontendStages
from .hir import HirStages
from .setup import SetupStages
from .source import SourceStages

__all__ = ["DumpStages", "FrontendStages", "HirStages", "SetupStages",
           "SourceStages"]
