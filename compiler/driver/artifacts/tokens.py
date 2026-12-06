"""Los tokens y la entrada de solo análisis léxico."""

from __future__ import annotations

from compiler.lexer import source_reader
from compiler.lexer.lexer import Lexer
from typing import Any, Dict, List
from .diagnostics import _diag, _value_of


def _tokens(tokens) -> List[Dict[str, Any]]:
    """Los tokens con su posición y su lexema."""
    salida = []
    for token in tokens:
        value = getattr(token, "value", None)
        salida.append({
            "type": token.type.name,
            "lexeme": token.lexeme,
            "ln": token.ln,
            "col": token.col,
            # solo los literales tienen un valor distinto del lexema
            "value": None if value is None else _value_of(value),
        })
    return salida


def lex_only(source: str, *, path: str = "<buffer>") -> Dict[str, Any]:
    """Solo el análisis léxico, para colorear mientras se escribe.

    Es el lexer del compilador, no una aproximación: el editor y el
    compilador tienen que leer cada palabra igual.
    """
    lexer = Lexer(source_reader.from_text(source), file=path)
    tokens = lexer.tokenize()
    return {"tokens": _tokens(tokens),
            "diagnostics": [_diag(e, "lexer") for e in lexer.errors]}
