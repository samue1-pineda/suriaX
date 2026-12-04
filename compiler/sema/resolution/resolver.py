"""Pasada 3 — Resolución de scopes, nombres, mutabilidad y llamadas.

Recorre el cuerpo de cada función (y los statements de nivel superior) UNA
sola vez: un scope ``BLOCK`` por bloque. En el MISMO
punto donde se resuelve cada símbolo se validan (cero recorridos extra, ver
``ARQUITECTURA.md`` secc. 7):

 - uso de nombres (``UndefinedSymbolError``),
 - mutabilidad (reasignar un ``const`` -> ``ImmutableAssignmentError``),
 - aridad de llamadas (``CallArityError``) y TIPO de cada argumento contra
   su parámetro (``TypeMismatchError``, sin coerciones implícitas),
 - miembros de librerías importadas (``IO.printf`` -> exports reales del
   ``.libsrx``; ``UnknownLibraryMemberError``),
 - compatibilidad de tipos donde ya se conocen ambos lados (vía
   ``type_service`` — nunca comparando ``Type`` a mano),
 - y el DESPACHO de hooks de tipo: ``free x;`` -> ``__free__`` del tipo de
   ``x``; ``print(x)``/``x.print()``
   -> ``__print__``; ``len(x)``/``x.len()`` -> ``__len__``. El enlace queda
   anotado en el nodo (``.hook``) listo para el HIR.

La inferencia de tipos es DELIBERADAMENTE mínima (la Fase 3 aún no existe):
el visitor de expresiones devuelve el tipo cuando es gratis conocerlo
(literales, símbolos anotados, retornos de función) y ``None`` cuando no.
Ante ``None`` la pasada NUNCA reporta error (cero falsos positivos, mismo
principio que ``memory_check``, secc. 4.2).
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
    __slots__ = ("ctx", "locals", "types", "_stmt_dispatch", "_expr_dispatch",
                 "_del_patron", "_writable_bindings", "_pattern_read_only",
                 "_subject_read_only", "_optional_content", "_match_subject",
                 "_bound_env", "_env_params", "_lambdas", "_fn_args_pending",
                 "_fn_args_ok", "_fn_args_bad", "_print_expansions",
                 "_globals_bound", "_signature_fn",
                 "_pattern_subjects", "_match_subject_text")

    def __init__(self, ctx: SemanticContext) -> None:
        self.ctx = ctx
        # enlace de tipos nominales: era la pasada 2, y ahora se invoca en el
        # punto donde cada anotacion entra en juego. Asi VE el scope, que es
        # lo que permite que un 'type' declarado dentro de una funcion exista.
        self.types = TypeBinder(ctx)
        # mapa nombre -> Symbol de los locales de la funcion EN CURSO
        # (se publica en ctx.fn_locals para memory_check, pasada 4).
        self.locals: Optional[Dict[str, Symbol]] = None
        # los Symbol (por id) que liga un 'case Nodo.A(x)': son el PAYLOAD
        # mismo, prestado. Cederlos es SEM036 (ver '_borrow_of').
        self._del_patron: set = set()
        # los Symbol (por id) que no se REASIGNAN ('mutable=False') pero cuyo
        # contenido SI se modifica: lo atrapado por un 'catch' (una copia
        # propia: 'c.n = 50' vale) y lo que liga un patron sobre un sujeto
        # que se puede modificar ('k.n = 99' cambia el payload)
        self._writable_bindings: set = set()
        # lo que liga un patron sobre un sujeto que NO se puede modificar (un
        # 'const', algo detras de un 'T ptr'): id -> el motivo del sujeto
        self._pattern_read_only: dict = {}
        # el motivo del sujeto del 'match' en curso (None: se puede modificar)
        self._subject_read_only = None
        # el 'T' del sujeto del 'match' en curso si es un 'T?' (None si no lo
        # es): entonces 'case v' LIGA el contenido en vez de comparar
        self._optional_content: Optional[Type] = None
        # el tipo con que se comparan los patrones del 'match' en curso (el
        # contenido si el sujeto es un 'T?'): una variante de un enum
        # GENERICO tiene que ser de la MISMA instancia
        self._match_subject: Optional[Type] = None
        # las COTAS que ve la declaracion en curso: parametro -> {BoundRef}
        # (las escritas y las implicitas por su receptor), y sus parametros
        # de tipo. Fuera de un generico, vacios. Ver '_bound_env_of'.
        self._bound_env: Dict[str, frozenset] = {}
        self._env_params: frozenset = frozenset()
        # las LAMBDAS abiertas, de fuera hacia dentro (ver '_expr_lambda'): lo
        # que el cuerpo resuelve en un scope ANTERIOR al de la lambda (y que
        # no es global) es una CAPTURA, de solo lectura
        self._lambdas: List[_LambdaFrame] = []
        # FUNCIONES PRESTADAS que aparecen como argumento de una llamada en
        # curso: una lambda o un parametro de tipo 'fn(...) -> R'. Solo valen
        # ahi si el parametro que las recibe esta ESCRITO como tipo funcion
        # ('_mark_function_args'); lo que la llamada no confirma se rechaza
        # al cerrarla (SEM050/SEM051). id(arg) -> arg | parametro que no es
        # funcion (para el mensaje)
        self._fn_args_pending: Dict[int, ast.Expression] = {}
        self._fn_args_ok: set = set()
        self._fn_args_bad: Dict[int, tuple] = {}
        # 'print(a, b, c)' como sentencia: id(ExprStmt) -> el bloque de
        # 'print' de UN argumento que lo reemplaza (ver '_variadic_print').
        # Lo consume quien recorre la lista de sentencias
        # ('_visit_statements'); uno que quede sin consumir es un fallo del
        # compilador y se reporta al terminar (nunca se pierde en silencio).
        self._print_expansions: Dict[int, ast.Block] = {}
        # las globales (por id del VarDecl) cuyo tipo ya enlazo
        # 'bind_global_type', antes de los cuerpos
        self._globals_bound: set = set()
        # la funcion cuya FIRMA se enlaza ahora ('bind_signature'): una
        # anotacion 'Box<U>' en un parametro anota su cota 'Ord'/'Hash' POR
        # INSTANCIA en ella, como el cuerpo (A06)
        self._signature_fn: Optional[ast.FunctionDecl] = None
        # lo que liga un patron (id del Symbol) -> el texto del sujeto de su
        # 'match', para el mensaje de SEM036 (A04); y el del 'match' en curso
        self._pattern_subjects: Dict[int, str] = {}
        self._match_subject_text = ""
        # una anotacion 'Arbol<K, V>' comprueba las cotas de 'Arbol' con el
        # entorno de la declaracion que la escribe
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
        """Cierra el scope actual, invalidando la cache de tipos si hacia falta.

        Un tipo declarado dentro de un bloque deja de existir al salir, pero la
        cache del binder recuerda nombre -> Symbol: sin vaciarla, ese tipo
        seguiria resolviendo en el resto del archivo y sombrearia al global.
        Seria el error mas silencioso posible — el programa compilaria, con el
        tipo equivocado. Solo se paga cuando el scope declaro tipos, que es el
        caso raro.
        """
        if self.ctx.scope.types:
            self.types.invalidate()
        self.ctx.pop_scope()

    def visit_top_level_stmt(self, stmt: ast.Statement) -> None:
        """Statement suelto a nivel de ``Program``: se resuelve contra el
        scope global. Un ``VarDecl``/``ImportBinding`` global ya fue definido
        por la pasada 1 (para permitir referencias hacia adelante); aquí solo
        se validan sus expresiones, sin redefinirlo."""
        cls = stmt.__class__
        if cls is ast.VarDecl:
            self._check_var_init(stmt)
        elif cls is ast.ImportBinding:
            pass  # resuelto por collect (pasada 1)
        else:
            self.visit_stmt(stmt)

    def visit_stmt(self, stmt: ast.Statement) -> None:
        """Despacha ``stmt`` a su handler.

        La tabla cubre TODAS las subclases de ``ast.Statement`` y un test lo
        verifica; si aun así llega una que no está, se reporta en vez de
        saltarla. Un nodo ignorado en silencio significa que nadie resolvió
        sus nombres ni anotó sus tipos, y eso no se nota hasta que el
        programa se ejecuta —fue exactamente lo que pasó con el inicializador
        de ``type_decl``.
        """
        handler = self._stmt_dispatch.get(stmt.__class__)
        if handler is None:
            self._without_handler(stmt, "sentencia")
            return
        handler(stmt)

    def _visit_statements(self, statements: list) -> None:
        """Visita una lista de sentencias y aplica, EN SU SITIO, los
        reemplazos que pidio una sentencia al visitarse: hoy solo el de
        ``print(a, b, c)`` (ver :meth:`_variadic_print`)."""
        for index, stmt in enumerate(statements):
            self.visit_stmt(stmt)
            expanded = self._print_expansions.pop(id(stmt), None)
            if expanded is not None:
                statements[index] = expanded

    def unconsumed_expansions(self) -> None:
        """Un ``print`` variadico cuyo reemplazo nadie aplico: llego por un
        camino que no recorre una lista de sentencias. Seria escribir solo
        el primer argumento en silencio; se reporta como fallo interno."""
        for block in self._print_expansions.values():
            self.ctx.error(SemanticError.MissingHandlerError(
                "'print' con varios argumentos en una posicion que la "
                "resolucion de scopes no reemplazo: es un fallo del "
                "compilador, no del programa",
                line=block.ln, column=block.col,
            ))
        self._print_expansions.clear()

    def _stmt_noop(self, stmt) -> None:
        pass  # break/continue: posicion ya validada por el parser

    def _stmt_block(self, node: ast.Block) -> None:
        self.ctx.push_scope(ScopeKind.BLOCK, f"bloque @{node.ln}")
        self._visit_statements(node.statements)
        self._capacity_overflow(node.statements)
        self._unreachable_after_exit(node.statements)
        self._annotate_drops(node)
        self._pop_scope()

    def visit_expr(self, expr: ast.Expression) -> Optional[Type]:
        handler = self._expr_dispatch.get(expr.__class__)
        if handler is None:
            # sin handler no hay tipo que anotar: se reporta en vez de
            # devolver None en silencio, que dejaria la expresion sin
            # 'restype' dentro del HIR (ver 'visit_stmt').
            self._without_handler(expr, "expresión")
            return None
        restype = handler(expr)
        # anotacion en sitio (mismo patron que typed_ast): el tipo que el
        # visitor ya calculo queda en el arbol para el HIR — costo cero, es
        # un write de atributo sobre informacion que de otro modo se tira.
        expr.restype = restype
        # TEMPORALES. Una llamada o un literal de struct PRODUCEN un valor; si
        # ese valor posee recursos y nadie se queda con el, no lo destruye
        # nadie. Se marca aqui —el unico punto por el que pasan todas las
        # expresiones— y las tres posiciones que SI le dan dueno (binding,
        # asignacion y 'return') lo desmarcan despues. Marcar de mas y quitar
        # es mas seguro que enumerar donde marcar: si aparece una posicion
        # nueva, el valor se destruye de mas... y por eso el desmarcado se
        # prueba (test_temporales.py), en vez de fiarse.
        cls = expr.__class__
        if (cls is ast.Call or cls is ast.StructLiteral) and restype is not None:
            expr.temp_drop = self._destructor_of(restype)
            if expr.temp_drop is None and not _is_pointer(restype):
                # posee sin declarar '__free__' (por sus campos, su payload),
                # o es un 'T': se destruye POR SU TIPO. Antes 'Caja{ r: R{} };'
                # descartado no destruia su 'R' en ningun motor.
                genericos = self._generic_params()
                expr.temp_by_type = (
                    (bool(genericos) and type_service.mentions_param(restype, genericos))
                    or type_service.owns_resources(restype, self.ctx.scope,
                                                   self.ctx.table))
        return restype

    def _expr_restype(self, node) -> Optional[Type]:
        return node.restype
