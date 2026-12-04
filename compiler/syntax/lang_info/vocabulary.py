"""El vocabulario por categoría: símbolos, palabras reservadas, categorías de token."""

from __future__ import annotations

from compiler.syntax.t_types import KEYWORDS, TokenType
from typing import Dict


# Categoría de cada keyword, por su TokenType. Es la ÚNICA pieza que se
# mantiene a mano al añadir un keyword (junto a 'KEYWORDS' del lexer): un
# conjunto por categoría, para que la extensión coloree/clasifique sin
# reimplementar la gramática. Cada TokenType de un keyword debe estar en
# exactamente un conjunto (se valida en 'build_language_info').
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


# Operadores y delimitadores SIMBÓLICOS (lexema -> TokenType).
#
# Se DERIVA del scanner en vez de copiarse: era una lista escrita a mano que
# decía ser "espejo estable del scanner", y dejó de serlo en cuanto el lexer
# aprendió '%', '+=' y '++' — la extensión seguía sin conocerlos. Un espejo que
# hay que recordar actualizar no es un espejo.
def _build_symbols() -> Dict[str, TokenType]:
    try:
        from compiler.lexer.scanners.operators import _DOUBLE, _SINGLE
    except ImportError:  # pragma: no cover - ejecucion directa
        return {}
    tabla: Dict[str, TokenType] = dict(_SINGLE)
    tabla.update({a + b: token for (a, b), token in _DOUBLE.items()})
    # el que no esta en las tablas: '<<=' (tres caracteres)
    tabla["<<="] = TokenType.SHIFT_LEFT_ASSIGN
    # '>>' y '>>=' NO: el lexer da dos '>' y los junta el parser (ver
    # SHIFT_RIGHT); publicarlos como un simbolo mentiria sobre lo que tokeniza
    # '@' y '#' no pasan por el scanner de operadores (cada uno tiene el suyo),
    # pero son simbolos del lenguaje igual y la extension los necesita.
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
    """Categoría de **cada** ``TokenType``, no solo de los keywords.

    ``_CATEGORY_TOKENS`` clasifica las palabras reservadas, que es lo que un
    resaltador necesita saber a mano. Pero un editor colorea TODO lo que sale
    del lexer, y sin esta tabla tenía que adivinar el resto con heurísticas
    sobre el nombre del token — el playground llegó a decidir por regex si
    ``INT`` era un tipo o un literal, y se equivocaba.

    Las categorías que se derivan (y por qué no se escriben a mano):

     - ``literal``      los ``*_LIT``, salvo el de cadena, que va aparte
                        porque todo editor la colorea distinto;
     - ``string``       ``STRING_LIT``;
     - ``name``         ``IDENTIFIER`` y ``DUNDER``;
     - ``comment``      lo que el lexer no emite pero el editor sí pinta;
     - ``punctuation``  delimitadores (paréntesis, coma, ``;``);
     - ``operator``     el resto de símbolos;
     - ``meta``         ``EOF`` y los tokens de servicio.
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
