"""Operadores binarios aritméticos y de bits."""

from __future__ import annotations

import os
from compiler.errors import ASTError, SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional
from ... import type_service
from ..constants import _BITS, _BOOL, _BOOL_OPS
from ..node_utils import _integer_literal
from ..type_utils import _arithmetic


class BinaryMixin:
    __slots__ = ()

    def _note_per_instance(self, field: str, typ: Type, what: str, node,
                           fn=None) -> None:
        """Anota que el cuerpo generico en curso hace ``what`` con un valor de
        ``typ`` (un parametro de tipo); cada instancia decide si puede
        (``check_copies``). ``field`` es la lista del contexto. ``fn``
        es la funcion que lo anota si no es la del cuerpo en curso (una
        firma)."""
        fn = fn if fn is not None else self.ctx.current_fn
        if fn is None:
            return
        archivo = os.path.basename(self.ctx.source_path or "") or "?"
        donde = f"{archivo}:{getattr(node, 'ln', 0)}: {what}"
        getattr(self.ctx, field).setdefault(id(fn), []).append((typ, donde))

    def _expr_binary(self, node: ast.BinaryOp) -> Optional[Type]:
        if node.operator == "??":
            return self._expr_null_coalesce(node)
        left = self.visit_expr(node.left)
        right = self.visit_expr(node.right)
        left, right = self._literal_as_byte(node, left, right)
        if node.operator in ("and", "or"):
            # los operandos de un LOGICO son 'bool', por lo mismo que la
            # condicion de un 'if': no hay veracidad que convierta un 'int' en
            # verdadero. Las COMPARACIONES no entran aqui: sus operandos son
            # del tipo que se compara y el resultado es el bool.
            self._logical_operand(node.left, left, node.operator)
            self._logical_operand(node.right, right, node.operator)
            return _BOOL
        if node.operator in _BOOL_OPS:
            self._comparison(node, left, right)
            return _BOOL
        # aritmetica: tipado fuerte, sin coerciones implicitas
        # (docs/source/internals/design_principles.md secc. 4) — solo si AMBOS lados se conocen. El
        # valor de un 'catch (e)' NO se conoce (tipo 'error' sin envolver),
        # asi que operar con el no se rechaza: ver 'type_service.es_desconocido'.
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
            # 'P + P' pasaba la Semantica (los dos lados son del mismo tipo) y
            # reventaba al ejecutar (ICE000). Un operador aritmetico es de los
            # numeros —y '+' tambien de las cadenas—; un tipo propio no lo
            # tiene, porque no hay hooks de operadores.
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
            # 'x / 0' escrito: se sabe sin ejecutar que no tiene resultado. Un
            # divisor que VALE cero al ejecutar es otra cosa -una excepcion
            # que el programa puede atrapar (EXC001)-; este no hay 'try' que
            # lo arregle, es un error del texto. (Entre float, IEEE-754 da
            # inf/nan: '0.0' no es un literal entero y no entra aqui.)
            self.ctx.error(SemanticError.LiteralDivisionByZeroError(
                f"'{node.operator} 0': división entre un cero literal, que no "
                "tiene resultado. Si el divisor puede valer cero al ejecutar, "
                "usa una variable y atrapa 'excepciones.DivisionPorCero'",
                line=node.ln, column=node.col,
            ))
        return left if left is not None else right

    def _literal_as_byte(self, node: ast.BinaryOp, left, right):
        """``b == 0xFF``, ``b & 0x0F``: un LITERAL entero junto a un ``byte``
        es un ``byte`` si cabe (y si no cabe, lo dice). Es la misma regla que
        ligarlo (``_literal_coercion``); sin ella no habria forma de escribir
        un octeto sin un ``cast``."""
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
