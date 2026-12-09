"""Operadores binarios aritméticos y de bits."""

from __future__ import annotations

import os
from compiler.errors import ASTError, SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional
from ...context import SemanticContext
from ... import type_service
from ..constants import _BITS, _BOOL, _BOOL_OPS
from ..node_utils import _integer_literal
from ..type_utils import _arithmetic, opaque_error_use


class BinaryMixin:
    ctx: SemanticContext   # lo pone ScopeResolver

    __slots__ = ()

    def _note_per_instance(self, field: str, typ: Type, what: str, node,
                           fn=None) -> None:
        """Anota en ``ctx.<field>`` que el genérico en curso (o ``fn``) hace
        ``what`` con un valor de ``typ``; cada instancia decide."""
        fn = fn if fn is not None else self.ctx.current_fn
        if fn is None:
            return
        archivo = os.path.basename(self.ctx.source_path or "") or "?"
        donde = f"{archivo}:{getattr(node, 'ln', 0)}: {what}"
        getattr(self.ctx, field).setdefault(id(fn), []).append((typ, donde))

    def _expr_binary(self, node: ast.BinaryOp) -> Optional[Type]:
        """Operadores binarios: lógicos, comparaciones, ``??`` y aritmética
        entre operandos del mismo tipo."""
        if node.operator == "??":
            return self._expr_null_coalesce(node)
        left = self.visit_expr(node.left)
        right = self.visit_expr(node.right)
        left, right = self._literal_as_byte(node, left, right)
        if node.operator in ("and", "or"):
            self._logical_operand(node.left, left, node.operator)
            self._logical_operand(node.right, right, node.operator)
            return _BOOL
        if node.operator in _BOOL_OPS:
            self._comparison(node, left, right)
            return _BOOL
        for side in (left, right):
            opaque = opaque_error_use(side, f"'{node.operator}'", node)
            if opaque is not None:
                self.ctx.error(opaque)
                return None
        # aritmética sin coerciones implícitas, si se conocen los dos lados
        if not type_service.es_desconocido(left) \
                and not type_service.es_desconocido(right) and left != right:
            self.ctx.error(ASTError.TypeMismatchError(
                f"operación '{node.operator}' entre tipos incompatibles "
                f"('{left!r}' y '{right!r}')",
                line=node.ln, column=node.col,
            ))
            return None
        if left is not None and not type_service.es_desconocido(left) and \
                not _arithmetic(left, node.operator):
            # no hay hooks de operadores: un tipo propio no suma
            self.ctx.error(ASTError.TypeMismatchError(
                f"el operador '{node.operator}' no se aplica a '{left!r}': "
                + ("un 'byte' se compara y se enmascara ('&', '|', '^', '~'); "
                   "para calcular con el, 'cast<int>(...)'"
                   if left.kind is TypeKind.BYTE
                   else "los operadores de bits son de 'int'" if node.operator in _BITS
                   else "la aritmetica es de 'int' y 'float' ('+' tambien une "
                        "'str'); para un tipo propio, escribe una funcion"),
                line=node.ln, column=node.col,
            ))
            return None
        if node.operator in ("/", "%") and _integer_literal(node.right) == 0:
            # un divisor que vale cero al ejecutar es EXC001; uno escrito es
            # un error del texto ('0.0' no entra: IEEE-754 da inf/nan)
            self.ctx.error(SemanticError.LiteralDivisionByZeroError(
                f"'{node.operator} 0': división entre un cero literal, que no "
                "tiene resultado. Si el divisor puede valer cero al ejecutar, "
                "usa una variable y atrapa 'excepciones.DivisionPorCero'",
                line=node.ln, column=node.col,
            ))
        return left if left is not None else right

    def _literal_as_byte(self, node: ast.BinaryOp, left, right):
        """``b & 0x0F``: un literal entero junto a un ``byte`` se convierte en
        ``byte`` con las reglas de ``_literal_coercion``."""
        if left is not None and right is not None:
            if left.kind is TypeKind.BYTE and right.kind is TypeKind.INT:
                nuevo = self._literal_coercion(left, node.right, right)
                if nuevo is not None:
                    node.right = nuevo
                    right = left
            elif right.kind is TypeKind.BYTE and left.kind is TypeKind.INT:
                nuevo = self._literal_coercion(right, node.left, left)
                if nuevo is not None:
                    node.left = nuevo
                    left = right
        return left, right
