"""cast<T> y sizeof."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind, core_nominal_name
from typing import Optional
from ... import type_service
from ...extensions import format_type
from ...hooks import HookKind
from ..constants import _NATIVE_CASTS
from ..type_utils import _core, _is_bare_param


class CastsMixin:
    __slots__ = ()

    def _expr_sizeof(self, node: ast.SizeofExpr) -> Optional[Type]:
        """``sizeof(T)``: valida T y enlaza su ``__sizeof__``.

        El enlace lo hacia la pasada de tipos; vive aqui porque el tipo se
        busca en el scope, y el hook se busca por el nombre CANONICO del tipo
        ('int8'), no por el cualificado con el que se escribe ('dt.int8').
        """
        self.types.bind_sizeof(node)
        if node.hook is None and node.medido is not None:
            # decision del mantenedor: un 'sizeof' que siempre fallaria al
            # ejecutar (RT011) no compila. Sobre un parametro de tipo lo
            # decide cada instancia, como 'hash' y las copias.
            if _is_bare_param(_core(node.medido), self._generic_params()):
                self._note_per_instance("sizes", _core(node.medido),
                                        "'sizeof'", node)
            else:
                message = self._size_problem(node.medido)
                if message is not None:
                    self.ctx.error(SemanticError.UndefinedSymbolError(
                        message, line=node.ln, column=node.col))
        return node.restype

    def _size_problem(self, t: Optional[Type]) -> Optional[str]:
        """Por que ``sizeof`` de un ``t`` no puede responder, o ``None`` si
        puede (su tipo declara ``__sizeof__``) o no se sabe.

        El tamano lo da SIEMPRE el hook ``__sizeof__`` del tipo: el layout de
        un primitivo es cosa de cada motor, y ninguno lo expone. La comparten
        ``sizeof`` con un tipo concreto y cada instancia de un generico que
        lo pide de su ``T``: la misma regla dentro y fuera."""
        if t is None:
            return None
        nucleo = _core(t)
        if nucleo is not None and nucleo.kind is TypeKind.FUNCTION:
            return (f"'sizeof' de un valor funcion ('{format_type(t)}') no "
                    "tiene respuesta: una funcion no es un dato con un layout, "
                    "y no puede declarar '__sizeof__'")
        owner = core_nominal_name(t)
        if owner is not None:
            if self.ctx.table.lookup_hook(owner, HookKind.SIZEOF) is not None:
                return None
            return (f"'sizeof' no está declarado para '{owner}': el tamano de "
                    f"un tipo lo da su hook '__sizeof__' (hook fn "
                    f"__sizeof__({owner} ptr x) -> int), y '{owner}' no lo "
                    "declara")
        return (f"'sizeof({format_type(t)})' no tiene respuesta: el tamano de "
                "un tipo lo da su hook '__sizeof__', y un tipo nativo no puede "
                "declararlo (su layout es cosa de cada motor). Para un tamano "
                "fijo usa un tipo de 'd_types' (p. ej. 'sizeof(dt.int32)')")

    def _expr_cast(self, node: ast.CastExpr) -> Optional[Type]:  # noqa: D401
        """``cast<T>(x)``: la ÚNICA vía de conversión del lenguaje (cero
        coerciones implícitas, ``int8 b = cast<int8>(10);``).

        Resolución en orden (primer acierto gana):

        1. identidad ``T -> T`` (siempre válida, no-op);
        2. par NATIVO entre primitivos (:data:`_NATIVE_CASTS` — definido por
           el lenguaje, no anulable por librerías);
        3. TABLA DE CONVERSIONES (``SymbolTable.casts``): el ``__cast__``
           registrado para el par exacto ``(origen, destino)`` — cubre
           cualquier par que una librería declare (``int -> int8``,
           ``str -> Estado``, ``Estado -> vec``...). Enlaza ``node.hook``.
        4. nada: ``SEM016`` listando las conversiones declaradas que tocan
           alguno de los dos tipos (accionable).

        El ENCADENAMIENTO es explícito: ``cast<vec>(cast<Estado>(s))`` — la
        tabla nunca busca caminos intermedios. Origen desconocido (``None``):
        permisivo, cero falsos positivos (el par se re-verifica en el MIR).
        """
        # el destino se valida y CANONICALIZA antes de buscar en la tabla:
        # la libreria registro sus conversiones bajo el nombre con el que
        # declaro el tipo ('int8'), no bajo el cualificado ('dt.int8').
        self.types.bind_cast(node)
        value_type = self.visit_expr(node.value)
        target = node.restype
        # origen DESCONOCIDO (incluido el 'error' sin envolver de un
        # 'catch (e)'): permisivo, cero falsos positivos. Es tambien la unica
        # via para sacar el valor capturado a un tipo concreto — el par se
        # re-verifica en el MIR.
        if target is None or type_service.es_desconocido(value_type):
            return target
        if target == value_type:
            return target
        if (value_type.kind, target.kind) in _NATIVE_CASTS:
            return target
        if self._enum_cast(value_type, target, node):
            return target
        hook = self.ctx.table.lookup_cast(self._canonical(value_type), target)
        if hook is not None:
            node.hook = hook
            return target

        related = [
            f"{s!r} -> {t!r}" for (s, t) in self.ctx.table.casts
            if s == value_type or t == target
        ]
        detail = f" (declaradas: {', '.join(related)})" if related else \
            " (ninguna conversión declarada involucra estos tipos)"
        self.ctx.error(SemanticError.InvalidCastError(
            f"no existe conversión de '{value_type!r}' a '{target!r}'{detail}",
            line=node.ln, column=node.col,
        ))
        return None
