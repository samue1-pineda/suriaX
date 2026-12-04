"""El diagnóstico de una cota que falta."""

from __future__ import annotations

from compiler.errors import ASTError, SemanticError
from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional
from ... import bounds as _bounds, type_service
from ...bounds import BoundRef
from ...extensions import format_type
from ...hooks import HookKind
from ...symbol_table import SymbolKind
from ..constants import _PRINTABLE_PRIMITIVES


class BoundFailuresMixin:
    __slots__ = ()

    def _bound_failure(self, t: Optional[Type], ref: BoundRef):
        """Por que el tipo CONCRETO ``t`` no cumple ``ref``: ``(clase de error,
        motivo)``, o ``None`` si la cumple (o si ``t`` no se conoce: ese error
        ya lo dio quien no lo resolvio).

        Las reglas de los conceptos son las que el lenguaje ya aplica a un
        tipo concreto, y cada concepto falla con el MISMO codigo que la
        operacion que nombra: ordenar sin orden es ``SEM039``, como en la
        comprobacion por instancia; un hash que no existe, ``AST006`` o
        ``SEM001``, como ``hash(x)``; ``print`` sin ``__print__``, ``SEM001``.
        Quien pasa de un generico sin cota a uno con cota ve el mismo codigo.
        """
        if t is None or type_service.es_desconocido(t):
            return None
        shown = format_type(t)
        if ref.kind == _bounds.TRAIT:
            symbol = self._nominal_symbol(t) if t.kind is TypeKind.NOMINAL else None
            if symbol is not None and ref in symbol.traits:
                return None
            if symbol is None:
                why = (f"'{shown}' no es un tipo propio, y un trait solo lo "
                       "cumple un tipo que lo declara")
            else:
                why = (f"'{shown}' no declara '@impl({ref.written})' (un trait "
                       "del usuario se cumple de forma explicita)")
            return SemanticError.TraitNotSatisfiedError, why
        if ref.name == "Eq":
            return None
        if ref.name == "Ord":
            if self._orderable(t):
                return None
            why = (f"'{shown}' no se ordena: declara 'hook fn __cmp__({shown} "
                   f"ptr a, {shown} ptr b) -> int'"
                   if t.kind is TypeKind.NOMINAL else
                   f"'{shown}' no se ordena (se ordenan numeros, caracteres, "
                   "cadenas, bytes, enums sin datos y los tipos que declaran "
                   "'__cmp__')")
            return SemanticError.GenericNotOrderableError, why
        if ref.name == "Hash":
            return self._hash_failure(t, shown)
        if ref.name == "Print":
            if t.kind in _PRINTABLE_PRIMITIVES:
                return None
            symbol = self._nominal_symbol(t) if t.kind is TypeKind.NOMINAL else None
            if symbol is not None and symbol.kind is SymbolKind.ENUM and not any(
                    m.param_types for m in (symbol.members or {}).values()):
                # al ejecutar es un ENTERO: dentro del generico nada lo
                # distingue de un 'int', y su '__print__' no se llamaria
                return (SemanticError.UndefinedSymbolError,
                        f"'{shown}' es un enum sin datos: al ejecutar es un "
                        "entero, y dentro de un generico se escribiria como "
                        "uno (su '__print__', si lo tiene, no se llamaria). "
                        "Escribelo fuera del generico, o dale datos a una "
                        "variante")
            if t.kind is TypeKind.NOMINAL \
                    and self._type_hook(t, HookKind.PRINT) is not None:
                return None
            why = (f"'{shown}' no define '__print__'"
                   if t.kind is TypeKind.NOMINAL else
                   f"un '{shown}' no se escribe con 'print' (lo cumplen los "
                   "primitivos y los tipos que declaran '__print__')")
            return SemanticError.UndefinedSymbolError, why
        return None  # pragma: no cover - 'bounds.resolve' no produce otros

    def _hash_failure(self, t: Type, shown: str):
        """``Hash``: ``int``, ``bool``, ``char``, ``str``, ``byte``, un enum
        sin datos y un tipo que declara ``__hash__``; lo mismo que hashea el
        interprete. Un ``float`` y una funcion no tienen hash (``AST006``,
        como ``hash(x)``); un puntero o un ``T?`` tampoco."""
        if t.kind in (TypeKind.INT, TypeKind.BYTE, TypeKind.BOOL,
                      TypeKind.CHAR, TypeKind.STR):
            return None
        if t.kind is TypeKind.NOMINAL:
            problem = self._hash_problem(t)
            if problem is None:
                return None
            return problem[0], f"'{shown}' no define '__hash__'"
        if t.kind in (TypeKind.FLOAT, TypeKind.FUNCTION):
            problem = self._hash_problem(t)
            if problem is not None:
                return problem[0], problem[1]
        return (ASTError.TypeMismatchError,
                f"un '{shown}' no tiene hash (lo tienen int, bool, char, str, "
                "byte, los enums sin datos y los tipos que declaran "
                "'__hash__')")

    def _missing_bound(self, param: str, ref: BoundRef, what: str,
                       ln: int, col: int) -> None:
        """``SEM043``: un parametro de tipo SIN la cota que hace falta.

        Es la regla de siempre —un ``T`` sin cota no promete nada—, ahora
        con la salida escrita: la cota que falta y como se declara."""
        self.ctx.error(SemanticError.UnboundedGenericMemberError(
            f"{what}, y '{param}' es un parametro de tipo que no promete "
            f"'{ref.written}': declara la cota ('<{param}: {ref.written}>')",
            line=ln, column=col,
        ))
