"""Declaraciones y funciones."""

from __future__ import annotations

from suriax_ast import ast_nodes as ast


class DeclarationsEmitMixin:
    __slots__ = ()

    # ------------------------------------------------------------------ #
    # declaraciones top-level
    # ------------------------------------------------------------------ #
    def _emit_decl(self, node, msg) -> None:
        msg.ln = node.ln
        msg.col = node.col
        cls = node.__class__

        if cls is ast.DecoratorDecl:
            # el wrapper se aplana (PROTOBUF_BRIDGE.md secc. 1): el MIR no
            # necesita la indireccion, solo el nombre del decorador. El target
            # puede ser una funcion ('@inline fn') o un struct/enum
            # ('@impl(trait) struct'): la conformidad del trait ya se verifico
            # en Semantica; aqui se emite la declaracion decorada tal cual.
            if node.target.__class__ is ast.FunctionDecl:
                self._emit_function(node.target, msg.function, decorator=node.name)
            else:
                self._emit_decl(node.target, msg)
        elif cls is ast.FunctionDecl:
            self._emit_function(node, msg.function)
        elif cls is ast.StructDecl:
            msg.struct_decl.name = node.name
            msg.struct_decl.type_params.extend(node.type_params or [])
            for f in node.fields:
                field = msg.struct_decl.fields.add()
                field.name = f.name
                field.type_id = self._type_id(f.restype)
        elif cls is ast.EnumDecl:
            msg.enum_decl.name = node.name
            for item in node.items:
                entry = msg.enum_decl.items.add()
                entry.name = item.name
                if item.value is not None:
                    self._emit_expr(item.value, entry.value)
                # el PAYLOAD es lo que separa un entero con nombre de un
                # constructor: sin el, el consumidor no sabria que 'Literal'
                # hay que invocarlo.
                for t in item.payload_restypes:
                    entry.payload_type_ids.append(self._type_id(t))
            # 'enum Res<T, E>': los parametros que nombra su payload ('T')
            msg.enum_decl.type_params.extend(node.type_params or [])
        elif cls is ast.TestDecl:
            msg.test_decl.name = node.name
            self._emit_block(node.body, msg.test_decl.body)
            if node.errfinally is not None:
                msg.test_decl.errfinally.SetInParent()   # presente aunque este vacio
                self._emit_block(node.errfinally, msg.test_decl.errfinally)
            if node.finally_block is not None:
                msg.test_decl.finally_block.SetInParent()
                self._emit_block(node.finally_block, msg.test_decl.finally_block)
        elif cls is ast.ExternBlock:
            msg.extern_block.target = node.target
            msg.extern_block.raw = node.raw
            msg.extern_block.requires.extend(node.requires)
        elif cls is ast.ImportDirective:
            msg.import_directive.lib = node.lib
            msg.import_directive.alias = node.alias or ""
            # 'unit'/'binding' los anoto la Semantica al resolver el import
            # (collect.define_import): viajan para que el consumidor del HIR
            # ligue el mismo nombre a la misma unidad sin re-resolver nada.
            msg.import_directive.unit = node.unit or ""
            msg.import_directive.binding = node.binding or ""
        elif cls is ast.ExportDirective:
            msg.export_directive.alias = node.alias
            msg.export_directive.package = node.package
        elif cls is ast.FromDirective:
            msg.from_directive.lib = node.lib
            msg.from_directive.name = node.name
            msg.from_directive.alias = node.alias or ""
            msg.from_directive.unit = node.unit or ""
        elif isinstance(node, ast.Statement):
            self._emit_stmt(node, msg.statement)
        else:  # pragma: no cover - el parser no produce otra Declaration
            self._error_unsupported(node)

    def _emit_function(self, fn: ast.FunctionDecl, msg, *, decorator: str = "") -> None:
        msg.name = fn.name
        for p in fn.params:
            param = msg.params.add()
            param.name = p.name
            param.type_id = self._type_id(p.restype)
        msg.return_type_id = self._type_id(fn.return_restype)
        if fn.body is not None:  # ausente = prototipo (msg.body queda unset)
            # SetInParent marca el campo como PRESENTE aunque el bloque quede
            # vacio. Sin esto, 'fn f() -> void { }' emitia un 'body' que
            # protobuf considera ausente —un submensaje sin campos escritos es
            # indistinguible del default— y el lector lo tomaba por un
            # PROTOTIPO: fallaba en ejecucion con 'no tiene intrinseco
            # registrado', que no tiene nada que ver con lo que pasaba.
            msg.body.SetInParent()
            self._emit_block(fn.body, msg.body)
        if fn.dunder is not None:
            msg.dunder = fn.dunder
        if decorator:
            msg.decorator = decorator
        msg.type_params.extend(list(fn.impl_type_params or [])
                               + list(fn.type_params or []))
