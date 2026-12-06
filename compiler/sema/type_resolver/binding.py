"""Enlazar los tipos escritos: anotaciones, retornos, sizeof, literales, llamadas y casts."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind, core_nominal_name, nullable_of, pointer_of
from compiler.parse.typed_ast import resolve_type_expr
from typing import Optional
from .. import type_service
from ..hooks import HookKind
from ..symbol_table import Symbol


class TypeBindingMixin:
    """Enlace de las anotaciones, ``sizeof``, literales, llamadas y casts."""

    __slots__ = ()

    def bind(self, node) -> None:
        """Canonicaliza el ``restype`` de una variable, parámetro o campo.

        Rechaza ``void`` (``InvalidValueTypeError``): no es el tipo de ningún
        valor. Para retornos, :meth:`bind_return`.
        """
        node.restype = self._check_type(node.restype, node.ln, node.col)
        if node.restype is not None and node.restype.kind is TypeKind.VOID:
            self.ctx.error(SemanticError.InvalidValueTypeError(
                "'void' significa \"no hay valor\": no puede ser el tipo de "
                f"'{getattr(node, 'name', '?')}'. Solo es valido como tipo de "
                "retorno",
                line=node.ln, column=node.col,
            ))

    def bind_return(self, node: ast.FunctionDecl) -> None:
        """Canonicaliza el tipo de retorno de ``node``."""
        node.return_restype = self._check_type(
            node.return_restype, node.ln, node.col)

    def bind_sizeof(self, node: ast.SizeofExpr) -> None:
        """``sizeof(X)``: resuelve qué se mide y enlaza su ``__sizeof__``.

        ``X`` nombra un tipo o, si no lo es, un valor (el tipo de ``a``). El
        tipo medido, canónico, va a ``node.medido``; ``node.type`` sigue
        siendo lo escrito.
        """
        # el restype de sizeof es 'int': lo medido sale del TypeExpr escrito
        inner = node.type
        while isinstance(inner, (ast.PointerTypeExpr, ast.NullableTypeExpr)):
            inner = inner.inner
        if not isinstance(inner, ast.NominalTypeExpr):
            node.medido = resolve_type_expr(node.type)
            return

        result = type_service.lookup_type_path(inner.name, self.ctx.scope)
        if result.status is type_service.TypeLookup.OK:
            medido = resolve_type_expr(node.type)
            canonical = type_service.canonical_name(result.symbol, inner.name)
            node.medido = self._recanonicalize(medido, canonical)
            node.hook = self.ctx.table.lookup_hook(canonical, HookKind.SIZEOF)
            return
        if result.status is type_service.TypeLookup.OPAQUE:
            return  # librería que no cargó: ya se reportó en el '#import'

        valor = self.ctx.scope.resolve_value(inner.name)
        if valor is None or valor.type is None:
            # ni tipo ni valor: el error útil es el de tipo
            self._check_nominal(inner.name, node.ln, node.col)
            return
        # la tabla guarda el tipo tal como se escribió; el hook va por el canónico
        node.medido = type_service.canonical(
            self._wrap(valor.type, node.type), self.ctx.scope)
        nucleo = core_nominal_name(node.medido)
        if nucleo is not None:
            node.hook = self.ctx.table.lookup_hook(nucleo, HookKind.SIZEOF)

    @staticmethod
    def _recanonicalize(t: Optional[Type], canonical: str) -> Optional[Type]:
        """Reescribe el núcleo nominal de ``t`` con ``canonical``, conservando
        los envoltorios."""
        if t is None:
            return None
        if t.kind is TypeKind.NOMINAL:
            return Type(TypeKind.NOMINAL, name=canonical, args=t.args)
        if t.inner is None:
            return t
        return Type(t.kind, name=t.name, mut=t.mut, args=t.args,
                    inner=_binder.TypeBinder._recanonicalize(t.inner, canonical))

    @staticmethod
    def _wrap(t: Type, escrito: ast.TypeExpr) -> Type:
        """Aplica a ``t`` los sufijos escritos sobre el nombre (``sizeof(a ptr)``)."""
        sufijos = []
        cur = escrito
        while isinstance(cur, (ast.PointerTypeExpr, ast.NullableTypeExpr)):
            sufijos.append(cur)
            cur = cur.inner
        for suf in reversed(sufijos):
            t = (pointer_of(t, mut=suf.mutable)
                 if isinstance(suf, ast.PointerTypeExpr) else nullable_of(t))
        return t

    def bind_struct_literal(self, node: ast.StructLiteral,
                            symbol: Symbol) -> None:
        """``Caja<int>{...}``: canonicaliza el nominal del literal y valida sus
        argumentos de tipo con las mismas reglas que una anotación.

        ``symbol`` ya lo resolvió el llamador.
        """
        t = node.restype
        if t is None or t.kind is not TypeKind.NOMINAL:
            return
        args = tuple(self._check_type(a, node.ln, node.col) or a
                     for a in t.args)
        self._check_arity(symbol, args, node.ln, node.col)
        self._no_void_argument(symbol.name, args, node.ln, node.col)
        self._check_bounds(symbol, args, node.ln, node.col)
        canonical = type_service.canonical_name(symbol, t.name)
        if canonical != t.name or args != t.args:
            node.type_name = canonical
            node.restype = Type(TypeKind.NOMINAL, name=canonical, args=args)

    def bind_call(self, node: ast.Call, symbol: Symbol) -> tuple:
        """``make<int>(4)``: valida y canonicaliza los argumentos de tipo de
        una llamada; devuelve los tipos resueltos (vacío si no escribió ninguno)."""
        if not node.type_args:
            return ()
        args = tuple(self._check_type(resolve_type_expr(a), node.ln, node.col)
                     or resolve_type_expr(a) for a in node.type_args)
        self._check_arity(symbol, args, node.ln, node.col)
        self._no_void_argument(symbol.name, args, node.ln, node.col)
        return args

    def bind_cast(self, node: ast.CastExpr) -> None:
        """``cast<T>(x)``: valida que ``T`` exista y canonicaliza el destino.

        Buscar la conversión es de la resolución, que conoce el tipo del valor.
        """
        t = node.restype
        if t is None:
            return
        if t.kind is not TypeKind.NOMINAL:
            # primitivo o envuelto: se valida sin canonicalizar
            self._check_type(t, node.ln, node.col)
            return
        symbol = self._check_nominal(t.name, node.ln, node.col)
        if symbol is None:
            return  # inexistente u opaco: ya reportado
        canonical = type_service.canonical_name(symbol, t.name)
        if canonical != t.name:
            node.restype = Type(TypeKind.NOMINAL, name=canonical)


from . import binder as _binder  # noqa: E402  (al final: el ciclo se cierra con el módulo ya completo)
