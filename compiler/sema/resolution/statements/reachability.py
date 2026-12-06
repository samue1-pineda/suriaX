"""Código inalcanzable tras una salida."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast


class ReachabilityMixin:
    __slots__ = ()

    #: sentencias tras las cuales el resto del MISMO bloque no se ejecuta
    _EXITS = {ast.ReturnStmt: "return", ast.ThrowStmt: "throw",
              ast.BreakStmt: "break", ast.ContinueStmt: "continue"}

    def _unreachable_after_exit(self, statements) -> None:
        """Aviso SEM048 en la primera sentencia del bloque detrás de un
        ``return``/``throw``/``break``/``continue``. Solo el mismo bloque."""
        for index, stmt in enumerate(statements[:-1]):
            exit_word = self._EXITS.get(stmt.__class__)
            if exit_word is None:
                continue
            dead = statements[index + 1]
            self.ctx.error(SemanticError.UnreachableCodeWarning(
                f"esta sentencia nunca se ejecuta: el '{exit_word}' de la "
                f"linea {stmt.ln} sale antes del bloque. Quitala, o mueve el "
                f"'{exit_word}' al final",
                line=dead.ln, column=dead.col,
            ))
            return
