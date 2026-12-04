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
    __slots__ = ()

    def bind(self, node) -> None:
        """Canonicaliza el ``restype`` de una declaracion o expresion.

        Es el punto por el que pasan las TRES posiciones de valor —variable,
        parametro y campo de struct—, asi que la regla de que ``void`` no es
        el tipo de ningun valor se comprueba aqui una vez y no puede quedar
        una posicion sin cubrir. ``bind_return`` es otro metodo justamente
        porque ahi ``void`` SI es valido.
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
        node.return_restype = self._check_type(
            node.return_restype, node.ln, node.col)

    def bind_sizeof(self, node: ast.SizeofExpr) -> None:
        """``sizeof(X)``: resuelve QUE se mide y enlaza su ``__sizeof__``.

        ``X`` puede nombrar un TIPO (``sizeof(int8)``) o un VALOR
        (``sizeof(a)``, el tamaño del tipo de ``a``). Se prueba primero el
        namespace de tipos: un nombre que es tipo no deja de serlo porque
        exista una variable homónima. Sin la segunda vía no había forma de
        preguntar el tamaño de algo sin saber ya su tipo — y por tanto ninguna
        de imprimirlo.

        El resultado va a ``node.medido`` (el tipo REAL medido, canonicalizado);
        ``node.type`` sigue siendo lo escrito.
        """
        # el Type interno ('sizeof(Punto)' -> Punto) no queda en restype
        # (restype de sizeof es 'int'); se valida desde el TypeExpr sintactico.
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
            return  # libreria que no cargo: ya se reporto en el '#import'

        valor = self.ctx.scope.resolve_value(inner.name)
        if valor is None or valor.type is None:
            # ni tipo ni valor: el error de TIPO es el util, porque es la
            # posicion en la que se escribio.
            self._check_nominal(inner.name, node.ln, node.col)
            return
        # el tipo del simbolo viene de la TABLA, donde se guardo tal como se
        # escribio ('dt.int32'); el hook esta registrado bajo el canonico.
        node.medido = type_service.canonical(
            self._wrap(valor.type, node.type), self.ctx.scope)
        nucleo = core_nominal_name(node.medido)
        if nucleo is not None:
            node.hook = self.ctx.table.lookup_hook(nucleo, HookKind.SIZEOF)

    @staticmethod
    def _recanonicalize(t: Optional[Type], canonical: str) -> Optional[Type]:
        """Reescribe el NUCLEO nominal de ``t`` con su nombre canonico,
        conservando los envoltorios (``T ptr``, ``T?``) tal como se escribieron."""
        if t is None:
            return None
        if t.kind is TypeKind.NOMINAL:
            return Type(TypeKind.NOMINAL, name=canonical, args=t.args)
        if t.inner is None:
            return t
        return Type(t.kind, name=t.name, mut=t.mut, args=t.args,
                    inner=TypeBinder._recanonicalize(t.inner, canonical))

    @staticmethod
    def _wrap(t: Type, escrito: ast.TypeExpr) -> Type:
        """Aplica a ``t`` los sufijos que se escribieron sobre el nombre.

        ``sizeof(a ptr)`` mide un puntero al tipo de ``a``. Los sufijos se
        recogen de fuera hacia dentro, asi que se aplican al reves."""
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
        """``T{...}`` / ``Caja<int>{...}``: canonicaliza el nominal que produce
        el literal y valida sus ARGUMENTOS de tipo.

        El símbolo lo resolvió el llamador (necesita distinguir "no existe" de
        "no es un struct" con sus propios mensajes); aquí se aplica lo que le
        falta y que una anotación sí recibe: los argumentos son tipos y se
        validan/canonicalizan como tales, y la aridad se comprueba con la
        MISMA regla —``_check_arity``— que ``Caja<int>`` en una anotación. Sin
        esto, ``Caja<int>{...}`` y ``Caja{...}`` producirían tipos que no
        unifican con la anotación que los recibe.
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
            # el nombre CANONICO es el que viaja al HIR y el que usan la tabla
            # de hooks y la identidad de tipos; los argumentos, la identidad
            # del generico instanciado.
            node.type_name = canonical
            node.restype = Type(TypeKind.NOMINAL, name=canonical, args=args)

    def bind_call(self, node: ast.Call, symbol: Symbol) -> tuple:
        """``make<int>(4)``: valida los ARGUMENTOS DE TIPO de una llamada.

        Espeja a :meth:`bind_struct_literal` —los argumentos son tipos y se
        validan y canonicalizan como tales, con la MISMA regla de aridad— y
        existe por el mismo motivo: si no se canonicalizaran, ``make<dt.int8>``
        produciria un nominal que no unifica con el ``int8`` que declaro la
        libreria.

        Devuelve los tipos ya resueltos (vacio si la llamada no escribio
        ninguno), para que el llamador sustituya la firma con ellos.
        """
        if not node.type_args:
            return ()
        args = tuple(self._check_type(resolve_type_expr(a), node.ln, node.col)
                     or resolve_type_expr(a) for a in node.type_args)
        self._check_arity(symbol, args, node.ln, node.col)
        self._no_void_argument(symbol.name, args, node.ln, node.col)
        return args

    def bind_cast(self, node: ast.CastExpr) -> None:
        """``cast<T>(x)`` con T NOMINAL: valida que T exista y CANONICALIZA
        el destino (``cast<dt.int8>(x)`` -> nominal ``int8``, el nombre bajo
        el que la librería registró sus conversiones). La resolución contra
        la tabla de casts es de ``scope_resolver`` (necesita el tipo del
        VALOR, que esta pasada no conoce)."""
        t = node.restype
        if t is None:
            return
        if t.kind is not TypeKind.NOMINAL:
            # destino primitivo o ENVUELTO (T ptr / T?): validar el nominal
            # del nucleo como cualquier anotacion; sin canonicalizar (la
            # tabla de casts opera sobre nominales planos).
            self._check_type(t, node.ln, node.col)
            return
        symbol = self._check_nominal(t.name, node.ln, node.col)
        if symbol is None:
            return  # tipo inexistente u OPACO: ya reportado (o silenciado)
        canonical = type_service.canonical_name(symbol, t.name)
        if canonical != t.name:
            # reescritura EN SITIO (mismo patron que restype): el lookup en
            # la tabla de casts y el HIR usan el nombre canonico.
            node.restype = Type(TypeKind.NOMINAL, name=canonical)
