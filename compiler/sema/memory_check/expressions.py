"""Recorrer expresiones y registrar cada uso."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.ast_walk import child_fields
from .paths import _ancestor_end, _path, _revive
from .state import MOVIDO, _Fin, _Muertos


class ExpressionsCheckMixin:
    """Las lecturas dentro de una expresión."""

    __slots__ = ()

    def _use(self, path: str, fin: _Fin, nodo) -> None:
        """Reporta la lectura de un valor que su dueño ya soltó."""
        motivo, linea = fin
        if motivo is MOVIDO:
            self.ctx.error(SemanticError.UseAfterMoveError(
                f"'{path}' se usa después de 'move' (línea {linea})",
                line=nodo.ln, column=nodo.col))
        else:
            self.ctx.error(SemanticError.UseAfterFreeError(
                f"'{path}' se usa después de 'free' (línea {linea})",
                line=nodo.ln, column=nodo.col))

    def check_expr(self, expr, muertos: _Muertos) -> None:
        cls = expr.__class__

        if cls is ast.MoveExpr:
            self._mark_moved(expr.operand, expr, muertos)
            return

        if cls is ast.Lambda:
            # parte de lo ya muerto; lo que mueva dentro no sale de ella
            body_dead = dict(muertos)
            for param in expr.params:
                _revive(body_dead, param.name)
            checker = _checker._PropiedadChecker(self.ctx,
                                        self.ctx.fn_locals.get(id(expr), {}))
            checker.check_block(expr.body.statements, body_dead)
            return

        if cls is ast.Identifier:
            fin = _ancestor_end(muertos, expr.name)
            if fin is not None:
                self._use(expr.name, fin, expr)
            return

        if cls is ast.Assignment:
            self.check_expr(expr.value, muertos)
            target = expr.target
            if isinstance(target, ast.Identifier):
                # valor nuevo: revive; escribir no es leer
                _revive(muertos, target.name)
            else:
                path = _path(target)
                if path is not None:
                    _revive(muertos, path)
                else:
                    self.check_expr(target, muertos)
            return

        if cls is ast.MemberAccess:
            path = _path(expr)
            if path is not None:
                fin = _ancestor_end(muertos, path)
                if fin is not None:
                    self._use(path, fin, expr)
                return
            # ruta dinámica ('a[i].x'): recursión genérica

        for name in child_fields(cls):
            child = getattr(expr, name)
            if child.__class__ is list:
                for item in child:
                    if isinstance(item, ast.ASTNode):
                        self.check_expr(item, muertos)
            elif isinstance(child, ast.ASTNode):
                self.check_expr(child, muertos)


from . import checker as _checker  # noqa: E402  (al final: el ciclo se cierra con el módulo ya completo)
