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
    """Analizador sintáctico sobre una lista de tokens ya producida por el lexer."""

    __slots__ = ("tokens", "cursor", "ctx", "fuente")

    def __init__(self, tokens: List[Token]):
        self.tokens = tokens
        self.cursor = Cursor(tokens)
        self.ctx = ParserContext()
        # el texto del fuente, si se tiene: solo lo cita la vista de desugaring
        self.fuente: Optional[str] = None

    def parse(self) -> ast.Program:
        """Analiza el flujo completo y devuelve el AST.

        No lanza por errores de sintaxis: se recuperan en modo pánico y
        quedan en ``self.ctx.errors``.
        """
        return parse_program(self.cursor, self.ctx)
