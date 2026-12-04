"""Sentencias y bloques."""

from __future__ import annotations

from suriax_ast import ast_nodes as ast


class StatementsEmitMixin:
    __slots__ = ()

    # ------------------------------------------------------------------ #
    # sentencias
    # ------------------------------------------------------------------ #
    def _emit_stmt(self, node, msg) -> None:
        msg.ln = node.ln
        msg.col = node.col
        handler = self._stmt_dispatch.get(node.__class__)
        if handler is None:
            self._error_unsupported(node)
            return
        handler(node, msg)

    def _emit_block(self, block: ast.Block, msg) -> None:
        # Un bloque VACIO no asigna ningún campo, y en protobuf eso deja el
        # 'oneof' sin marcar: el lector recibe una sentencia sin nodo y no
        # sabe que era un bloque. Es la misma razón por la que 'return;'
        # llama a 'SetInParent()' — un caso legítimo que no escribe nada
        # tiene que decir igualmente cuál es.
        msg.SetInParent()
        for stmt in block.statements:
            self._emit_stmt(stmt, msg.statements.add())
        # destrucciones al cerrar: las decidio la Semantica (ver
        # resolution/drops.py: _annotate_drops); aqui solo viajan.
        for drop in block.drops:
            out = msg.drops.add()
            out.path.extend(drop.path)
            if drop.by_type:
                out.by_type = True
            else:
                self._emit_hook_ref(drop.hook, out.hook)

    def _stmt_block(self, node: ast.Block, msg) -> None:
        self._emit_block(node, msg.block)

    def _stmt_var_decl(self, node: ast.VarDecl, msg) -> None:
        out = msg.var_decl
        out.qualifier = node.qualifier or ""
        out.name = node.name
        out.type_id = self._type_id(node.restype)
        if node.value is not None:
            self._emit_expr(node.value, out.value)

    def _stmt_type_decl(self, node: ast.TypeDecl, msg) -> None:
        out = msg.type_decl
        out.qualifier = node.qualifier or ""
        out.name = node.name
        if node.value is not None:
            self._emit_expr(node.value, out.value)

    def _stmt_if(self, node: ast.IfStmt, msg) -> None:
        out = msg.if_stmt
        self._emit_expr(node.condition, out.condition)
        self._emit_block(node.then_block, out.then_block)
        branch = node.else_branch
        if isinstance(branch, ast.IfStmt):
            self._stmt_if_into(branch, out.else_if)
        elif branch is not None:
            self._emit_block(branch, out.else_block)

    def _stmt_if_into(self, node: ast.IfStmt, out) -> None:
        """``else if`` encadenado: mismo cuerpo que ``_stmt_if`` pero sobre un
        message ``IfStmt`` directo (sin contenedor ``Stmt``)."""
        self._emit_expr(node.condition, out.condition)
        self._emit_block(node.then_block, out.then_block)
        branch = node.else_branch
        if isinstance(branch, ast.IfStmt):
            self._stmt_if_into(branch, out.else_if)
        elif branch is not None:
            self._emit_block(branch, out.else_block)

    def _stmt_while(self, node: ast.WhileStmt, msg) -> None:
        self._emit_expr(node.condition, msg.while_stmt.condition)
        self._emit_block(node.body, msg.while_stmt.body)

    def _stmt_match(self, node: ast.MatchStmt, msg) -> None:
        out = msg.match_stmt
        self._emit_expr(node.subject, out.subject)
        for arm in node.cases:
            case = out.cases.add()
            self._emit_expr(arm.pattern, case.pattern)
            if arm.binds:
                case.binds = True    # 'case v' sobre un 'T?': liga, no compara
            self._emit_stmt(arm.body, case.body)

    def _stmt_return(self, node: ast.ReturnStmt, msg) -> None:
        out = msg.return_stmt
        out.SetInParent()  # 'return;' no asigna campos: marcar el oneof igual
        if node.value is not None:
            self._emit_expr(node.value, out.value)

        if node.transfers:
            msg.return_stmt.transfers = True

    def _stmt_break(self, node: ast.BreakStmt, msg) -> None:
        msg.break_stmt.SetInParent()  # marca la variante del oneof (sin campos)

    def _stmt_continue(self, node: ast.ContinueStmt, msg) -> None:
        msg.continue_stmt.SetInParent()

    def _stmt_move(self, node: ast.MoveStmt, msg) -> None:
        self._emit_expr(node.target, msg.move_stmt.target)

    def _stmt_free(self, node: ast.FreeStmt, msg) -> None:
        self._emit_expr(node.target, msg.free_stmt.target)
        self._emit_hook_ref(node.hook, msg.free_stmt.hook)

    def _stmt_expr(self, node: ast.ExprStmt, msg) -> None:
        self._emit_expr(node.expr, msg.expr_stmt.expr)

    def _stmt_throw(self, node: ast.ThrowStmt, msg) -> None:
        self._emit_expr(node.value, msg.throw_stmt.value)

    def _stmt_expect(self, node: ast.ExpectStmt, msg) -> None:
        out = msg.expect_stmt
        self._emit_expr(node.condition, out.condition)
        out.text = node.text
        if node.body is not None:
            out.body.SetInParent()   # presente aunque este vacio
            self._emit_block(node.body, out.body)

    def _stmt_try(self, node: ast.TryStmt, msg) -> None:
        out = msg.try_stmt
        self._emit_block(node.try_block, out.try_block)
        for clausula in node.catches:
            rama = out.catches.add()
            rama.name = clausula.name
            self._emit_block(clausula.block, rama.block)
            if clausula.restype is not None:
                self._emit_type(clausula.restype, rama.type)
        if node.finally_block is not None:
            out.finally_block.SetInParent()   # presente aunque este vacio
            self._emit_block(node.finally_block, out.finally_block)

    def _stmt_import_binding(self, node: ast.ImportBinding, msg) -> None:
        out = msg.import_binding
        out.qualifier = node.qualifier or ""
        out.name = node.name
        out.lib = node.source.lib
        if isinstance(node.source, ast.FromDirective):
            out.member = node.source.name
