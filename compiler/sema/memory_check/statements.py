"""Recorrer sentencias y bloques."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from typing import List
from .paths import _ancestor_end, _exits, _path, _revive
from .state import LIBERADO, _Muertos


class StatementsCheckMixin:
    """Sentencias: camino lineal; las ramas copian 'muertos' y al cerrar se unen."""

    __slots__ = ()

    def check_block(self, statements: List[ast.Statement], muertos: _Muertos) -> None:
        for stmt in statements:
            self.check_stmt(stmt, muertos)

    def check_stmt(self, stmt: ast.Statement, muertos: _Muertos) -> None:
        cls = stmt.__class__

        if cls is ast.MoveStmt:
            self._mark_moved(stmt.target, stmt, muertos)
            return
            return

        if cls is ast.ExprStmt:
            self.check_expr(stmt.expr, muertos)
        elif cls is ast.VarDecl:
            if stmt.value is not None:
                self.check_expr(stmt.value, muertos)
            _revive(muertos, stmt.name)  # binding nuevo
        elif cls is ast.Block:
            self.check_block(stmt.statements, muertos)
        elif cls is ast.IfStmt:
            self.check_expr(stmt.condition, muertos)
            then_muertos = dict(muertos)
            self.check_block(stmt.then_block.statements, then_muertos)
            else_muertos = dict(muertos)
            branch = stmt.else_branch
            if branch is not None:
                if isinstance(branch, ast.IfStmt):
                    self.check_stmt(branch, else_muertos)
                else:
                    self.check_block(branch.statements, else_muertos)
            # unión conservadora, salvo la rama que sale: no tiene "después"
            if not _exits(stmt.then_block.statements):
                muertos.update(then_muertos)
            if branch is None or isinstance(branch, ast.IfStmt) \
                    or not _exits(branch.statements):
                muertos.update(else_muertos)
        elif cls is ast.WhileStmt:
            self.check_expr(stmt.condition, muertos)
            self.check_block(stmt.body.statements, muertos)  # una sola pasada
        elif cls is ast.MatchStmt:
            self.check_expr(stmt.subject, muertos)
            arm_results: List[_Muertos] = []
            for arm in stmt.cases:
                arm_muertos = dict(muertos)
                self.check_expr(arm.pattern, arm_muertos)
                self.check_stmt(arm.body, arm_muertos)
                arm_results.append(arm_muertos)
            for result in arm_results:
                muertos.update(result)
        elif cls is ast.ReturnStmt:
            if stmt.value is not None:
                self.check_expr(stmt.value, muertos)
        elif cls is ast.FreeStmt:
            target = stmt.target
            path = _path(target)
            if path is not None:
                fin = _ancestor_end(muertos, path)
                if fin is not None:
                    self._no_longer_owned(path, fin, LIBERADO, stmt)
                    return
                muertos[path] = (LIBERADO, stmt.ln)
            else:
                # ruta dinámica: solo se verifica la lectura, como en 'move'
                self.check_expr(target, muertos)
        elif cls is ast.ThrowStmt:
            self.check_expr(stmt.value, muertos)
        elif cls is ast.ExpectStmt:
            # como un 'if' sin 'else'
            self.check_expr(stmt.condition, muertos)
            if stmt.body is not None:
                rama = dict(muertos)
                self.check_block(stmt.body.statements, rama)
                muertos.update(rama)
        elif cls is ast.TryStmt:
            # cada catch parte de la entrada del try, no de su final: el
            # throw pudo saltar antes de cualquier 'move' (si no, RT001)
            entrada = dict(muertos)
            try_muertos = dict(muertos)
            self.check_block(stmt.try_block.statements, try_muertos)
            muertos.update(try_muertos)
            for clausula in stmt.catches:
                rama = dict(entrada)
                # 'catch (R r)' liga un valor nuevo, como un 'var'
                _revive(rama, clausula.name)
                self.check_block(clausula.block.statements, rama)
                muertos.update(rama)
            # 'finally' parte de la unión de todos los caminos
            if stmt.finally_block is not None:
                self.check_block(stmt.finally_block.statements, muertos)
