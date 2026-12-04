"""Lexer de suriaX: orquesta los scanners y produce la ``list[Token]`` terminada en ``EOF``."""

from __future__ import annotations

from typing import List, Optional

try:
    from compiler.syntax.t_types import Token, TokenType
    from compiler.errors import lex_error
    from compiler.errors.error import CompilerError
except ImportError:  # pragma: no cover - ejecucion directa
    from t_types import Token, TokenType  # type: ignore
    import lex_error  # type: ignore
    from error import CompilerError  # type: ignore

from .scanners import c_dir, ident, number, operators, strings


class Lexer:
    """Estado compartido del análisis léxico; los scanners avanzan sobre él con ``jump_to``."""

    __slots__ = (
        "source",
        "file",
        "length",
        "pos",
        "ln",
        "_line_start",
        "tokens",
        "errors",
    )

    def __init__(self, source: str, *, file: Optional[str] = None):
        self.source = source
        self.file = file
        self.length = len(source)
        self.pos = 0
        self.ln = 1
        self._line_start = 0
        self.tokens: List[Token] = []
        # errores recuperables: se reportan al final, no cortan el análisis
        self.errors: List[CompilerError] = []

    @property
    def col(self) -> int:
        """Columna 1-based de la posicion actual."""
        return self.pos - self._line_start + 1

    def jump_to(self, new_pos: int) -> None:
        """Avanza a ``new_pos`` actualizando la línea.

        Solo recorre el tramo saltado: cada carácter se cruza una vez, así que
        el lexer sigue siendo lineal.
        """
        src = self.source
        i = self.pos
        ln = self.ln
        line_start = self._line_start
        while i < new_pos:
            if src[i] == "\n":
                ln += 1
                line_start = i + 1
            i += 1
        self.pos = new_pos
        self.ln = ln
        self._line_start = line_start

    def tokenize(self) -> List[Token]:
        """Tokeniza todo el fuente y devuelve la lista terminada en EOF."""
        src = self.source
        n = self.length

        while self.pos < n:
            ch = src[self.pos]

            if ch.isspace():
                self.jump_to(self._skip_whitespace())
                continue

            # comentarios '//' y '/- -/', en el mismo paso
            if ch == "/" and self.pos + 1 < n:
                nxt = src[self.pos + 1]
                if nxt == "/":
                    c_dir.skip_line_comment(self)
                    continue
                if nxt == "-":
                    self._guard(c_dir.skip_block_comment)
                    continue

            tok = self._dispatch(ch)
            if tok is not None:
                # Dos literales de cadena adyacentes son uno solo (como en C y
                # Python): ser vecinos en la lista es ser adyacentes en el
                # fuente, porque entre ellos solo hubo espacios o comentarios.
                if (tok.type is TokenType.STRING_LIT and self.tokens
                        and self.tokens[-1].type is TokenType.STRING_LIT):
                    self.tokens[-1] = strings.join_adjacent(self.tokens[-1], tok)
                else:
                    self.tokens.append(tok)

        eof_col = self.col
        self.tokens.append(Token(TokenType.EOF, "", None, self.ln, eof_col))
        return self.tokens

    def _dispatch(self, ch: str) -> Optional[Token]:
        # la interpolación es opt-in: solo con el prefijo 'f' pegado a '"'
        if (
            ch == "f"
            and self.pos + 1 < self.length
            and self.source[self.pos + 1] == '"'
        ):
            return self._guard(strings.scan_fstring)
        if ch == "_" or ch.isidentifier():
            return self._guard(ident.scan)
        # solo dígitos ASCII: 'str.isdigit' acepta '²' o '٣', que 'int()' no
        # convierte; esos caracteres son LEX001 como cualquier otro símbolo
        if "0" <= ch <= "9":
            return self._guard(number.scan)
        if ch == '"':
            return self._guard(strings.scan_string)
        if ch == "'":
            return self._guard(strings.scan_char)
        if ch == "#":
            return self._guard(c_dir.scan_directive)
        if ch == "@":
            return self._guard(c_dir.scan_decorator)
        return self._guard(operators.scan)

    def _guard(self, fn):
        """Corre un scanner; un ``LexError`` se acumula y deja un token ``ERROR``."""
        start = self.pos
        start_col = self.col
        start_ln = self.ln
        try:
            return fn(self)
        except lex_error.LexError as exc:
            self.errors.append(exc)
            if self.pos == start:  # garantia anti-bucle
                self.jump_to(start + 1)
            lexeme = self.source[start:self.pos]
            return Token(TokenType.ERROR, lexeme, exc.code, start_ln, start_col)

    def _skip_whitespace(self) -> int:
        src = self.source
        n = self.length
        pos = self.pos
        while pos < n and src[pos].isspace():
            pos += 1
        return pos


def tokenize(source: str, *, file: Optional[str] = None) -> List[Token]:
    """Atajo funcional: crea un Lexer y devuelve la lista de tokens."""
    return Lexer(source, file=file).tokenize()
