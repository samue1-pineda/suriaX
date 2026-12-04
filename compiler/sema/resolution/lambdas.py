"""Lambdas y funciones como valores: capturas, dónde vale una lambda y los
 parámetros de tipo función que no escapan.

Parte de la resolución de scopes: un mixin de
``resolver.ScopeResolver``, que comparte su estado (``self.ctx``,
``self.locals``...). Movido sin cambios desde ``scope_resolver.py``.
"""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind, function_of
from typing import Optional
from ..extensions import format_type
from ..symbol_table import ScopeKind, Symbol, SymbolKind
from .constants import _UNKNOWN_PARAM, _VOID
from .node_utils import _captured_reason, _text_of
from .records import _LambdaFrame


class LambdasMixin:
    __slots__ = ()

    # ------------------------------------------------------------------ #
    # lambdas y funciones prestadas
    # ------------------------------------------------------------------ #
    def _expr_lambda(self, node: ast.Lambda) -> Optional[Type]:
        """``lambda (A a) -> R: e`` / ``lambda (A a) -> R { ... }``.

        Su tipo es ``fn(A) -> R``, con lo ESCRITO (sin inferencia), y se
        comprueba contra el parametro que la recibe como una funcion con
        nombre: aridad, tipos exactos, sin conversiones, y si el parametro es
        generico la lambda participa en la deduccion con sus tipos.

        El cuerpo se resuelve como el de una funcion, en un scope propio que
        cuelga del de la llamada: un nombre resuelve primero a sus parametros
        y a sus locales, y despues al ENTORNO. Lo que lee del entorno (un
        local o un parametro de la funcion que la contiene) es una CAPTURA de
        solo lectura (ver :meth:`_capture_of`). ``return`` devuelve de la
        lambda; ``break``/``continue`` no la cruzan (lo dice el parser).

        Donde puede aparecer lo decide la llamada que la contiene
        (:meth:`_call_with_hint`): fuera de un argumento es ``SEM050`` aqui
        mismo, y el cuerpo se resuelve igual para no esconder sus errores."""
        ctx = self.ctx
        if id(node) not in self._fn_args_pending:
            self._lambda_out_of_place(node, None)
        for p in node.params:
            self.types.bind(p)
        self.types.bind_return(node)
        outer_locals = self.locals
        self.locals = {}
        ctx.fn_locals[id(node)] = self.locals
        scope = ctx.push_scope(ScopeKind.FUNCTION, f"lambda @{node.ln}:{node.col}")
        frame = _LambdaFrame(node, scope.sid)
        self._declare_params(node.params, scope)
        self._lambdas.append(frame)
        try:
            # como en una funcion, el cuerpo comparte el scope de los
            # parametros: sus drops se anotan aqui
            self._visit_statements(node.body.statements)
            self._capacity_overflow(node.body.statements)
            self._unreachable_after_exit(node.body.statements)
            self._annotate_drops(node.body)
        finally:
            self._lambdas.pop()
            self._pop_scope()
            self.locals = outer_locals
        node.captures = frame.captures
        if any(p.restype is None for p in node.params) \
                or node.return_restype is None:
            return None
        return function_of(tuple(p.restype for p in node.params),
                           node.return_restype)

    def _capture_of(self, symbol: Optional[Symbol], name: str,
                    record: bool = True) -> Optional[_LambdaFrame]:
        """La lambda MAS EXTERNA que captura ``symbol``, o ``None`` si no es
        una captura (no hay lambda abierta, es suyo o es global).

        Una captura es un local o un parametro de una funcion (o de una
        lambda) de FUERA. Una global no: la ve igual cualquier funcion, y una
        lambda no la "lleva" consigo. Con ``record`` la anota en cada lambda
        que la cruza (una lambda dentro de otra captura a traves de ella)."""
        if not self._lambdas or symbol is None \
                or symbol.kind not in (SymbolKind.VAR, SymbolKind.PARAM) \
                or symbol.scope_id == 0:
            return None
        outermost = None
        for frame in self._lambdas:
            if symbol.scope_id < frame.sid:
                if outermost is None:
                    outermost = frame
                if record and name not in frame.captures:
                    frame.captures.append(name)
        return outermost

    def _captured_root(self, expr):
        """``(nombre, lambda)`` si la RAIZ de la ruta ``expr`` (``c`` en
        ``c.a[i].b``) es una captura, o ``None``."""
        root = expr
        while isinstance(root, (ast.MemberAccess, ast.Index)):
            root = root.obj
        if not isinstance(root, ast.Identifier):
            return None
        frame = self._capture_of(self.ctx.scope.resolve_value(root.name),
                                 root.name, record=False)
        return (root.name, frame) if frame is not None else None

    def _captured_read_only(self, expr, action: str, node) -> bool:
        """SEM003: ``action`` (mover, liberar) algo cuya raiz captura una
        lambda. ``True`` si se reporto."""
        captured = self._captured_root(expr)
        if captured is None:
            return False
        name, frame = captured
        self.ctx.error(SemanticError.ImmutableAssignmentError(
            f"{action} '{_text_of(expr)}' no se puede: "
            f"{_captured_reason(name, frame)}",
            line=node.ln, column=node.col,
        ))
        return True

    def _borrowed_function(self, symbol: Optional[Symbol]) -> bool:
        """¿``symbol`` es un parametro de tipo ``fn(...) -> R`` (de una
        funcion o de una lambda)? Es PRESTADO: puede ser una lambda que lee
        los locales de quien llama, asi que solo se llama o se pasa a otro
        parametro de tipo funcion (ver :meth:`_function_parameter_escapes`)."""
        return symbol is not None and symbol.kind is SymbolKind.PARAM \
            and symbol.type is not None and symbol.type.kind is TypeKind.FUNCTION

    def _pending_function_arg(self, arg) -> bool:
        """¿``arg`` es una funcion PRESTADA que solo vale si el parametro
        que la recibe esta escrito como tipo funcion?"""
        if arg.__class__ is ast.Lambda:
            return True
        return arg.__class__ is ast.Identifier and self._borrowed_function(
            self.ctx.scope.resolve_value(arg.name))

    def _mark_function_args(self, node: ast.Call, declared,
                            keeps: str = "") -> None:
        """Confirma (o descarta) las funciones prestadas que ``node`` pasa,
        con los parametros DECLARADOS (antes de sustituir los genericos: un
        ``T`` instanciado con un tipo funcion sigue siendo un ``T``, que el
        cuerpo puede guardar). ``keeps`` dice por que el llamado se quedaria
        con ella aunque el parametro sea un tipo funcion: ``"host"`` (un
        prototipo, cuyo cuerpo pone el host) o ``"variant"`` (una variante de
        enum: su "parametro" es el payload que guarda)."""
        if not self._fn_args_pending:
            return
        for arg, param in zip(node.args, declared or ()):
            if id(arg) not in self._fn_args_pending:
                continue
            if not keeps and param is not None \
                    and param.kind is TypeKind.FUNCTION:
                self._fn_args_ok.add(id(arg))
            else:
                self._fn_args_bad[id(arg)] = (param, keeps)

    def _check_function_args(self, node: ast.Call, pending: list,
                             mark: int) -> None:
        """Al cerrar la llamada: cada funcion prestada que paso tiene que
        haber caido en un parametro escrito como ``fn(...) -> R``."""
        for arg in pending:
            self._fn_args_pending.pop(id(arg), None)
            if id(arg) in self._fn_args_ok:
                self._fn_args_ok.discard(id(arg))
                continue
            known = id(arg) in self._fn_args_bad
            param, keeps = self._fn_args_bad.pop(id(arg), (None, ""))
            if not known and any(
                    e.code == "SEM008" and (e.line, e.column) == (node.ln, node.col)
                    for e in self.ctx.errors[mark:]):
                continue    # aridad: el argumento no tiene parametro, ya se dijo
            if not known:
                param = _UNKNOWN_PARAM
            if arg.__class__ is ast.Lambda:
                self._lambda_out_of_place(arg, param, keeps)
            else:
                self._function_parameter_escapes(arg, param, keeps)

    def _lambda_out_of_place(self, node: ast.Lambda, param,
                             keeps: str = "") -> None:
        """SEM050: una lambda fuera del UNICO sitio donde vale."""
        if keeps == "variant":
            where = "la recibe una VARIANTE de enum, que la guarda en su valor"
        elif keeps == "host":
            where = ("el que la recibe es un PROTOTIPO: su cuerpo lo pone el "
                     "host, que podria guardarla")
        elif param is None:
            where = "aqui no es el argumento de una llamada"
        elif param is _UNKNOWN_PARAM:
            where = ("aqui no se puede comprobar que el parametro que la "
                     "recibe sea de tipo funcion (un hook, un 'print')")
        else:
            where = (f"el parametro que la recibe es de tipo "
                     f"'{format_type(param)}', no un tipo funcion escrito "
                     "('fn(...) -> R'), y podria guardarla")
        self.ctx.error(SemanticError.LambdaOutOfPlaceError(
            "una lambda solo puede ser el ARGUMENTO de una llamada cuyo "
            f"parametro esta escrito como 'fn(...) -> R', y {where}. Asi no "
            "escapa: lee los locales de quien la escribe, que siguen vivos "
            "mientras dura la llamada, y nada mas. Para guardarla, devolverla "
            "o compararla, escribe una funcion con nombre "
            "('fn nombre(...) -> R { ... }') y usa su nombre",
            line=node.ln, column=node.col,
        ))

    def _function_parameter_escapes(self, node: ast.Identifier, param,
                                    keeps: str = "") -> None:
        """SEM051: un parametro de tipo funcion usado de otra forma que
        llamarlo o pasarlo a otro parametro de tipo funcion."""
        if keeps == "variant":
            where = "aqui se guarda en una VARIANTE de enum"
        elif keeps == "host":
            where = ("aqui se pasa a un PROTOTIPO, cuyo cuerpo lo pone el host "
                     "y podria guardarlo")
        elif param is None or param is _UNKNOWN_PARAM:
            where = "aqui se usaria como un valor"
        else:
            where = (f"aqui se pasa a un parametro de tipo "
                     f"'{format_type(param)}', que podria guardarlo")
        self.ctx.error(SemanticError.FunctionParameterEscapeError(
            f"'{node.name}' es un parametro de tipo funcion: es PRESTADO "
            "(puede ser una lambda que lee los locales de quien llama) y solo "
            f"se llama ('{node.name}(...)') o se pasa a otro parametro de tipo "
            f"funcion; {where} (guardarlo, devolverlo, compararlo o escribirlo "
            "lo sacaria de la llamada). Para guardar una funcion que recibes, "
            "declara el parametro '(fn(...) -> R)?': ese no admite lambdas y "
            "si se puede guardar",
            line=node.ln, column=node.col,
        ))

    def _function_value(self, symbol: Symbol, written: str,
                       node) -> Optional[Type]:
        """El tipo ``fn(...) -> R`` de una funcion nombrada como VALOR, o
        ``None`` (con ``SEM044``) si esa funcion no puede serlo.

        Solo una funcion CON cuerpo y SIN parametros de tipo: un prototipo no
        tiene una funcion del programa que entregar (su cuerpo lo pone el host
        o un ``#extern``, distinto en cada motor), y una generica necesitaria
        que el valor llevara sus tipos, cosa que el HIR no transporta."""
        if symbol.prototype:
            self.ctx.error(SemanticError.InvalidFunctionValueError(
                f"'{written}' es un PROTOTIPO (se declara sin cuerpo: lo pone "
                "el host o un '#extern') y no se puede usar como valor. Para "
                "pasarla, envuelvela en una funcion con cuerpo que la llame",
                line=node.ln, column=node.col,
            ))
            return None
        if symbol.type_params:
            self.ctx.error(SemanticError.InvalidFunctionValueError(
                f"'{written}' es GENERICA "
                f"(<{', '.join(symbol.type_params)}>) y todavia no se puede "
                "usar como valor, ni instanciada. Envuelvela en una funcion "
                "con los tipos escritos que la llame, y usa esa",
                line=node.ln, column=node.col,
            ))
            return None
        if symbol.param_types is None:
            return symbol.type
        return function_of(symbol.param_types, symbol.type or _VOID)
