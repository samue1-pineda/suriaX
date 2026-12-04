"""El Parser: la entrada del análisis sintáctico."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from compiler.syntax.t_types import Token
from typing import List, Optional
from ..context import ParserContext
from ..cursor import Cursor
from ..grammar.program import parse_program
from .stages import StagesMixin
from .dumps import DumpsMixin


class Parser(StagesMixin, DumpsMixin):
    __slots__ = ("tokens", "cursor", "ctx", "fuente")

    def __init__(self, tokens: List[Token]):
        # el parser NADA MAS recibe los tokens ya generados por el lexer.
        self.tokens = tokens
        self.cursor = Cursor(tokens)
        self.ctx = ParserContext()
        # el TEXTO del fuente, si quien lo corre lo tiene (solo para citarlo
        # en la vista de desugaring; el parser no lo usa)
        self.fuente: Optional[str] = None

    # ------------------------------------------------------------------ #
    # punto de entrada real del parser
    # ------------------------------------------------------------------ #
    def parse(self) -> ast.Program:
        """Analiza el flujo completo segun la gramatica y devuelve el AST.

        Nunca lanza por errores de sintaxis: se recuperan en modo panico y
        quedan acumulados en ``self.ctx.errors`` (mismo patron que
        ``Lexer.errors``); el AST devuelto es el mejor esfuerzo posible.
        """
        return parse_program(self.cursor, self.ctx)
