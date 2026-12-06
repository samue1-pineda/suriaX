"""El vocabulario por categoría: símbolos, palabras reservadas, categorías de token."""

from __future__ import annotations

from compiler.syntax.t_types import KEYWORDS, TokenType
from typing import Dict


# Categoría de cada keyword: se mantiene a mano junto a 'KEYWORDS'. Cada
# TokenType de un keyword va en exactamente un conjunto.
_CATEGORY_TOKENS: Dict[str, frozenset] = {
    "visibility": frozenset({TokenType.PUBLIC, TokenType.PRIVATE, TokenType.INTERNAL}),
    "specifier": frozenset({TokenType.HOOK, TokenType.DUNDER_KW}),
    "type": frozenset({TokenType.VOID, TokenType.BOOL, TokenType.TYPE,
                       TokenType.INT, TokenType.FLOAT, TokenType.CHAR, TokenType.STR,
                       TokenType.BYTE}),
    "literal": frozenset({TokenType.TRUE, TokenType.FALSE, TokenType.NULL}),
    "storage": frozenset({TokenType.CONST, TokenType.VAR, TokenType.MUTABLE}),
    "declaration": frozenset({TokenType.FUNCTION, TokenType.STRUCT, TokenType.ENUM,
                              TokenType.TEST, TokenType.LAMBDA}),
    "control": frozenset({TokenType.IF, TokenType.ELSE, TokenType.WHILE,
                          TokenType.RETURN, TokenType.MATCH, TokenType.CASE,
                          TokenType.BREAK, TokenType.CONTINUE}),
    "error_handling": frozenset({TokenType.ERRORTYPE, TokenType.TRY,
                                 TokenType.CATCH, TokenType.THROW,
                                 TokenType.FINALLY,
                                 # las pruebas: comprobar y limpiar al fallar
                                 TokenType.EXPECT, TokenType.ERRFINALLY}),
    "memory": frozenset({TokenType.MOVE, TokenType.FREE, TokenType.POINTER,
                         TokenType.WITH}),
    "operator_word": frozenset({TokenType.AND, TokenType.OR, TokenType.NOT,
                                TokenType.SIZEOF, TokenType.CAST}),
}


def _build_symbols() -> Dict[str, TokenType]:
    """Operadores y delimitadores simbólicos (lexema -> TokenType), derivados de las tablas del scanner."""
    try:
        from compiler.lexer.scanners.operators import _DOUBLE, _SINGLE
    except ImportError:  # pragma: no cover - ejecucion directa
        return {}
    tabla: Dict[str, TokenType] = dict(_SINGLE)
    tabla.update({a + b: token for (a, b), token in _DOUBLE.items()})
    # '<<=' (tres caracteres) no está en las tablas
    tabla["<<="] = TokenType.SHIFT_LEFT_ASSIGN
    # '>>' y '>>=' no: el lexer da dos '>' y los junta el parser.
    # '@' y '#' tienen su propio scanner, pero son símbolos del lenguaje.
    tabla["@"] = TokenType.DECORATOR
    tabla["#"] = TokenType.DIRECTIVE
    return tabla


_SYMBOLS: Dict[str, TokenType] = _build_symbols()


def _keyword_category(token: TokenType) -> str:
    for category, tokens in _CATEGORY_TOKENS.items():
        if token in tokens:
            return category
    return "keyword"  # sin categoría explícita (no debería ocurrir; ver validación)


def _token_categories() -> Dict[str, str]:
    """Categoría de cada ``TokenType``, no solo de los keywords.

    Además de las de keyword: ``literal`` (los ``*_LIT`` salvo la cadena),
    ``string``, ``name``, ``comment``, ``punctuation``, ``operator`` y ``meta``.
    """
    from ..t_types import TokenType as _TT  # el mismo módulo, ya importado

    delimitadores = {"L_PAREN", "R_PAREN", "L_BRACE", "R_BRACE", "L_BRACKET",
                     "R_BRACKET", "SEMICOLON", "COMMA", "DOT", "COLON", "ARROW"}
    simbolos = {token.name for token in _SYMBOLS.values()}
    salida: Dict[str, str] = {}
    for token in TokenType:
        nombre = token.name
        if token in KEYWORDS.values():
            salida[nombre] = _keyword_category(token)
        elif nombre == "STRING_LIT":
            salida[nombre] = "string"
        elif nombre.endswith("_LIT"):
            salida[nombre] = "literal"
        elif nombre in ("IDENTIFIER", "DUNDER"):
            salida[nombre] = "name"
        elif nombre in ("COMMENT", "RAW_BLOCK"):
            salida[nombre] = "comment"
        elif nombre in delimitadores:
            salida[nombre] = "punctuation"
        elif nombre in simbolos:
            salida[nombre] = "operator"
        else:
            salida[nombre] = "meta"
    return salida
