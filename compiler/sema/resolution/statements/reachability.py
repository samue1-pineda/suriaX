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
        """AVISO (SEM048): sentencias detras de un ``return``, ``throw``,
        ``break`` o ``continue`` del mismo bloque, que nunca se ejecutan.

        Es un aviso y no un error (decision del mantenedor): el programa es
        valido y hace lo que dice; lo que probablemente no es, es lo que su
        autor quiso. Solo el MISMO bloque, que es lo que se ve sin analizar
        el flujo: un ``if`` cuyas dos ramas devuelven no cuenta. Se avisa una
        vez, en la primera sentencia muerta."""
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
