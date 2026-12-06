"""``ScopeResolver``: el visitante de la resolución de scopes y sus tablas de despacho.

Resuelve cada nombre en un solo recorrido y, en el mismo punto, valida
mutabilidad, aridad, tipos de argumentos y miembros, y enlaza los hooks.
Devuelve el tipo de una expresión solo cuando es gratis conocerlo; ante
``None`` nunca reporta error.
"""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type
from typing import Callable, Dict, List, Optional
from .. import type_service
from ..context import SemanticContext
from ..symbol_table import ScopeKind, Symbol
from ..type_resolver import TypeBinder
from .records import _LambdaFrame
from .type_utils import _is_pointer
from .declarations import DeclarationsMixin
from .statements import StatementsMixin
from .drops import DropsMixin
from .ownership import OwnershipMixin
from .patterns import PatternsMixin
from .enums import EnumsMixin
from .lambdas import LambdasMixin
from .operators import OperatorsMixin
from .literals import LiteralsMixin
from .conversions import ConversionsMixin
from .access import AccessMixin
from .assignment import AssignmentMixin
from .calls import CallsMixin
from .hook_dispatch import HookDispatchMixin
from .generics import GenericsMixin
from .bound_checks import BoundChecksMixin


class ScopeResolver(DeclarationsMixin,
                    StatementsMixin,
                    DropsMixin,
                    OwnershipMixin,
                    PatternsMixin,
                    EnumsMixin,
                    LambdasMixin,
                    OperatorsMixin,
                    LiteralsMixin,
                    ConversionsMixin,
                    AccessMixin,
                    AssignmentMixin,
                    CallsMixin,
                    HookDispatchMixin,
                    GenericsMixin,
                    BoundChecksMixin):
    """El visitante de la resolución; cada mixin aporta un área y todos comparten ``self``."""

    __slots__ = ("ctx", "locals", "types", "_stmt_dispatch", "_expr_dispatch",
                 "_del_patron", "_writable_bindings", "_pattern_read_only",
                 "_subject_read_only", "_optional_content", "_match_subject",
                 "_bound_env", "_env_params", "_lambdas", "_fn_args_pending",
                 "_fn_args_ok", "_fn_args_bad", "_print_expansions",
                 "_globals_bound", "_signature_fn",
                 "_pattern_subjects", "_match_subject_text")

    def __init__(self, ctx: SemanticContext) -> None:
        self.ctx = ctx
        self.types = TypeBinder(ctx)
        # nombre -> Symbol de los locales de la función en curso (ctx.fn_locals)
        self.locals: Optional[Dict[str, Symbol]] = None
        # id de lo que liga un 'case Nodo.A(x)': el payload prestado (SEM036)
        self._del_patron: set = set()
        # id de bindings no reasignables cuyo contenido sí se modifica: un
        # 'catch' y lo que liga un patrón sobre un sujeto modificable
        self._writable_bindings: set = set()
        # id de lo que liga un patrón sobre un sujeto no modificable -> motivo
        self._pattern_read_only: dict = {}
        self._subject_read_only = None
        # 'T' si el sujeto del 'match' en curso es 'T?': 'case v' liga el contenido
        self._optional_content: Optional[Type] = None
        # tipo contra el que se comparan los patrones del 'match' en curso
        self._match_subject: Optional[Type] = None
        # cotas y parámetros de tipo de la declaración en curso ('_bound_env_of')
        self._bound_env: Dict[str, frozenset] = {}
        self._env_params: frozenset = frozenset()
        # lambdas abiertas, de fuera hacia dentro
        self._lambdas: List[_LambdaFrame] = []
        # funciones prestadas como argumento de una llamada en curso: lo que
        # la llamada no confirma se rechaza al cerrarla (SEM050/SEM051)
        self._fn_args_pending: Dict[int, ast.Expression] = {}
        self._fn_args_ok: set = set()
        self._fn_args_bad: Dict[int, tuple] = {}
        # id(ExprStmt) de 'print(a, b, c)' -> el bloque que lo reemplaza
        self._print_expansions: Dict[int, ast.Block] = {}
        self._globals_bound: set = set()
        # la función cuya firma se enlaza: sus anotaciones anotan cotas por instancia
        self._signature_fn: Optional[ast.FunctionDecl] = None
        # id de lo que liga un patrón -> texto del sujeto, para SEM036
        self._pattern_subjects: Dict[int, str] = {}
        self._match_subject_text = ""
        self.types.bound_check = self._check_type_bounds
        self._stmt_dispatch: Dict[type, Callable] = {
            ast.Block: self._stmt_block,
            ast.VarDecl: self._stmt_var_decl,
            ast.TypeDecl: self._stmt_type_decl,
            ast.ImportBinding: self._stmt_import_binding,
            ast.IfStmt: self._stmt_if,
            ast.WhileStmt: self._stmt_while,
            ast.MatchStmt: self._stmt_match,
            ast.CaseArm: self._stmt_case_arm,
            ast.ReturnStmt: self._stmt_return,
            ast.MoveStmt: self._stmt_move,
            ast.FreeStmt: self._stmt_free,
            ast.ExprStmt: self._stmt_expr,
            ast.ThrowStmt: self._stmt_throw,
            ast.ExpectStmt: self._stmt_expect,
            ast.TryStmt: self._stmt_try,
            ast.BreakStmt: self._stmt_noop,
            ast.ContinueStmt: self._stmt_noop,
        }
        self._expr_dispatch: Dict[type, Callable] = {
            ast.Literal: self._expr_literal,
            ast.InterpolatedString: self._expr_interp,
            ast.FormattedValue: self._expr_formatted,
            ast.Identifier: self._expr_identifier,
            ast.UnaryOp: self._expr_unary,
            ast.AddrOf: self._expr_addrof,
            ast.BinaryOp: self._expr_binary,
            ast.Assignment: self._expr_assignment,
            ast.Call: self._call_with_hint,
            ast.Index: self._expr_index,
            ast.MemberAccess: self._expr_member,
            ast.SizeofExpr: self._expr_sizeof,
            ast.CastExpr: self._expr_cast,
            ast.MoveExpr: self._expr_move,
            ast.StructLiteral: self._expr_struct_literal,
            ast.Lambda: self._expr_lambda,
        }

    def _pop_scope(self) -> None:
        """Cierra el scope actual; si declaró tipos, vacía la caché del binder."""
        if self.ctx.scope.types:
            self.types.invalidate()
        self.ctx.pop_scope()

    def visit_top_level_stmt(self, stmt: ast.Statement) -> None:
        """Resuelve una sentencia de nivel superior contra el scope global;
        globales e imports ya los definió ``collect``."""
        cls = stmt.__class__
        if cls is ast.VarDecl:
            self._check_var_init(stmt)
        elif cls is ast.ImportBinding:
            pass  # lo resolvió collect
        else:
            self.visit_stmt(stmt)

    def visit_stmt(self, stmt: ast.Statement) -> None:
        """Despacha ``stmt`` a su handler; una clase sin handler se reporta, no se salta."""
        handler = self._stmt_dispatch.get(stmt.__class__)
        if handler is None:
            self._without_handler(stmt, "sentencia")
            return
        handler(stmt)

    def _visit_statements(self, statements: list) -> None:
        """Visita una lista de sentencias y aplica en su sitio los reemplazos
        que pidieron (``print(a, b, c)``)."""
        for index, stmt in enumerate(statements):
            self.visit_stmt(stmt)
            expanded = self._print_expansions.pop(id(stmt), None)
            if expanded is not None:
                statements[index] = expanded

    def unconsumed_expansions(self) -> None:
        """Reporta como fallo interno un ``print`` variádico cuyo reemplazo
        nadie aplicó (se escribiría solo el primer argumento)."""
        for block in self._print_expansions.values():
            self.ctx.error(SemanticError.MissingHandlerError(
                "'print' con varios argumentos en una posicion que la "
                "resolucion de scopes no reemplazo: es un fallo del "
                "compilador, no del programa",
                line=block.ln, column=block.col,
            ))
        self._print_expansions.clear()

    def _stmt_noop(self, stmt) -> None:
        pass  # break/continue: el parser ya validó la posición

    def _stmt_block(self, node: ast.Block) -> None:
        self.ctx.push_scope(ScopeKind.BLOCK, f"bloque @{node.ln}")
        self._visit_statements(node.statements)
        self._capacity_overflow(node.statements)
        self._unreachable_after_exit(node.statements)
        self._annotate_drops(node)
        self._pop_scope()

    def visit_expr(self, expr: ast.Expression) -> Optional[Type]:
        """Resuelve ``expr``, anota su ``restype`` y lo devuelve (``None`` si no se sabe)."""
        handler = self._expr_dispatch.get(expr.__class__)
        if handler is None:
            self._without_handler(expr, "expresión")
            return None
        restype = handler(expr)
        expr.restype = restype
        # temporales: se marcan todos aquí y las posiciones que les dan dueño
        # los desmarcan (ver internals/semantic.md, "Temporales")
        cls = expr.__class__
        if (cls is ast.Call or cls is ast.StructLiteral) and restype is not None:
            expr.temp_drop = self._destructor_of(restype)
            if expr.temp_drop is None and not _is_pointer(restype):
                # posee por sus campos o es un 'T': se destruye por su tipo
                genericos = self._generic_params()
                expr.temp_by_type = (
                    (bool(genericos) and type_service.mentions_param(restype, genericos))
                    or type_service.owns_resources(restype, self.ctx.scope,
                                                   self.ctx.table))
        return restype

    def _expr_restype(self, node) -> Optional[Type]:
        return node.restype
