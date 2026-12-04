"""Operadores unarios y operandos lógicos."""

from __future__ import annotations

from compiler.errors import ASTError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional
from ... import type_service
from ...extensions import format_type
from ..constants import _BOOL, _NOT_NEGATABLE


class UnaryMixin:
    __slots__ = ()

    def _expr_unary(self, node: ast.UnaryOp) -> Optional[Type]:
        operand_type = self.visit_expr(node.operand)
        if node.operator == "not":
            self._logical_operand(node.operand, operand_type, "not")
            return _BOOL
        if node.operator == "~" and operand_type is not None \
                and not type_service.es_desconocido(operand_type) \
                and operand_type.kind not in (TypeKind.INT, TypeKind.BYTE):
            self.ctx.error(ASTError.TypeMismatchError(
                f"'~' no se aplica a '{operand_type!r}': los operadores de bits "
                "son de 'int' (y de 'byte')",
                line=node.ln, column=node.col,
            ))
            return None
        if node.operator == "-" and operand_type is not None \
                and operand_type.kind in _NOT_NEGATABLE:
            # negar algo que no es un numero no tenia diagnostico y el
            # interprete fallaba por dentro ('-g' con 'g' una funcion)
            self.ctx.error(ASTError.TypeMismatchError(
                f"'-' no se aplica a '{format_type(operand_type)}': se niegan "
                "numeros ('int', 'float')",
                line=node.ln, column=node.col,
            ))
            return None
        if node.operator == "-" and operand_type is not None \
                and operand_type.kind is TypeKind.BYTE:
            self.ctx.error(ASTError.TypeMismatchError(
                "'-' no se aplica a un 'byte' (no tiene signo): convierte con "
                "'cast<int>(...)'",
                line=node.ln, column=node.col,
            ))
            return None
        return operand_type  # '-', '~'

    def _logical_operand(self, expr, tipo: Optional[Type], op: str) -> None:
        """El operando de ``and``/``or``/``not`` tiene que ser ``bool``.

        Misma regla que la condicion de un ``if`` y por el mismo motivo: sin
        veracidad, ``1 and 2`` no significa nada. Tipo desconocido: permisivo.
        """
        if tipo is None or type_service.es_desconocido(tipo) \
                or tipo.kind is TypeKind.BOOL:
            return
        self.ctx.error(ASTError.TypeMismatchError(
            f"el operando de '{op}' es de tipo '{tipo!r}', y tiene que ser "
            "'bool': en suriaX un valor no es verdadero por no ser cero",
            line=getattr(expr, "ln", 0), column=getattr(expr, "col", 0),
        ))
