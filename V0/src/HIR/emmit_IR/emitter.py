"""El emisor: compone un mixin por cada parte del HIR."""

from __future__ import annotations

from include import ast_nodes as ast
from include.types_ast import Type
from src.frontend.semantic.symbol_table import SymbolTable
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
        # POOL DE TIPOS (ver _type_id). '_types' se liga al Module en
        # emit_module; hasta entonces no hay donde escribir.
        self._types = None
        self._pool_por_id: Dict[int, int] = {}
        self._pool_por_valor: Dict[Type, int] = {}
        self._anclas: List[Type] = []

        # enums espejo: mismo NOMBRE en Python y en el .proto — el mapeo se
        # construye una vez por emision consultando el descriptor (O(1) después).
        # Unica excepcion al mismo nombre: 'FUNCTION' es 'FUNCTION_TYPE' en
        # el .proto, porque alli 'SymbolKind.FUNCTION' ya ocupa el nombre en
        # el ambito del paquete (ver hir.proto, enum TypeKind).
        self._type_kind = {k: self.pb.TypeKind.Value(
                               _PROTO_TYPE_KIND_NAMES.get(k.name, k.name))
                           for k in _py_type_kinds()
                           if k.name != "SELF"}  # placeholder de trait, solo-frontend
        self._symbol_kind = {k: self.pb.SymbolKind.Value(k.name)
                             for k in _py_symbol_kinds()
                             if k.name != "DUNDER"}
        # DUNDER: hook del usuario, vive en 'SymbolTable.dunders'; nunca se
        # emite como simbolo proto (su runtime esta diferido).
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

    # ------------------------------------------------------------------ #
    # raiz
    # ------------------------------------------------------------------ #
    def emit_module(self, program: ast.Program, table: SymbolTable):
        module = self.pb.Module(
            schema_version=SCHEMA_VERSION, source_file=self.source_file,
        )
        # la entrada 0 del pool es el tipo VACIO: 'type_id = 0' significa "sin
        # tipo anotado", que es exactamente el default de proto3 — asi la
        # ausencia no necesita un campo de presencia y un nodo sin tipo no
        # ocupa ningun byte.
        self._types = module.types
        module.types.add()
        self._emit_symbol_table(table, module.symbols)
        for item in program.items:
            # un trait es un CONTRATO verificado en la Semantica; no tiene
            # representacion en el HIR v1 (sin slot vacio que confunda al lector).
            if item.__class__ is ast.TraitDecl:
                continue
            self._emit_decl(item, module.items.add())
        return module
