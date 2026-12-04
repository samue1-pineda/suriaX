"""Comprobar un tipo escrito: void, funciones, cotas, aridad y nominales."""

from __future__ import annotations

from compiler.errors import ASTError, SemanticError
from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional
from .. import type_service
from ..extensions import format_type
from ..symbol_table import Symbol


class TypeChecksMixin:
    __slots__ = ()

    def check_type(self, t: Optional[Type], ln: int,
                   col: int) -> Optional[Type]:
        """Valida y canonicaliza un tipo escrito en una posicion que no es una
        declaracion con nombre — hoy, el payload de una variante de ``enum``.

        Envoltorio publico de la misma regla que usan las anotaciones: el
        payload son tipos del usuario y tienen que validarse igual, pero no
        cuelgan de un nodo con ``restype``, asi que ``bind`` no sirve.
        """
        return self._check_type(t, ln, col)

    def _check_type(self, t: Optional[Type], ln: int,
                    col: int) -> Optional[Type]:
        """Valida el núcleo nominal de ``t`` y devuelve el tipo CANONICALIZADO.

        Devolver el tipo (en vez de solo validarlo) es lo que hace usable un
        tipo de librería escrito cualificado: ``var point.Point p`` se
        escribe con el nombre del módulo, pero la librería declaró su struct
        como ``Point`` y bajo ESE nombre registró sus hooks y el tipo de
        retorno de sus funciones. Sin la reescritura, ``point.Point`` y
        ``Point`` son dos nominales distintos que nunca unifican (AST006 al
        inicializar con ``point.build(...)``). Es la misma canonicalización
        que ya hacían ``cast<T>`` y ``sizeof``, aplicada también a las
        anotaciones corrientes.

        ``Type`` es frozen: la reescritura RECONSTRUYE la cadena de
        envoltorios (``ptr``/``?``/``error``), y solo cuando el nombre
        cambia — el caso común (nominal simple o tipo primitivo) devuelve el
        mismo objeto sin asignar nada.
        """
        # desenvuelve ptr/?/error hasta el nucleo; solo NOMINAL requiere enlace.
        # ('error' puede ir solo -> inner None, sin nada que enlazar.)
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
            return t  # inexistente u opaco: ya reportado (o silenciado)

        # los ARGUMENTOS de un generico son tipos como cualquier otro: se
        # validan y canonicalizan igual (un 'Vector<point.Point>' tiene que
        # quedar como 'Vector<Point>' o no unificaria con nada).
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
        """Un tipo funcion: cada parametro y el retorno se validan y
        canonicalizan como cualquier anotacion (``fn(point.Point) -> int``
        tiene que unificar con el ``fn(Point) -> int`` de una funcion de la
        libreria).

        ``void`` vale como retorno y no como parametro, por lo mismo que en
        una firma: un parametro es un VALOR que se recibe."""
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
        nucleo que cambio (``(fn(dt.int8) -> int)?``)."""
        if rebuilt is original:
            return t
        for wrapper in reversed(wrappers):
            rebuilt = Type(wrapper.kind, name=wrapper.name, inner=rebuilt,
                         mut=wrapper.mut)
        return rebuilt

    def _no_void_argument(self, name: str, args, ln: int, col: int) -> None:
        """``Vector<void>``: un argumento de tipo ``void`` es SEM025.

        Un parametro de tipo nombra el tipo de VALORES (``T x``, ``T ptr
        datos``), y ``void`` significa "no hay valor": ``Vector<void>``
        compilaba y no significaba nada. Es la misma regla que ``void`` en
        una variable, un parametro o un campo. ``void ptr`` u otro tipo que
        solo lo envuelve no entra aqui."""
        for index, arg in enumerate(args, start=1):
            if arg is not None and arg.kind is TypeKind.VOID:
                self.ctx.error(SemanticError.InvalidValueTypeError(
                    f"'void' significa \"no hay valor\": no puede ser el "
                    f"argumento de tipo {index} de '{name}', que nombra el tipo "
                    "de unos valores",
                    line=ln, column=col,
                ))

    def _check_bounds(self, symbol, args, ln: int, col: int) -> None:
        """Las COTAS de un tipo generico usado con estos argumentos
        (``struct ... Arbol<K: Ord, V>`` exige que todo ``Arbol<X, ...>``
        tenga ``X: Ord``). Solo si la aridad es la suya: si no, ``SEM027``
        ya lo dijo y emparejar por posicion no significaria nada."""
        if self.bound_check is None or not symbol.type_bounds \
                or len(args) != len(symbol.type_params):
            return
        self.bound_check(symbol, args, ln, col)

    def _check_arity(self, symbol, args, ln: int, col: int) -> None:
        """El uso de un generico trae tantos argumentos como parametros declara.

        Un parametro de tipo se salta la comprobacion consigo mismo: dentro de
        la libreria que declara ``Vector<T>``, la ``T`` de sus propias firmas
        es un tipo opaco sin parametros y no se esta instanciando nada.
        """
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

        Los nombres ya validados se cachean: en un programa con cientos de
        usos de ``Punto`` la busqueda se paga una vez. Los NO validos no se
        cachean, para reportar cada ocurrencia con su posicion real.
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
            # el tipo viene de una libreria que no cargo: el error real ya se
            # reporto en el '#import'. Callar aqui evita una cascada de
            # errores derivados sobre cada uso del modulo.
            return None

        self.ctx.error(self._describe(result, name, ln, col))
        return None

    @staticmethod
    def _describe(result, name: str, ln: int, col: int):
        """El diagnostico concreto de un tipo que no resolvio."""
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
