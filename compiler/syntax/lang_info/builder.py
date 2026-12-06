"""build_language_info(): el documento completo que consumen el editor y la documentación."""

from __future__ import annotations

from compiler.syntax.t_types import DIRECTIVES, KEYWORDS, TokenType
from typing import Dict, List
from .catalog import _error_catalog
from .facts import _hook_names, _pipeline_stages, _severities
from .syntax import SNIPPETS, _syntax
from .version import LANG_INFO_VERSION, _compiler_version
from .vocabulary import _CATEGORY_TOKENS, _SYMBOLS, _keyword_category, _token_categories


def build_language_info() -> dict:
    """Especificación completa del lenguaje, serializable a JSON."""
    keywords: Dict[str, dict] = {}
    categories: Dict[str, List[str]] = {name: [] for name in _CATEGORY_TOKENS}
    for lexeme, token in KEYWORDS.items():
        category = _keyword_category(token)
        keywords[lexeme] = {"token": token.name, "category": category}
        categories.setdefault(category, []).append(lexeme)
    for names in categories.values():
        names.sort()

    return {
        "lang_info_version": LANG_INFO_VERSION,
        "compiler_version": _compiler_version(),
        "language": "suriaX",
        "extensions": [".srcx", ".libsrx"],
        "keywords": keywords,
        "categories": categories,
        "symbols": {lexeme: token.name for lexeme, token in _SYMBOLS.items()},
        "directives": sorted(DIRECTIVES),
        "hooks": _hook_names(),
        "tokens": [{"name": t.name, "value": t.value} for t in TokenType],
        # la categoría de cada token, no solo de los keywords
        "token_categories": _token_categories(),
        "severities": _severities(),
        "errors": _error_catalog(),
        "stages": _pipeline_stages(),
        # lo que necesita un resaltador (gramática TextMate) y los snippets
        "syntax": _syntax(),
        "snippets": SNIPPETS,
    }
