"""Recorrer expresiones y registrar cada uso."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.ast_walk import child_fields
from .paths import _ancestor_end, _path, _revive
from .state import MOVIDO, _Fin, _Muertos


class ExpressionsCheckMixin:
    __slots__ = ()

        # Break/Continue/ImportBinding: sin expresiones que verificar

    # ------------------------------------------------------------------ #
    # diagnostico
    # ------------------------------------------------------------------ #
    def _use(self, path: str, fin: _Fin, nodo) -> None:
        """Una LECTURA de un valor que su dueno ya solto."""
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
            # 'move x' en una expresión invalida igual que la sentencia: el
            # valor se va a otro sitio. Comparten la marca para que
            # use-after-move (SEM004) y doble move (SEM005) no dependan de en
            # qué posición se escribió el 'move'.
            self._mark_moved(expr.operand, expr, muertos)
            return

        if cls is ast.Lambda:
            # el cuerpo de una LAMBDA es otra funcion: parte de lo que ya
            # estaba muerto al escribirla (leer algo capturado que se movio
            # antes es SEM004) y lo que mueva dentro —sus parametros, sus
            # locales— no sale de ella: lo capturado no se puede mover
            # (SEM003, scope_resolver). Sus parametros son valores NUEVOS.
            body_dead = dict(muertos)
            for param in expr.params:
                _revive(body_dead, param.name)
            checker = _PropiedadChecker(self.ctx,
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
                # reasignar da un valor NUEVO: el nombre (y sus campos) revive
                # — y escribirlo no es leerlo, no se reporta use-after-move.
                _revive(muertos, target.name)
            else:
                path = _path(target)
                if path is not None:
                    # 'o.it = ...' revive ese campo: valor nuevo, no movido.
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
            # ruta dinamica ('a[i].x'): recursion generica de abajo.

        # recursion generica: mismos campos-hijo cacheados que ast_walk
        for name in child_fields(cls):
            child = getattr(expr, name)
            if child.__class__ is list:
                for item in child:
                    if isinstance(item, ast.ASTNode):
                        self.check_expr(item, muertos)
            elif isinstance(child, ast.ASTNode):
                self.check_expr(child, muertos)
