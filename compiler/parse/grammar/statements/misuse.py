"""Errores con pista: mutable, visibilidad, especificador y ptr prefijo mal puestos."""

from __future__ import annotations

from compiler.errors import ParseError
from compiler.syntax import ast_nodes as ast
from ...context import ParserContext
from ...cursor import Cursor


def _parse_mutable_misuse(cursor: Cursor, ctx: ParserContext) -> ast.Statement:
    """'mutable' arrancando un statement: siempre es el mal uso historico como
    qualifier de variable. Era valido como modificador de region
    ('mutable region r'), pero las regiones se retiraron en v0.2.0; hoy
    'mutable' solo califica punteros ('ptr mutable T'). Error dirigido con la
    migracion."""
    tok = cursor.peek()
    raise ParseError.ExpectedTokenError(
        "'mutable' ya no califica variables: usa 'var' para un binding "
        "mutable ('var int x = 10;'); 'mutable' aplica a punteros "
        "('T ptr mutable') y a regiones ('mutable region r')",
        line=tok.ln, column=tok.col,
    )


def _parse_visibility_misuse(cursor: Cursor, ctx: ParserContext) -> ast.Statement:
    """'public'/'private'/'internal' dentro de un bloque: solo son validas
    como prefijo de una declaracion de nivel superior."""
    tok = cursor.peek()
    raise ParseError.InvalidStatementError(
        "la visibilidad (public/private/internal) solo aplica a declaraciones "
        "de nivel superior, no dentro de un bloque",
        line=tok.ln, column=tok.col,
    )


def _parse_specifier_misuse(cursor: Cursor, ctx: ParserContext) -> ast.Statement:
    """'hook'/'dunder' fuera de una declaracion de funcion top-level."""
    tok = cursor.peek()
    raise ParseError.ExpectedTokenError(
        f"'{tok.lexeme}' solo puede preceder a 'fn' en una declaracion de "
        "nivel superior ('hook fn __free__(...)')",
        line=tok.ln, column=tok.col,
    )


def _parse_ptr_prefix_misuse(cursor: Cursor, ctx: ParserContext) -> ast.Statement:
    """'ptr' arrancando un statement: era la forma prefija, ya retirada."""
    tok = cursor.peek()
    raise ParseError.ExpectedTokenError(
        "'ptr' es un sufijo postfijo: el tipo va primero ('int ptr p = &x;', "
        "no 'ptr int p = &x;')",
        line=tok.ln, column=tok.col,
    )
