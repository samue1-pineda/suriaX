"""cast<T> y sizeof."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind, core_nominal_name
from typing import Optional
from ...context import SemanticContext
from ... import type_service
from ...extensions import format_type
from ...hooks import HookKind
from ..constants import _NATIVE_CASTS
from ..type_utils import _core, _is_bare_param, opaque_error_use


class CastsMixin:
    ctx: SemanticContext   # lo pone ScopeResolver

    __slots__ = ()

    def _expr_sizeof(self, node: ast.SizeofExpr) -> Optional[Type]:
        """``sizeof(T)``: valida ``T`` y enlaza su ``__sizeof__``; sin hook es un error."""
        self.types.bind_sizeof(node)
        if node.hook is None and node.medido is not None:
            # sobre un parámetro de tipo lo decide cada instancia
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
        """Por qué ``sizeof`` de ``t`` no puede responder, o ``None`` si su
        tipo declara ``__sizeof__`` o no se sabe. Se usa también por instancia."""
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
        """``cast<T>(x)``: identidad, par nativo, enum <-> ``int`` o el
        ``__cast__`` del par exacto (enlaza ``node.hook``); si no, ``SEM016``
        con las conversiones declaradas de esos tipos. Nunca encadena.
        """
        self.types.bind_cast(node)
        value_type = self.visit_expr(node.value)
        target = node.restype
        if target is None or type_service.es_desconocido(value_type):
            return target
        if target == value_type:
            return target
        opaque = opaque_error_use(value_type, f"'cast<{format_type(target)}>(...)'", node)
        if opaque is not None:
            self.ctx.error(opaque)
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
