"""Recuperación de errores en modo pánico: descarta entero el item de nivel superior que falló."""

from __future__ import annotations

try:
    from compiler.syntax.t_types import TokenType
except ImportError:  # pragma: no cover - ejecucion directa
    from t_types import TokenType  # type: ignore

from .cursor import Cursor


def synchronize(cursor: Cursor, start_pos: int) -> None:
    """Descarta el item de nivel superior que arrancaba en ``start_pos``.

    Rebobina a ``start_pos`` y cuenta llaves desde cero hasta la que cierra
    el item (o un ``;`` a profundidad 0). Cada iteración retorna o avanza,
    así que siempre termina.
    """
    cursor.pos = start_pos
    depth = 0

    while not cursor.at_end():
        tok = cursor.peek()

        if tok.type is TokenType.L_BRACE:
            depth += 1
            cursor.advance()
            continue

        if tok.type is TokenType.R_BRACE:
            cursor.advance()
            if depth <= 1:
                # cierra el item; sus cláusulas de 'test', el nombre de un
                # 'struct' y el ';' opcional también son del item
                _saltar_clausulas(cursor)
                if _is_struct_item(cursor, start_pos):
                    _skip_struct_name(cursor)
                cursor.match(TokenType.SEMICOLON)
                return
            depth -= 1
            continue

        if depth == 0 and tok.type is TokenType.SEMICOLON:
            cursor.advance()
            return

        cursor.advance()



def _is_struct_item(cursor: Cursor, start_pos: int) -> bool:
    """¿El item que empieza en ``start_pos`` es un ``struct`` (tambien el de
    un ``@trait``)? Lo dice un ``struct`` antes de su primera llave."""
    for tok in cursor.tokens[start_pos:]:
        if tok.type is TokenType.STRUCT:
            return True
        if tok.type in (TokenType.L_BRACE, TokenType.SEMICOLON, TokenType.EOF):
            return False
    return False


def _skip_struct_name(cursor: Cursor) -> None:
    """Descarta ``Nombre [<T, ...>] ;`` tras la llave de un ``struct`` roto; si no tiene esa forma, no mueve el cursor.

    Acepta cualquier palabra como nombre, también una reservada.
    """
    start = cursor.pos
    if cursor.peek().lexeme.isidentifier():
        cursor.advance()
        if cursor.check(TokenType.LESS):
            while not cursor.at_end() and not cursor.check(TokenType.GREATER):
                if cursor.peek().type in (TokenType.L_BRACE, TokenType.R_BRACE,
                                          TokenType.SEMICOLON):
                    break
                cursor.advance()
            cursor.match(TokenType.GREATER)
        if cursor.match(TokenType.SEMICOLON):
            return
    cursor.pos = start


def _saltar_clausulas(cursor: Cursor) -> None:
    """Descarta las cláusulas ``errfinally { }`` / ``finally { }`` de la prueba que se descarta."""
    clausulas = (TokenType.ERRFINALLY, TokenType.FINALLY)
    while cursor.peek().type in clausulas and cursor.peek(1).type is TokenType.L_BRACE:
        cursor.advance()
        depth = 0
        while not cursor.at_end():
            tok = cursor.peek()
            cursor.advance()
            if tok.type is TokenType.L_BRACE:
                depth += 1
            elif tok.type is TokenType.R_BRACE:
                depth -= 1
                if depth == 0:
                    break


__all__ = ["synchronize"]
