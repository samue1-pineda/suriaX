"""Los artefactos de cada fase como datos (tokens, AST, símbolos, HIR, enlace), para un visualizador.

Cada fase se entrega aunque las anteriores fallen, hasta donde se pueda;
lo que no se pudo producir va como ``None`` con su motivo. No genera HTML.
"""

from __future__ import annotations

from .diagnostics import _diag, _value_of
from .tokens import _tokens, lex_only
from .symbols import _scopes, _symbols, _postfix_of, _hook_name
from .link import _link_info
from .collect import collect

__all__ = ["collect", "lex_only"]
