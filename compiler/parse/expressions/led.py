"""Construcción de los nodos infijos (la mitad ``led`` de ``pratt.py``); la asignación exige un lvalue."""

from __future__ import annotations

from typing import Dict

try:
    from compiler.syntax import ast_nodes as ast
    from compiler.syntax.t_types import Token, TokenType
    from compiler.errors import ParseError
except ImportError:  # pragma: no cover - ejecucion directa
    from compiler.syntax import ast_nodes as ast  # type: ignore
    from t_types import Token, TokenType  # type: ignore
    import ParseError  # type: ignore

_BINARY_OPS: Dict[TokenType, str] = {
    TokenType.NULL_COALESCE: "??",
    TokenType.OR: "or",
    TokenType.AND: "and",
    TokenType.EQUAL: "==",
    TokenType.NOT_EQUAL: "!=",
    TokenType.LESS: "<",
    TokenType.LESS_EQUAL: "<=",
    TokenType.GREATER: ">",
    TokenType.GREATER_EQUAL: ">=",
    TokenType.PLUS: "+",
    TokenType.MINUS: "-",
    TokenType.MULTIPLY: "*",
    TokenType.DIVIDE: "/",
    TokenType.MODULO: "%",
    TokenType.PIPE: "|",
    TokenType.CARET: "^",
    TokenType.ADDRESS: "&",
    TokenType.SHIFT_LEFT: "<<",
    TokenType.SHIFT_RIGHT: ">>",
}

# asignación compuesta -> el operador binario que la expande ('n += 2' es 'n = n + 2')
_COMPOUND_OPS: Dict[TokenType, str] = {
    TokenType.PLUS_ASSIGN: "+",
    TokenType.MINUS_ASSIGN: "-",
    TokenType.STAR_ASSIGN: "*",
    TokenType.SLASH_ASSIGN: "/",
    TokenType.PERCENT_ASSIGN: "%",
    TokenType.AMP_ASSIGN: "&",
    TokenType.PIPE_ASSIGN: "|",
    TokenType.CARET_ASSIGN: "^",
    TokenType.SHIFT_LEFT_ASSIGN: "<<",
    TokenType.SHIFT_RIGHT_ASSIGN: ">>",
}

# lvalues validos para el lado izquierdo de 'target = value'
_LVALUE_TYPES = (ast.Identifier, ast.MemberAccess, ast.Index)


def build_led(op_tok: Token, left: ast.Expression, right: ast.Expression) -> ast.Expression:
    if op_tok.type is TokenType.ASSIGN:
        _exigir_lvalue(op_tok, left, "'='")
        return ast.Assignment(ln=left.ln, col=left.col, target=left, value=right)

    compuesto = _COMPOUND_OPS.get(op_tok.type)
    if compuesto is not None:
        return expandir_compuesta(op_tok, left, right, compuesto)

    operator = _BINARY_OPS[op_tok.type]
    return ast.BinaryOp(ln=left.ln, col=left.col, operator=operator, left=left, right=right)


def expandir_compuesta(op_tok: Token, left: ast.Expression,
                       right: ast.Expression, operador: str) -> ast.Expression:
    """``x op= v`` -> ``x = x op v``; también ``x++`` (con ``v`` = 1).

    El destino aparece dos veces, así que debe ser ``_repetible``:
    ``v[f()] += 1`` se rechaza con la forma de escribirlo.
    """
    _exigir_lvalue(op_tok, left, f"'{op_tok.lexeme}'")
    if not _repetible(left):
        raise ParseError.InvalidExpressionError(
            f"'{op_tok.lexeme}' necesita un destino que se pueda evaluar dos "
            "veces sin efectos: este tiene una llamada dentro. Escribelo "
            "completo ('x = x " + operador + " ...') para que quede claro "
            "cuantas veces se evalua",
            line=op_tok.ln, column=op_tok.col,
        )
    valor = ast.BinaryOp(ln=left.ln, col=left.col, operator=operador,
                         left=_copiar(left), right=right)
    return ast.Assignment(ln=left.ln, col=left.col, target=left, value=valor,
                          azucar=f"'{op_tok.lexeme}': x = x {operador} "
                                 + ("1" if op_tok.lexeme in ("++", "--") else "..."))


def _exigir_lvalue(op_tok: Token, left: ast.Expression, cual: str) -> None:
    if not isinstance(left, _LVALUE_TYPES):
        raise ParseError.InvalidExpressionError(
            f"el lado izquierdo de {cual} no es asignable",
            line=op_tok.ln, column=op_tok.col,
        )


def _repetible(expr: ast.Expression) -> bool:
    """¿Evaluar ``expr`` dos veces da lo mismo y no hace nada mas?

    Un nombre, un campo de algo repetible, o un indice repetible sobre algo
    repetible. Cualquier llamada rompe la propiedad.
    """
    if isinstance(expr, ast.Identifier):
        return True
    if isinstance(expr, ast.MemberAccess):
        return _repetible(expr.obj)
    if isinstance(expr, ast.Index):
        return _repetible(expr.obj) and (
            isinstance(expr.index, ast.Literal) or _repetible(expr.index))
    return False


def _copiar(expr: ast.Expression) -> ast.Expression:
    """Copia del destino para la lectura de la expansión (solo las formas ``_repetible``).

    No se comparte el nodo: las fases siguientes anotan el árbol en sitio.
    """
    if isinstance(expr, ast.Identifier):
        return ast.Identifier(ln=expr.ln, col=expr.col, name=expr.name)
    if isinstance(expr, ast.MemberAccess):
        return ast.MemberAccess(ln=expr.ln, col=expr.col,
                                obj=_copiar(expr.obj), member=expr.member)
    if isinstance(expr, ast.Index):
        indice = (ast.Literal(ln=expr.index.ln, col=expr.index.col,
                              value=expr.index.value,
                              literal_kind=expr.index.literal_kind)
                  if isinstance(expr.index, ast.Literal)
                  else _copiar(expr.index))
        return ast.Index(ln=expr.ln, col=expr.col, obj=_copiar(expr.obj),
                         index=indice)
    raise AssertionError("destino no repetible: _repetible tenia que haberlo filtrado")


__all__ = ["build_led", "expandir_compuesta"]
