"""El emisor: compone un mixin por cada parte del HIR."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type
from compiler.sema.symbol_table import SymbolTable
from typing import Callable, Dict, List
from .kinds import _PROTO_TYPE_KIND_NAMES, _py_hook_kinds, _py_symbol_kinds, _py_type_kinds
from .symbols import SymbolsEmitMixin
from .types import TypesEmitMixin
from .declarations import DeclarationsEmitMixin
from .statements import StatementsEmitMixin
from .expressions import ExpressionsEmitMixin
from .unsupported import UnsupportedMixin


class _Emitter(SymbolsEmitMixin, TypesEmitMixin, DeclarationsEmitMixin, StatementsEmitMixin, ExpressionsEmitMixin, UnsupportedMixin):
    """Estado de UNA emisión: stubs cargados, tablas de despacho y errores."""
    __slots__ = ("pb", "errors", "source_file", "_expr_dispatch",
                 "_stmt_dispatch", "_type_kind", "_symbol_kind", "_hook_kind",
                 "_types", "_pool_por_id", "_pool_por_valor", "_anclas")

    def __init__(self, source_file: str) -> None:
        from ..stubs import load_hir_pb2
        self.pb = load_hir_pb2()
        self.errors: List = []
        self.source_file = source_file
        # '_types' se liga al Module en emit_module (ver _type_id)
        self._types = None
        self._pool_por_id: Dict[int, int] = {}
        self._pool_por_valor: Dict[Type, int] = {}
        self._anclas: List[Type] = []

        # los enums de Python y del .proto se llaman igual, salvo 'FUNCTION'
        # (ver _PROTO_TYPE_KIND_NAMES)
        self._type_kind = {k: self.pb.TypeKind.Value(
                               _PROTO_TYPE_KIND_NAMES.get(k.name, k.name))
                           for k in _py_type_kinds()
                           if k.name != "SELF"}  # placeholder de trait, solo-frontend
        self._symbol_kind = {k: self.pb.SymbolKind.Value(k.name)
                             for k in _py_symbol_kinds()
                             if k.name != "DUNDER"}
        # DUNDER vive en 'SymbolTable.dunders' y no se emite como símbolo
        self._hook_kind = {k: self.pb.HookKind.Value(k.name)
                           for k in _py_hook_kinds()}

        self._expr_dispatch: Dict[type, Callable] = {
            ast.Literal: self._expr_literal,
            ast.InterpolatedString: self._expr_interp,
            ast.Identifier: self._expr_identifier,
            ast.UnaryOp: self._expr_unary,
            ast.AddrOf: self._expr_addr_of,
            ast.BinaryOp: self._expr_binary,
            ast.Assignment: self._expr_assignment,
            ast.Call: self._expr_call,
            ast.Index: self._expr_index,
            ast.MemberAccess: self._expr_member,
            ast.SizeofExpr: self._expr_sizeof,
            ast.CastExpr: self._expr_cast,
            ast.MoveExpr: self._expr_move,
            ast.StructLiteral: self._expr_struct_literal,
            ast.Lambda: self._expr_lambda,
        }
        self._stmt_dispatch: Dict[type, Callable] = {
            ast.Block: self._stmt_block,
            ast.VarDecl: self._stmt_var_decl,
            ast.TypeDecl: self._stmt_type_decl,
            ast.IfStmt: self._stmt_if,
            ast.WhileStmt: self._stmt_while,
            ast.MatchStmt: self._stmt_match,
            ast.ReturnStmt: self._stmt_return,
            ast.BreakStmt: self._stmt_break,
            ast.ContinueStmt: self._stmt_continue,
            ast.MoveStmt: self._stmt_move,
            ast.FreeStmt: self._stmt_free,
            ast.ExprStmt: self._stmt_expr,
            ast.ImportBinding: self._stmt_import_binding,
            ast.ThrowStmt: self._stmt_throw,
            ast.ExpectStmt: self._stmt_expect,
            ast.TryStmt: self._stmt_try,
        }

    def emit_module(self, program: ast.Program, table: SymbolTable):
        module = self.pb.Module(
            schema_version=_api.SCHEMA_VERSION, source_file=self.source_file,
        )
        # entrada 0 = "sin tipo": coincide con el default de proto3
        self._types = module.types
        module.types.add()
        self._emit_symbol_table(table, module.symbols)
        for item in program.items:
            # un trait es un contrato de la Semántica: no viaja
            if item.__class__ is ast.TraitDecl:
                continue
            self._emit_decl(item, module.items.add())
        return module


from . import api as _api  # noqa: E402  (al final: el ciclo se cierra con el módulo ya completo)
