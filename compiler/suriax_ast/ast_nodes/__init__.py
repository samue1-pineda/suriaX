"""Nodos del AST de suriaX.

Contrato compartido entre el parser (que los construye) y las fases
posteriores (que los consumen). Sigue la gramatica formal en
``docs/source/reference/grammar.ebnf``.

Convenciones:

 - Todas las clases son ``@dataclass(slots=True)``: **mutables** (a
   diferencia de ``Token``/``StringValue`` en ``t_types.py``, que son
   inmutables) porque la fase AST-tipado anota el mismo arbol en sitio
   (campos ``restype`` / ``return_restype``) en lugar de reconstruirlo --
   evita duplicar el arbol completo solo para adjuntar tipos.
 - Toda clase hereda ``ln``/``col`` de :class:`ASTNode`: ubican el primer
   token de la construccion, igual que ``Token.ln``/``Token.col``.
 - ``Expression`` / ``Statement`` / ``TypeExpr`` / ``Declaration`` son
   marcadores (``__slots__ = ()``) para que ``isinstance`` documente y valide
   la posicion gramatical sin reintroducir ``__dict__`` en la cadena de
   herencia.
 - El AST es la salida de la fase **Parser**; los campos ``restype`` /
   ``return_restype`` (``Optional[include.types_ast.Type]``) permanecen en
   ``None`` hasta que ``parser/typed_ast.py`` resuelve las anotaciones
   explicitas (fase AST-tipado). Ningun otro campo se toca en esa fase.
 - TODA ``Expression`` tiene ``restype``: la Semantica (``scope_resolver``)
   anota en sitio el tipo que su visitor ya calcula, para que el HIR
   serialice el arbol con su semantica completa (``None`` = tipo aun no
   inferible en esta version; los targets lo tratan como desconocido).

Este paquete reemplaza al módulo ``ast_nodes.py`` de un solo
archivo: cada responsabilidad vive en su propio archivo y aquí se reexporta
todo, así que ``import`` de este paquete sigue funcionando igual.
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
