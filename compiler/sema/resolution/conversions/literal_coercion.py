"""Literales con rango: cuándo un literal entra en un tipo."""

from __future__ import annotations

from compiler.errors import ASTError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind, core_nominal_name
from typing import Optional
from ...hooks import HookKind
from ..node_utils import _literal_value


class LiteralCoercionMixin:
    __slots__ = ()

    def _accepts_value(self, target: Optional[Type], expr,
                      value_type: Optional[Type], poner) -> bool:
        """¿El valor cabe en ``target``? Si solo cabe tras la conversión de un
        literal, la inserta con ``poner`` y responde que sí. Es el único punto
        de las posiciones de escritura."""
        if self._assignable(target, value_type):
            return True
        reemplazo = self._literal_coercion(target, expr, value_type)
        if reemplazo is None:
            return False
        poner(reemplazo)
        return True

    def _literal_to_byte(self, target: Type, expr):
        """Un literal entero donde se espera ``byte``: se envuelve en
        ``cast<byte>``; si no cabe en 0..255 es AST006."""
        literal = _literal_value(expr)
        if literal is None or isinstance(literal, bool):
            return None
        if not (0 <= literal <= 255):
            self.ctx.error(ASTError.TypeMismatchError(
                f"el literal {literal} no cabe en 'byte' (rango [0, 255]); "
                "para truncarlo, 'cast<byte>(...)'",
                line=getattr(expr, "ln", 0), column=getattr(expr, "col", 0),
            ))
        return ast.CastExpr(ln=expr.ln, col=expr.col,
                            type=ast.PrimitiveTypeExpr(ln=expr.ln, col=expr.col,
                                                       name="byte"),
                            value=expr, restype=target,
                            azucar="un literal que cabe entra en un 'byte': cast implicito")

    def _literal_coercion(self, target: Optional[Type], expr,
                          value_type: Optional[Type]):
        """Un literal donde se espera un tipo numérico de librería
        (``const dt.int8 a = 10;``): lo envuelve en el ``__cast__`` declarado
        si cabe en el rango de ``__min__``/``__max__``; si no, AST006.

        ``None`` si no hay literal, conversión declarada o rango publicado.
        """
        if target is not None and target.kind is TypeKind.BYTE:
            return self._literal_to_byte(target, expr)
        if target is None or target.kind is not TypeKind.NOMINAL:
            return None
        literal = _literal_value(expr)
        if literal is None:
            return None
        canonico = self._canonical(target)
        if self.ctx.table.lookup_cast(value_type, canonico) is None:
            return None
        rango = self._range_of(canonico)
        if rango is None:
            # sin rango publicado, aceptarlo sería truncar en silencio
            return None
        bajo, alto = rango
        if not (bajo <= literal <= alto):
            self.ctx.error(ASTError.TypeMismatchError(
                f"el literal {literal} no cabe en '{target!r}' "
                f"(rango [{bajo}, {alto}])",
                line=getattr(expr, "ln", 0), column=getattr(expr, "col", 0),
            ))
        nodo = ast.CastExpr(ln=expr.ln, col=expr.col,
                            type=ast.NominalTypeExpr(ln=expr.ln, col=expr.col,
                                                     name=canonico.name),
                            value=expr, restype=canonico,
                            azucar=f"un literal que cabe entra en '{target!r}': "
                                   "su __cast__")
        nodo.hook = self.ctx.table.lookup_cast(value_type, canonico)
        return nodo

    def _range_of(self, t: Optional[Type]):
        """``(min, max)`` que el tipo publica con ``__min__``/``__max__``, o ``None``."""
        owner = core_nominal_name(t)
        if owner is None:
            return None
        bajo = self.ctx.table.lookup_hook(owner, HookKind.MIN)
        alto = self.ctx.table.lookup_hook(owner, HookKind.MAX)
        if bajo is None or alto is None:
            return None
        if bajo.const_value is None or alto.const_value is None:
            return None
        return bajo.const_value, alto.const_value
