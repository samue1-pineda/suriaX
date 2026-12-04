"""Expresiones."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast


class ExpressionsEmitMixin:
    __slots__ = ()

    def _emit_expr(self, node, msg) -> None:
        handler = self._expr_dispatch.get(node.__class__)
        if handler is None:
            # antes de leer 'restype': puede no ser una Expression
            self._error_unsupported(node)
            return
        msg.ln = node.ln
        msg.col = node.col
        # lectura directa: un getattr defensivo costaba ~5 % de la emisión
        msg.type_id = self._type_id(node.restype)
        handler(node, msg)

    def _expr_literal(self, node: ast.Literal, msg) -> None:
        out = msg.literal
        kind = node.literal_kind
        out.kind = kind
        if kind == "int":
            out.int_value = node.value
        elif kind == "float":
            out.float_value = node.value
        elif kind in ("str", "char"):
            out.str_value = node.value
        elif kind == "bool":
            out.bool_value = node.value
        # 'null': ningún campo del oneof presente

    def _expr_interp(self, node: ast.InterpolatedString, msg) -> None:
        for part in node.parts:
            entry = msg.interp.parts.add()
            if isinstance(part, str):
                entry.text = part
            elif isinstance(part, ast.FormattedValue):
                self._emit_expr(part.value, entry.expr)
                if part.conversion == "r":
                    entry.repr = True
                if part.format_spec:
                    entry.spec = part.format_spec
            else:
                self._emit_expr(part, entry.expr)

    def _expr_identifier(self, node: ast.Identifier, msg) -> None:
        msg.identifier.name = node.name

    def _expr_unary(self, node: ast.UnaryOp, msg) -> None:
        msg.unary.op = node.operator
        self._emit_expr(node.operand, msg.unary.operand)

    def _expr_addr_of(self, node: ast.AddrOf, msg) -> None:
        # mut ya resuelto: var -> ptr mutable T, const -> ptr T
        msg.addr_of.SetInParent()  # mut=False no marcaria el oneof por si solo
        msg.addr_of.mut = bool(node.mut)
        self._emit_expr(node.operand, msg.addr_of.operand)

    def _expr_binary(self, node: ast.BinaryOp, msg) -> None:
        msg.binary.op = node.operator
        self._emit_expr(node.left, msg.binary.left)
        self._emit_expr(node.right, msg.binary.right)

    def _expr_assignment(self, node: ast.Assignment, msg) -> None:
        self._emit_expr(node.target, msg.assignment.target)
        self._emit_expr(node.value, msg.assignment.value)
        if node.drops_old:
            msg.assignment.drops_old = True

    def _expr_call(self, node: ast.Call, msg) -> None:
        # 'min(T)'/'max(T)' ya resueltos: viajan como literal
        if node.valor_constante is not None:
            msg.literal.kind = "int"
            msg.literal.int_value = node.valor_constante
            return
        self._emit_expr(node.callee, msg.call.callee)
        for arg in node.args:
            self._emit_expr(arg, msg.call.args.add())
        self._emit_hook_ref(node.hook, msg.call.hook)
        self._emit_hook_ref(node.temp_drop, msg.call.temp_drop)
        if node.temp_by_type:
            msg.call.temp_by_type = True

    def _expr_index(self, node: ast.Index, msg) -> None:
        self._emit_expr(node.obj, msg.index.obj)
        self._emit_expr(node.index, msg.index.index)

    def _expr_member(self, node: ast.MemberAccess, msg) -> None:
        # 'TType.PLUS.name' ya resuelto: viaja como literal
        if node.nombre_de_item is not None:
            msg.literal.kind = "str"
            msg.literal.str_value = node.nombre_de_item
            return
        self._emit_expr(node.obj, msg.member.obj)
        msg.member.member = node.member

    def _expr_cast(self, node: ast.CastExpr, msg) -> None:
        out = msg.cast_expr
        if node.restype is not None:
            self._emit_type(node.restype, out.type)
        self._emit_expr(node.value, out.value)
        self._emit_hook_ref(node.hook, out.hook)

    def _expr_move(self, node: ast.MoveExpr, msg) -> None:
        self._emit_expr(node.operand, msg.move_expr.operand)

    def _expr_lambda(self, node: ast.Lambda, msg) -> None:
        # SetInParent: una lambda sin parámetros ni capturas no escribe campos
        out = msg.lambda_expr
        out.SetInParent()
        for p in node.params:
            param = out.params.add()
            param.name = p.name
            param.type_id = self._type_id(p.restype)
        out.return_type_id = self._type_id(node.return_restype)
        out.body.SetInParent()
        self._emit_block(node.body, out.body)
        out.captures.extend(node.captures)

    def _expr_struct_literal(self, node: ast.StructLiteral, msg) -> None:
        out = msg.struct_literal
        out.type_name = node.type_name
        for name, value in zip(node.field_names, node.values):
            out.field_names.append(name)
            self._emit_expr(value, out.values.add())
        self._emit_hook_ref(node.temp_drop, msg.struct_literal.temp_drop)
        if node.temp_by_type:
            msg.struct_literal.temp_by_type = True

    def _expr_sizeof(self, node: ast.SizeofExpr, msg) -> None:
        # 'medido' lo deja la Semántica (solo ella sabe si 'sizeof(a)' nombra
        # un tipo o un valor); el fallback es para nodos que no pasaron por ella
        medido = node.medido
        if medido is None:
            from compiler.parse.typed_ast import resolve_type_expr
            medido = resolve_type_expr(node.type)
        self._emit_type(medido, msg.sizeof.type)
        self._emit_hook_ref(node.hook, msg.sizeof.hook)
