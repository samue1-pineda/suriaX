"""Nodos del AST de suriaX: el contrato entre el parser, que los construye, y las fases siguientes.

Son dataclasses mutables con ``ln``/``col`` del primer token; ``restype`` y
``return_restype`` quedan en ``None`` hasta que el AST-tipado y la semántica
los anotan en sitio.
"""

from __future__ import annotations

from .base import ASTNode, Expression, Statement, Declaration, TypeExpr
from .type_exprs import PrimitiveTypeExpr, NominalTypeExpr, MetaTypeExpr, PointerTypeExpr, NullableTypeExpr, SelfTypeExpr, ErrorTypeExpr, FunctionTypeExpr
from .literals import Literal, InterpolatedString, FormattedValue
from .operators import UnaryOp, AddrOf, BinaryOp, Assignment
from .access import Identifier, Call, Index, MemberAccess
from .construction import StructLiteral, CastExpr, SizeofExpr, MoveExpr
from .lambda_expr import Lambda
from .drops import Drop
from .stmt_bindings import Block, VarDecl, TypeDecl, ImportBinding
from .stmt_control import IfStmt, WhileStmt, CaseArm, MatchStmt, ReturnStmt, BreakStmt, ContinueStmt
from .stmt_memory import MoveStmt, FreeStmt
from .stmt_errors import ThrowStmt, CatchClause, TryStmt
from .stmt_misc import ExpectStmt, ExprStmt
from .decl_functions import Parameter, TypeBound, FunctionDecl
from .decl_types import Field, StructDecl, EnumItem, EnumDecl
from .decl_decorators import DecoratorDecl, undecorated, ImplDecl, TraitMethod, TraitDecl
from .decl_tests import TestDecl
from .directives import ImportDirective, ExportDirective, FromDirective, ExternBlock
from .program import Program

__all__ = ["undecorated", "ASTNode", "Expression", "Statement", "Declaration", "TypeExpr", "PrimitiveTypeExpr", "NominalTypeExpr", "PointerTypeExpr", "NullableTypeExpr", "ErrorTypeExpr", "SelfTypeExpr", "FunctionTypeExpr", "Literal", "InterpolatedString", "Identifier", "UnaryOp", "AddrOf", "BinaryOp", "Assignment", "Call", "Index", "MemberAccess", "StructLiteral", "CastExpr", "SizeofExpr", "Block", "Drop", "VarDecl", "ImportBinding", "IfStmt", "WhileStmt", "CaseArm", "MatchStmt", "ReturnStmt", "BreakStmt", "ContinueStmt", "MoveStmt", "ThrowStmt", "ExpectStmt", "TryStmt", "CatchClause", "FreeStmt", "ExprStmt", "Parameter", "TypeBound", "FunctionDecl", "Field", "StructDecl", "EnumItem", "EnumDecl", "DecoratorDecl", "TraitMethod", "TraitDecl", "TestDecl", "ImportDirective", "ExportDirective", "FromDirective", "ExternBlock", "Program"]
