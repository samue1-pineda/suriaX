"""Comparaciones y qué se ordena."""

from __future__ import annotations

from compiler.errors import ASTError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional
from ... import type_service
from ...hooks import HookKind
from ...symbol_table import SymbolKind
from ..constants import _ORD
from ..type_utils import _comparable, _is_bare_param


class ComparisonMixin:
    __slots__ = ()

    def _comparison(self, node: ast.BinaryOp, left, right) -> None:
        """Una COMPARACION compara dos valores del MISMO tipo: sin
        conversiones implicitas, igual que la aritmetica. Antes 'int == float'
        pasaba sin decir nada (el interprete comparaba 1 == 1.0 y la VM leia
        los bits del entero como un double). Se admite comparar un 'T?' o un
        'error T' con su 'T', y 'ptr mutable T' con 'ptr T'; 'null' no tiene
        tipo propio y no se rechaza. Ordenar ('<', '>'...) es de los numeros,
        los caracteres, las cadenas y los bytes; de un enum sin datos (un
        entero), y de un tipo nominal que declare ``__cmp__``. Sobre un
        PARAMETRO de tipo se acepta y se anota: lo decide cada instancia
        (SEM039), igual que las copias (SEM038)."""
        if left is None or right is None or type_service.es_desconocido(left) \
                or type_service.es_desconocido(right):
            return
        a, b = _comparable(left), _comparable(right)
        if a != b:
            self.ctx.error(ASTError.TypeMismatchError(
                f"comparación '{node.operator}' entre tipos distintos "
                f"('{left!r}' y '{right!r}'): no hay conversiones implícitas; "
                "convierte uno con 'cast<T>(...)'",
                line=node.ln, column=node.col,
            ))
            return
        if node.operator not in ("<", "<=", ">", ">="):
            return
        if _is_bare_param(a, self._generic_params()):
            # 'a < b' con 'a: T': el cuerpo no sabe con que se instanciara.
            # Antes era un error sin mas —T no estaba en la lista de los que
            # se ordenan—, y por eso no se podia escribir un 'sort' generico.
            # Ahora se anota y cada instancia comprueba su tipo concreto. Con
            # la cota 'T: Ord' ya esta comprobado aqui, en la definicion: cada
            # instancia la cumplio en su llamada.
            if not self._has_bound(a.name, _ORD):
                self._record_ordering(a, node)
        elif not self._orderable(a):
            self.ctx.error(ASTError.TypeMismatchError(
                f"'{node.operator}' no ordena valores de tipo '{left!r}': "
                "se ordenan números, caracteres, cadenas, bytes y enums sin "
                "datos; un tipo propio se ordena declarando "
                f"'hook fn __cmp__({a!r} ptr a, {a!r} ptr b) -> int'"
                if a.kind is TypeKind.NOMINAL else
                f"'{node.operator}' no ordena valores de tipo '{left!r}': "
                "se ordenan números, caracteres, cadenas, bytes y enums sin "
                "datos",
                line=node.ln, column=node.col,
            ))
            return
        # un 'T?' puede ser null, y null no es menor ni mayor que nada: antes
        # pasaba y el interprete caia (ICE000) al comparar null con un numero
        for lado in (left, right):
            while lado.kind is TypeKind.ERROR and lado.inner is not None:
                lado = lado.inner
            if lado.kind is TypeKind.NULLABLE:
                self.ctx.error(ASTError.TypeMismatchError(
                    f"'{node.operator}' no ordena un '{lado!r}': puede valer "
                    "null, y null no es menor ni mayor que nada",
                    line=node.ln, column=node.col,
                ))
                return

    def _orderable(self, t: Optional[Type]) -> bool:
        """¿Los valores de ``t`` (ya concreto) se ordenan con ``<``?

        Los primitivos que tienen un orden natural; un enum SIN datos, que
        en ejecucion es un entero y se ordena por el valor de su variante; y
        un tipo nominal que declara ``__cmp__``. Un ``T?`` no: null no es
        menor ni mayor que nada. Un tipo que no se pudo resolver tampoco se
        rechaza aqui: ese diagnostico ya lo dio quien no lo encontro.
        """
        if t is None or type_service.es_desconocido(t):
            return True
        if t.kind in (TypeKind.INT, TypeKind.FLOAT, TypeKind.CHAR,
                      TypeKind.STR, TypeKind.BYTE):
            return True
        if t.kind is not TypeKind.NOMINAL:
            return False
        simbolo = self._nominal_symbol(t)
        if simbolo is None:
            return True
        if simbolo.kind is SymbolKind.ENUM and not any(
                m.param_types for m in (simbolo.members or {}).values()):
            return True
        return self._type_hook(t, HookKind.CMP) is not None
