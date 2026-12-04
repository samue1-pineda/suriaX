"""Scanner de operadores y delimitadores; los de dos caracteres se prueban antes que los de uno."""

from __future__ import annotations

try:
    from compiler.syntax.t_types import Token, TokenType
    from compiler.errors import lex_error
except ImportError:  # pragma: no cover
    from t_types import Token, TokenType  # type: ignore
    import lex_error  # type: ignore


_SINGLE = {
    "+": TokenType.PLUS,
    "-": TokenType.MINUS,
    "*": TokenType.MULTIPLY,
    "/": TokenType.DIVIDE,
    "%": TokenType.MODULO,
    "(": TokenType.L_PAREN,
    ")": TokenType.R_PAREN,
    "{": TokenType.L_BRACE,
    "}": TokenType.R_BRACE,
    "[": TokenType.L_BRACKET,
    "]": TokenType.R_BRACKET,
    ".": TokenType.DOT,
    ",": TokenType.COMMA,
    ";": TokenType.SEMICOLON,
    ":": TokenType.COLON,
    "&": TokenType.ADDRESS,     # prefijo: direccion; infijo: 'y' de bits
    "|": TokenType.PIPE,
    "^": TokenType.CARET,
    "~": TokenType.TILDE,
    "?": TokenType.NULLABLE,
    "=": TokenType.ASSIGN,
    "<": TokenType.LESS,
    ">": TokenType.GREATER,
}

_DOUBLE = {
    ("=", "="): TokenType.EQUAL,
    ("!", "="): TokenType.NOT_EQUAL,
    ("<", "="): TokenType.LESS_EQUAL,
    (">", "="): TokenType.GREATER_EQUAL,
    ("-", ">"): TokenType.ARROW,
    # Asignación compuesta e incremento: un solo token, aunque el parser los
    # desazucara, para que '+=' no se lea como '+' aplicado a una asignación.
    ("+", "="): TokenType.PLUS_ASSIGN,
    ("-", "="): TokenType.MINUS_ASSIGN,
    ("*", "="): TokenType.STAR_ASSIGN,
    ("/", "="): TokenType.SLASH_ASSIGN,
    ("%", "="): TokenType.PERCENT_ASSIGN,
    ("&", "="): TokenType.AMP_ASSIGN,
    ("|", "="): TokenType.PIPE_ASSIGN,
    ("^", "="): TokenType.CARET_ASSIGN,
    ("<", "<"): TokenType.SHIFT_LEFT,
    ("+", "+"): TokenType.INCREMENT,
    ("-", "-"): TokenType.DECREMENT,
}


def scan(lx) -> Token:
    """Lee un operador o delimitador; un carácter desconocido es ``LEX001``."""
    src = lx.source
    pos = lx.pos
    start_col = lx.col
    ch = src[pos]
    nxt = src[pos + 1] if pos + 1 < lx.length else ""

    # '<<=' es el unico de tres caracteres
    if ch == "<" and nxt == "<" and pos + 2 < lx.length and src[pos + 2] == "=":
        lx.jump_to(pos + 3)
        return Token(TokenType.SHIFT_LEFT_ASSIGN, "<<=", "<<=", lx.ln, start_col)

    two = _DOUBLE.get((ch, nxt))
    if two is not None:
        lexeme = ch + nxt
        lx.jump_to(pos + 2)
        return Token(two, lexeme, lexeme, lx.ln, start_col)

    single = _SINGLE.get(ch)
    if single is not None:
        lx.jump_to(pos + 1)
        return Token(single, ch, ch, lx.ln, start_col)

    # '!' suelto es la negación de otros lenguajes: el error dice cómo se
    # escribe en suriaX
    lx.jump_to(pos + 1)
    hint = ("; la negacion logica en suriaX es 'not' ('not b'), y '!=' "
            "compara (distinto)" if ch == "!" else "")
    raise lex_error.UnexpectedCharacterError(
        f"caracter no reconocido: {ch!r}{hint}",
        line=lx.ln,
        column=start_col,
        file=lx.file,
    )
