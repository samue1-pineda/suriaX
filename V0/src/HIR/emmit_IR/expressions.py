"""Expresiones."""

from __future__ import annotations

from include import ast_nodes as ast


class ExpressionsEmitMixin:
    __slots__ = ()

    # ------------------------------------------------------------------ #
    # expresiones
    # ------------------------------------------------------------------ #
    def _emit_expr(self, node, msg) -> None:
        handler = self._expr_dispatch.get(node.__class__)
        if handler is None:
            # se sale ANTES de tocar 'node.restype': lo que no esta en la
            # tabla puede no ser siquiera una Expression.
            self._error_unsupported(node)
            return
        msg.ln = node.ln
        msg.col = node.col
        # lectura DIRECTA, no 'getattr' defensivo: toda Expression declara
        # 'restype', y quien no lo declare ya salio por la rama de arriba.
        # Medido: el getattr costaba ~5 % del tiempo de emision.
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

        # 'null': ningun campo del oneof presente (por diseño del esquema)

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
        # la REGLA de mutabilidad viaja resuelta: True (var -> ptr mutable T)
        # o False (const -> ptr T). Ver proto/hir.proto (AddrOf).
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
        # 'min(T)'/'max(T)' se resolvieron a un entero en compilacion (el
        # rango que el tipo declara): viajan como el LITERAL que son. Ningun
        # consumidor del HIR necesita saber que hubo una llamada, y asi el
        # rango no depende de que el destino sepa despachar un hook.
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
        # 'TType.PLUS.name' se resolvio a su cadena en compilacion (el nombre
        # de un item se sabe sin ejecutar nada): viaja como el LITERAL que es,
        # igual que 'min(T)'. Ningun consumidor del HIR necesita saber que
        # hubo un acceso a miembro, y asi no hace falta una tabla de nombres
        # en ejecucion.
        if node.nombre_de_item is not None:
            msg.literal.kind = "str"
            msg.literal.str_value = node.nombre_de_item
            return
        self._emit_expr(node.obj, msg.member.obj)
        msg.member.member = node.member

    def _expr_cast(self, node: ast.CastExpr, msg) -> None:
        out = msg.cast_expr
        if node.restype is not None:  # el T escrito ya resuelto (typed_ast)
            self._emit_type(node.restype, out.type)
        self._emit_expr(node.value, out.value)
        self._emit_hook_ref(node.hook, out.hook)

    def _expr_move(self, node: ast.MoveExpr, msg) -> None:
        self._emit_expr(node.operand, msg.move_expr.operand)

    def _expr_lambda(self, node: ast.Lambda, msg) -> None:
        # la firma escrita (como la de una 'fn'), el cuerpo (la forma corta ya
        # llega como '{ return e; }') y lo que lee del entorno. SetInParent:
        # una lambda sin parametros ni capturas no escribiria ningun campo
        # escalar, y el 'oneof' tiene que decir igual que es una lambda.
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
        # el tipo CONSULTADO ('sizeof(Punto)' -> Punto) lo dejo resuelto la
        # Semantica en 'medido': es la unica que sabe si lo escrito nombraba
        # un tipo o un VALOR ('sizeof(a)' mide el tipo de 'a'). El fallback
        # re-resuelve el TypeExpr para los nodos que no pasaron por ella.
        medido = node.medido
        if medido is None:
            from src.frontend.parser.typed_ast import resolve_type_expr
            medido = resolve_type_expr(node.type)
        self._emit_type(medido, msg.sizeof.type)
        self._emit_hook_ref(node.hook, msg.sizeof.hook)
