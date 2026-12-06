"""Comprobar un tipo escrito: void, funciones, cotas, aridad y nominales."""

from __future__ import annotations

from compiler.errors import ASTError, SemanticError
from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional
from .. import type_service
from ..extensions import format_type
from ..symbol_table import Symbol


class TypeChecksMixin:
    """Comprobaciones de un tipo escrito: nominal, función, aridad, cotas y ``void``."""

    __slots__ = ()

    def check_type(self, t: Optional[Type], ln: int,
                   col: int) -> Optional[Type]:
        """Valida y canonicaliza un tipo que no cuelga de un nodo con
        ``restype`` (el payload de una variante de ``enum``)."""
        return self._check_type(t, ln, col)

    def _check_type(self, t: Optional[Type], ln: int,
                    col: int) -> Optional[Type]:
        """Valida el núcleo nominal de ``t`` y devuelve el tipo canonicalizado.

        Reconstruye los envoltorios solo si algo cambia; si no, devuelve ``t``.
        """
        # 'error' puede ir solo (inner None)
        wrappers = []
        core = t
        while core is not None and core.kind in (
            TypeKind.POINTER, TypeKind.NULLABLE, TypeKind.ERROR,
        ):
            wrappers.append(core)
            core = core.inner
        if core is not None and core.kind is TypeKind.FUNCTION:
            return self._rewrap(
                self._check_function(core, ln, col), core, t, wrappers)
        if core is None or core.kind is not TypeKind.NOMINAL:
            return t

        symbol = self._check_nominal(core.name, ln, col)
        if symbol is None:
            return t  # inexistente u opaco: ya reportado

        args = tuple(self._check_type(a, ln, col) or a for a in core.args)
        self._check_arity(symbol, args, ln, col)
        self._no_void_argument(symbol.name, args, ln, col)
        self._check_bounds(symbol, args, ln, col)

        canonical = type_service.canonical_name(symbol, core.name)
        if canonical == core.name and args == core.args:
            return t

        rebuilt = Type(TypeKind.NOMINAL, name=canonical, args=args)
        for wrapper in reversed(wrappers):
            rebuilt = Type(wrapper.kind, name=wrapper.name, inner=rebuilt,
                           mut=wrapper.mut)
        return rebuilt

    def _check_function(self, t: Type, ln: int, col: int) -> Type:
        """Valida y canonicaliza parámetros y retorno de un tipo función;
        ``void`` solo vale como retorno."""
        params = []
        for p in t.args:
            if p.kind is TypeKind.VOID:
                self.ctx.error(SemanticError.InvalidValueTypeError(
                    "'void' significa \"no hay valor\": no puede ser el tipo "
                    f"de un parametro de '{format_type(t)}'. Una funcion sin "
                    "parametros se escribe 'fn() -> ...'",
                    line=ln, column=col,
                ))
            params.append(self._check_type(p, ln, col) or p)
        ret = self._check_type(t.inner, ln, col) or t.inner
        if ret is t.inner and all(x is y for x, y in zip(params, t.args)):
            return t
        return Type(TypeKind.FUNCTION, inner=ret, args=tuple(params))

    @staticmethod
    def _rewrap(rebuilt: Type, original: Type, t: Type,
                           wrappers) -> Type:
        """Reconstruye la cadena ``ptr``/``?``/``error`` alrededor de un
        núcleo que cambió."""
        if rebuilt is original:
            return t
        for wrapper in reversed(wrappers):
            rebuilt = Type(wrapper.kind, name=wrapper.name, inner=rebuilt,
                         mut=wrapper.mut)
        return rebuilt

    def _no_void_argument(self, name: str, args, ln: int, col: int) -> None:
        """``Vector<void>``: un argumento de tipo ``void`` es SEM025 (``void
        ptr`` sí vale)."""
        for index, arg in enumerate(args, start=1):
            if arg is not None and arg.kind is TypeKind.VOID:
                self.ctx.error(SemanticError.InvalidValueTypeError(
                    f"'void' significa \"no hay valor\": no puede ser el "
                    f"argumento de tipo {index} de '{name}', que nombra el tipo "
                    "de unos valores",
                    line=ln, column=col,
                ))

    def _check_bounds(self, symbol, args, ln: int, col: int) -> None:
        """Las cotas de un tipo genérico usado con ``args``; solo si la aridad
        es la suya (si no, ``SEM027`` ya lo dijo)."""
        if self.bound_check is None or not symbol.type_bounds \
                or len(args) != len(symbol.type_params):
            return
        self.bound_check(symbol, args, ln, col)

    def _check_arity(self, symbol, args, ln: int, col: int) -> None:
        """El uso de un genérico trae tantos argumentos como parámetros declara (``SEM027``)."""
        esperados = len(symbol.type_params)
        if esperados == len(args):
            return
        if esperados == 0:
            self.ctx.error(SemanticError.TypeArityError(
                f"'{symbol.name}' no es un tipo generico: no admite argumentos "
                f"de tipo, y se le pasaron {len(args)}",
                line=ln, column=col))
            return
        firma = f"{symbol.name}<{', '.join(symbol.type_params)}>"
        self.ctx.error(SemanticError.TypeArityError(
            f"'{symbol.name}' declara {esperados} parametro(s) de tipo "
            f"({firma}) y se usa con {len(args)}",
            line=ln, column=col))

    def _check_nominal(self, name: str, ln: int, col: int) -> Optional[Symbol]:
        """El Symbol del tipo ``name``, o ``None`` (reportando el error).

        Solo se cachean los válidos: cada uso inválido se reporta en su posición.
        """
        cached = self.seen.get(name)
        if cached is not None:
            return cached

        result = type_service.lookup_type_path(name, self.ctx.scope)
        status = result.status

        if status is type_service.TypeLookup.OK:
            self.seen[name] = result.symbol
            return result.symbol
        if status is type_service.TypeLookup.OPAQUE:
            # la librería no cargó y ya se reportó en el '#import'
            return None

        self.ctx.error(self._describe(result, name, ln, col))
        return None

    @staticmethod
    def _describe(result, name: str, ln: int, col: int):
        """El diagnóstico concreto de un tipo que no resolvió."""
        status = result.status
        if status is type_service.TypeLookup.NO_MEMBER:
            detail = (f" (tipos disponibles: {', '.join(result.available)})"
                      if result.available else "")
            return SemanticError.UnknownLibraryMemberError(
                f"'{result.owner}' no publica el tipo '{result.missing}'{detail}",
                line=ln, column=col,
            )
        if status is type_service.TypeLookup.NOT_A_TYPE:
            return ASTError.UnknownTypeError(
                f"'{name}' no nombra un tipo: '{result.missing}' de "
                f"'{result.owner}' es {result.symbol.kind.name.lower()}",
                line=ln, column=col,
            )
        if "." in name:
            return ASTError.UnknownTypeError(
                f"el tipo '{name}' no está declarado: '{result.missing}' no es "
                "un módulo importado en este scope",
                line=ln, column=col,
            )
        return ASTError.UnknownTypeError(
            f"el tipo '{name}' no está declarado (struct/enum/type)",
            line=ln, column=col,
        )
