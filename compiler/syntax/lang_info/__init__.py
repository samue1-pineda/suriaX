"""Especificación del lenguaje en datos (``--emit-lang-info``), construida de las tablas del compilador."""

from __future__ import annotations

from .version import LANG_INFO_VERSION, _compiler_version
from .vocabulary import _CATEGORY_TOKENS, _build_symbols, _SYMBOLS, _keyword_category, _token_categories
from .catalog import _error_catalog
from .syntax import NUMBER_REGEX, _syntax, SNIPPETS
from .facts import _pipeline_stages, _severities, _hook_names
from .builder import build_language_info

__all__ = ["build_language_info", "LANG_INFO_VERSION"]
