"""Aridad y argumentos de una llamada, también de métodos y genéricos parciales."""

from __future__ import annotations

from compiler.errors import ASTError, SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind, unwrap
from typing import Optional
from ... import type_service
from ...context import SemanticContext
from ...extensions import format_type
from ...symbol_table import Symbol, SymbolKind
from ..constants import _DEDUCTION_RULE
from ..node_utils import _call_name, _is_null_literal, _text_of
from ..type_utils import _core


def place_root(expr) -> Optional[str]:
    """La variable al principio de la ruta ``expr`` (``c`` en ``c.a[i].b``),
    o ``None`` si no empieza en un nombre."""
    while isinstance(expr, (ast.MemberAccess, ast.Index)):
        expr = expr.obj
    return expr.name if isinstance(expr, ast.Identifier) else None


def _mutable_borrows(args, params) -> list[tuple[str, str]]:
    """Los ``&lugar`` de ``args`` que llegan a un parámetro ``ptr mutable``:
    pares (raíz, ``'&lugar'``)."""
    borrows = []
    for arg, param in zip(args, params, strict=False):
        if not isinstance(arg, ast.AddrOf) or not getattr(arg, "mut", False):
            continue
        ptr = unwrap(param, TypeKind.NULLABLE)
        if ptr is None or ptr.kind is not TypeKind.POINTER or not ptr.mut:
            continue
        root = place_root(arg.operand)
        if root is not None:
            borrows.append((root, f"'&{_text_of(arg.operand)}'"))
    return borrows


def lambda_borrow_conflict(ctx: SemanticContext, name: str,
                           node: ast.Call, borrows: list[tuple[str, str]]) -> None:
    """SEM052: una lambda de esta llamada lee lo que otro argumento (o el
    receptor) presta como ``mutable``. ``borrows`` son pares (raíz,
    texto del préstamo). Solo ve los argumentos: un ``ptr mutable`` ya
    guardado en otra variable lo sigue detectando el runtime (RT001)."""
    if not borrows:
        return
    for arg in node.args:
        if not isinstance(arg, ast.Lambda):
            continue
        for root, written in borrows:
            if root not in arg.captures:
                continue
            ctx.error(SemanticError.LambdaBorrowConflictError(
                f"'{name}' recibe {written}, un préstamo mutable de "
                f"'{root}', y una lambda que lee '{root}': mientras la "
                f"llamada corre, '{name}' puede modificar '{root}' por el "
                "puntero a la vez que la lambda lo lee. Lee antes lo que "
                f"la lambda necesita de '{root}' en otra variable "
                "y que la lambda use esa",
                line=arg.ln, column=arg.col,
            ))
            break


class CallArgumentsMixin:
    ctx: SemanticContext   # lo pone ScopeResolver

    __slots__ = ()

    def _check_call(self, symbol: Symbol, node: ast.Call,
                    arg_types: list[Optional[Type]]) -> Optional[Type]:
        """Valida una llamada resuelta a ``symbol``: liga sus argumentos de tipo,
        comprueba aridad (``SEM008``), tipos (``AST006``) y cotas, y devuelve
        el retorno sustituido. Un argumento de tipo desconocido pasa."""
        expected = symbol.param_types
        if expected is None:
            return symbol.type
        self._mark_function_args(
            node, expected,
            "host" if symbol.prototype else
            "variant" if symbol.kind is SymbolKind.ENUM_ITEM else "")
        mapa, origins, failed = self._bind_generic(symbol, node, arg_types)
        if failed:
            # la deducción falló (AST007): solo queda comprobar la aridad
            if len(node.args) != len(expected):
                self.ctx.error(SemanticError.CallArityError(
                    f"'{symbol.name}' espera {len(expected)} argumento(s), "
                    f"recibe {len(node.args)}",
                    line=node.ln, column=node.col,
                ))
            return None
        unbound = self._missing_type_arguments(symbol, node, mapa)
        if unbound:
            return self._check_partial_call(symbol, node, mapa, unbound,
                                            arg_types)
        retorno = type_service.substitute(symbol.type, mapa) if mapa \
            else symbol.type
        if mapa:
            expected = tuple(type_service.substitute(t, mapa) for t in expected)
            self._check_bounds(symbol, mapa, node, _call_name(node, symbol),
                               origins)
            self._record_instance(symbol, mapa, node)
        self._check_args(symbol.name, node, expected, arg_types)
        return retorno

    def _missing_type_arguments(self, symbol: Symbol, node: ast.Call,
                                mapa: dict) -> frozenset:
        """Los parámetros de tipo que la firma usa y la llamada no escribió ni
        se dedujeron; vacío si no falta ninguno."""
        if not symbol.type_params or node.type_args:
            return frozenset()
        unbound = frozenset(p for p in symbol.type_params if p not in mapa)
        if not unbound:
            return frozenset()
        firma = tuple(symbol.param_types or ()) + (symbol.type,)
        if not any(type_service.mentions_param(t, unbound) for t in firma):
            return frozenset()
        return unbound

    def _check_partial_call(self, symbol: Symbol, node: ast.Call, mapa: dict,
                            unbound: frozenset,
                            arg_types: list) -> Optional[Type]:
        """Un solo ``AST007`` con los argumentos de tipo que no se pudieron
        deducir y por qué; los argumentos que no dependen de ellos se siguen
        comprobando."""
        name = _call_name(node, symbol)
        params = symbol.param_types or ()
        reasons = [self._undeduced_reason(param, params, symbol.type, node,
                                          arg_types)
                   for param in sorted(unbound, key=symbol.type_params.index)]
        written = ", ".join(format_type(mapa[p]) if p in mapa else p
                            for p in symbol.type_params)
        self.ctx.error(ASTError.CannotInferTypeError(
            f"no se pueden deducir los argumentos de tipo de '{name}' "
            f"(<{', '.join(symbol.type_params)}>): {'; '.join(reasons)}. "
            f"Escribelos TODOS en la llamada: '{name}<{written}>(...)' con los "
            f"tipos concretos. {_DEDUCTION_RULE}",
            line=node.ln, column=node.col,
        ))
        if len(node.args) != len(params):
            self.ctx.error(SemanticError.CallArityError(
                f"'{symbol.name}' espera {len(params)} argumento(s), "
                f"recibe {len(node.args)}",
                line=node.ln, column=node.col,
            ))
            return None
        known = frozenset(i for i, t in enumerate(params)
                          if not type_service.mentions_param(t, unbound))
        expected = tuple(type_service.substitute(t, mapa) if mapa else t
                         for t in params)
        self._check_args(symbol.name, node, expected, arg_types, only=known)
        if type_service.mentions_param(symbol.type, unbound):
            return None
        return type_service.substitute(symbol.type, mapa) if mapa \
            else symbol.type

    def _bind_method_params(self, method: Symbol, node: ast.Call, mapa: dict,
                            origins: dict, arg_types: list,
                            name: str) -> bool:
        """Liga en ``mapa``/``origins`` los parámetros de tipo propios de un
        método genérico (``fn map<U>`` en ``@impl Caja<T>``), escritos o
        deducidos. ``False`` si la deducción falló (``AST007`` ya dicho)."""
        own = method.type_params
        written = self.types.bind_call(node, method)
        if not own:
            return True     # 'v.push<int>(1)' ya es SEM027
        if written:
            mapa.update(zip(own, written))
            return True
        declared = tuple(method.param_types or ())[1:]
        deduced, deduced_origins, failed = self._deduce(
            own, declared, node, arg_types, name)
        if failed:
            return False
        mapa.update(deduced)
        origins.update(deduced_origins)
        missing = [p for p in own if p not in mapa and (
            type_service.mentions_param(method.type, frozenset({p}))
            or any(type_service.mentions_param(t, frozenset({p}))
                   for t in declared))]
        if missing:
            reasons = [self._undeduced_reason(p, declared, method.type, node,
                                              arg_types) for p in missing]
            self.ctx.error(ASTError.CannotInferTypeError(
                f"no se pueden deducir los argumentos de tipo del metodo "
                f"'{name}' (<{', '.join(own)}>): {'; '.join(reasons)}. "
                f"Escribelos TODOS en la llamada: '{name}<...>(...)'. "
                f"{_DEDUCTION_RULE}",
                line=node.ln, column=node.col,
            ))
        return True

    def _check_method_args(self, name: str, node: ast.Call, method: Symbol,
                           declared: tuple, mapa: dict,
                           arg_types: list) -> None:
        """Aridad (``SEM008``) y tipo (``AST006``) de los argumentos de
        ``x.metodo(...)``, sin el receptor; no compara un parámetro que nombra
        un parámetro de tipo sin ligar."""
        if len(node.args) != len(declared):
            self.ctx.error(SemanticError.CallArityError(
                f"'{name}' espera {len(declared)} argumento(s), "
                f"recibe {len(node.args)}",
                line=node.ln, column=node.col,
            ))
            return
        receptor = _core(method.param_types[0]) if method.param_types else None
        propios = {a.name for a in (receptor.args if receptor is not None
                                    and receptor.kind is TypeKind.NOMINAL
                                    else ())
                   if a.kind is TypeKind.NOMINAL and not a.args and a.name}
        # y los propios del método que no se dedujeron
        propios |= set(method.type_params or ())
        sin_ligar = frozenset(propios - set(mapa or {}))
        for index, (arg, declarado, arg_type) in enumerate(
                zip(node.args, declared, arg_types), start=1):
            if type_service.mentions_param(declarado, sin_ligar):
                continue
            esperado = type_service.substitute(declarado, mapa) if mapa \
                    else declarado
            ln = getattr(arg, "ln", node.ln)
            col = getattr(arg, "col", node.col)
            if _is_null_literal(arg):
                if not type_service.unify_literal_null(esperado):
                    self.ctx.error(ASTError.TypeMismatchError(
                        f"argumento {index} de '{name}': 'null' no es "
                        f"asignable a '{esperado!r}' (no es nullable)",
                        line=ln, column=col,
                    ))
            elif not self._accepts_value(
                    esperado, arg, arg_type,
                    lambda e, i=index - 1: node.args.__setitem__(i, e)):
                self.ctx.error(ASTError.TypeMismatchError(
                    f"argumento {index} de '{name}': se esperaba "
                    f"'{esperado!r}', se encontró '{arg_type!r}'"
                    f"{self._suggestion(esperado, arg_type)}",
                    line=ln, column=col,
                ))

    def _check_args(self, name: str, node: ast.Call, expected,
                    arg_types: list, only: Optional[frozenset] = None) -> None:
        """Aridad y cada argumento contra su parámetro ya sustituido, también
        su transferencia. Llamada directa y a través de un valor la comparten.

        ``only`` (índices desde 0) limita los argumentos comprobados y omite la aridad.
        """
        if only is None and len(node.args) != len(expected):
            self.ctx.error(SemanticError.CallArityError(
                f"'{name}' espera {len(expected)} argumento(s), "
                f"recibe {len(node.args)}",
                line=node.ln, column=node.col,
            ))
            return
        for index, (arg, param_type, arg_type) in enumerate(
                zip(node.args, expected, arg_types), start=1):
            if only is not None and index - 1 not in only:
                continue
            ln = getattr(arg, "ln", node.ln)
            col = getattr(arg, "col", node.col)
            if _is_null_literal(arg):
                if not type_service.unify_literal_null(param_type):
                    self.ctx.error(ASTError.TypeMismatchError(
                        f"argumento {index} de '{name}': 'null' no es "
                        f"asignable a '{param_type!r}' (no es nullable)",
                        line=ln, column=col,
                    ))
            elif not self._accepts_value(
                    param_type, arg, arg_type,
                    lambda e, i=index - 1: node.args.__setitem__(i, e)):
                self.ctx.error(ASTError.TypeMismatchError(
                    f"argumento {index} de '{name}': se esperaba "
                    f"'{param_type!r}', se encontró '{arg_type!r}'"
                    f"{self._suggestion(param_type, arg_type)}",
                    line=ln, column=col,
                ))
            else:
                # sustituido: un 'T' instanciado con destructor también exige 'move'
                self._transferred_argument(name, index, arg, param_type)
        if only is None:
            lambda_borrow_conflict(
                self.ctx, name, node, _mutable_borrows(node.args, expected))
