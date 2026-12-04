"""'??'."""

from __future__ import annotations

from compiler.errors import ASTError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional
from ... import type_service
from ..node_utils import _is_null_literal


class CoalesceMixin:
    __slots__ = ()

    def _expr_null_coalesce(self, node: ast.BinaryOp) -> Optional[Type]:
        """``x ?? d``: el contenido de ``x`` (un ``T?``) si no es null, y si
        lo es, ``d``. El resultado es un ``T``: es la forma corta de
        desenvolver un opcional cuando hay un valor por defecto (la larga es
        ``match`` con ``case null`` y ``case v``).

        Reglas, cada una con su diagnostico:

        * ``x`` tiene que ser un ``T?`` (AST006). Sobre un ``int`` el ``??``
          no desenvuelve nada y el defecto no se usaria nunca: casi siempre
          es otra variable la que se queria.
        * ``d`` es EXACTAMENTE ``T`` (AST006): sin conversiones (ni la de un
          literal a un tipo de rango, ni soltar mutabilidad) y sin ``null``,
          porque entonces el resultado no seria un ``T``.
        * ``d`` solo se evalua si ``x`` es null (cortocircuito, como ``or``).
        * PROPIEDAD: el resultado es una COPIA del contenido de ``x``. Si
          ``T`` tiene destructor, dos dueños del mismo recurso: SEM032, la
          misma regla que ``var R b = a;``. Para eso esta ``match``, cuyo
          ``case v`` PRESTA el contenido. Dentro de un generico lo decide la
          instancia (SEM038), como cualquier copia de un ``T``.
        """
        left = self.visit_expr(node.left)
        right = self.visit_expr(node.right)
        if _is_null_literal(node.left):
            self.ctx.error(ASTError.TypeMismatchError(
                "'null ?? ...' vale siempre el defecto: el lado izquierdo de "
                "'??' tiene que ser un valor 'T?' que pueda no ser null",
                line=node.left.ln, column=node.left.col,
            ))
            return right
        if type_service.es_desconocido(left):
            return right
        opcional = left
        while opcional.kind is TypeKind.ERROR and opcional.inner is not None:
            opcional = opcional.inner      # 'error T?': transparente
        if opcional.kind is not TypeKind.NULLABLE or opcional.inner is None:
            self.ctx.error(ASTError.TypeMismatchError(
                f"el lado izquierdo de '??' es de tipo '{left!r}', que no "
                "puede valer null: '??' desenvuelve un 'T?' y aqui el valor "
                "por defecto no se usaria nunca. Usa el valor directamente",
                line=node.ln, column=node.col,
            ))
            return left
        contenido = opcional.inner
        if _is_null_literal(node.right):
            self.ctx.error(ASTError.TypeMismatchError(
                f"el valor por defecto de '??' no puede ser 'null': el "
                f"resultado es un '{contenido!r}', el contenido de "
                f"'{left!r}'",
                line=node.right.ln, column=node.right.col,
            ))
        elif not type_service.es_desconocido(right) \
                and not type_service.same_type(contenido, right):
            mutabilidad = ""
            if contenido.kind is TypeKind.POINTER \
                    and right.kind is TypeKind.POINTER \
                    and type_service.same_type(contenido.inner, right.inner):
                mutabilidad = (": tampoco suelta 'mutable' (liga antes el "
                               f"puntero a un '{contenido!r}', o declara el "
                               f"opcional como '{right!r}?')")
            self.ctx.error(ASTError.TypeMismatchError(
                f"el valor por defecto de '??' es de tipo '{right!r}' y tiene "
                f"que ser exactamente '{contenido!r}' (el contenido de "
                f"'{left!r}'): '??' no convierte"
                f"{mutabilidad or self._suggestion(contenido, right)}",
                line=node.right.ln, column=node.right.col,
            ))
        self._null_coalesce_ownership(node, contenido)
        return contenido
