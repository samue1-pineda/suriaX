"""Los tokens y la entrada de solo análisis léxico."""

from __future__ import annotations

from src.frontend.lexer import source_reader
from src.frontend.lexer.lexer import Lexer
from typing import Any, Dict, List
from .diagnostics import _diag, _value_of


def _tokens(tokens) -> List[Dict[str, Any]]:
    """Los tokens con su posición y su lexema.

    La posición es lo que permite que pasar el ratón por un token subraye su
    línea en el fuente: sin ``ln``/``col`` el visualizador tendría que volver
    a buscar el texto, y volvería a equivocarse donde el lexema aparece dos
    veces.
    """
    salida = []
    for token in tokens:
        value = getattr(token, "value", None)
        salida.append({
            "type": token.type.name,
            "lexeme": token.lexeme,
            "ln": token.ln,
            "col": token.col,
            # los literales llevan su valor ya interpretado; el resto no
            # tiene nada que añadir al lexema.
            "value": None if value is None else _value_of(value),
        })
    return salida


def lex_only(source: str, *, path: str = "<buffer>") -> Dict[str, Any]:
    """Solo el análisis LÉXICO. Para colorear mientras se escribe.

    Un editor necesita los tokens en cada pulsación y el resto del pipeline
    no: correr la semántica para pintar una palabra sería pagar cien veces lo
    que cuesta la respuesta. El lexer es una sola pasada.

    Que sea el lexer DE VERDAD y no una aproximación es el punto entero: un
    resaltador propio vuelve a decidir qué es cada palabra, y entonces hay dos
    respuestas para la misma pregunta — el editor pinta ``move`` como un
    identificador y el compilador lo lee como una transferencia.
    """
    lexer = Lexer(source_reader.from_text(source), file=path)
    tokens = lexer.tokenize()
    return {"tokens": _tokens(tokens),
            "diagnostics": [_diag(e, "lexer") for e in lexer.errors]}
