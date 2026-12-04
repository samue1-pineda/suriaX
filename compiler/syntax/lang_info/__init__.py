"""Especificación del lenguaje en datos, para herramientas externas (LSP,
extensión de VS Code, resaltadores).

**Fuente única de verdad**: se construye de las MISMAS tablas que usa el
compilador — ``t_types.KEYWORDS``/``DIRECTIVES``/``TokenType``,
``semantic/hooks.HOOK_SPECS`` y la jerarquía de ``error_handler``. Así la
extensión deja de mantener a mano su vocabulario y NUNCA se desincroniza: un
keyword nuevo aparece aquí sin tocar nada externo (ver
``extension_v0.0.3.md`` §4, el paso 1 del LSP).

No participa de ningún camino caliente del compilador: se materializa solo
cuando ``compiler/main.py --emit-lang-info`` lo pide.
"""

# Este paquete reemplaza al modulo lang_info.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .version import LANG_INFO_VERSION, _compiler_version
from .vocabulary import _CATEGORY_TOKENS, _build_symbols, _SYMBOLS, _keyword_category, _token_categories
from .catalog import _error_catalog
from .syntax import NUMBER_REGEX, _syntax, SNIPPETS
from .facts import _pipeline_stages, _severities, _hook_names
from .builder import build_language_info

__all__ = ["build_language_info", "LANG_INFO_VERSION"]
