"""Índices: a[i] y el tipo del índice."""

from __future__ import annotations

from compiler.errors import ASTError, SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind, core_nominal_name
from typing import Optional
from ... import type_service
from ...extensions import format_type
from ...hooks import HookKind
from ..constants import _CHAR, _INT, _NO_INDEXABLES
from ..node_utils import _is_null_literal, _text_of
from ..type_utils import _is_bare_param


class IndexAccessMixin:
    __slots__ = ()

    def _check_index_type(self, node: ast.Index, index_type: Optional[Type],
                          expected: Optional[Type], hook_name: str) -> None:
        """AST006 si el INDICE de ``v[i]`` no es del tipo que el operador pide.

        ``expected`` es el 2.o parametro de ``__index__``/``__index_set__`` ya
        sustituido (``int`` en un ``Vector<T>``), o ``int`` en ``s[i]`` sobre
        un ``str``. Es la misma pregunta que ``v.get("a")`` (argumento 1 de
        ``get``), y antes no se hacia: ``v["a"]`` llegaba al interprete y era
        ICE000 (una traza de Python), y ``v[1.0]`` un EXC002 que decia
        "fuera de rango" de un indice que estaba EN rango (H01). Un tipo
        desconocido (``None``) no se juzga: otro error ya lo dijo."""
        if expected is None or index_type is None \
                or type_service.es_desconocido(index_type):
            return
        if _is_null_literal(node.index):
            ok = type_service.unify_literal_null(expected)
        else:
            ok = self._accepts_value(expected, node.index, index_type,
                                    lambda e: setattr(node, "index", e))
        if ok:
            return
        self.ctx.error(ASTError.TypeMismatchError(
            f"el indice de '{_text_of(node)}' debe ser '{expected!r}' "
            f"({hook_name}), se encontró '{index_type!r}'"
            f"{self._suggestion(expected, index_type)}",
            line=getattr(node.index, "ln", node.ln),
            column=getattr(node.index, "col", node.col),
        ))

    def _expr_index(self, node: ast.Index) -> Optional[Type]:
        obj_type = self.visit_expr(node.obj)
        index_type = self.visit_expr(node.index)
        # 'v[i]' sobre un tipo nominal con hook __index__: el tipo de la
        # expresión es el ELEMENTO (el retorno del hook). El indexado crudo de
        # un puntero/bloque no tiene tipo definido en esta fase (None).
        # 's[i]' sobre un 'str' es NATIVO, por lo mismo que 'len(s)': una
        # cadena se lee sin que ninguna libreria lo declare, y 'str' es
        # primitivo — SEM006 prohibe colgarle un '__index__'. Sin esto una
        # cadena se podia MEDIR pero no LEER, que es media cadena: escribir un
        # lexer en suriaX era imposible.
        if obj_type is not None and obj_type.kind is TypeKind.STR:
            self._check_index_type(node, index_type, _INT,
                                   "una cadena se indexa con 'int'")
            return _CHAR
        if _is_bare_param(obj_type, self._generic_params()):
            self._unbounded_member(obj_type, "'[...]'", node)
            return None
        owner = core_nominal_name(self._canonical(obj_type)) \
            if obj_type is not None else None
        if owner is not None:
            hook = self.ctx.table.lookup_hook(owner, HookKind.INDEX)
            if hook is not None:
                mapa = self._type_map_of(hook, obj_type)
                if hook.param_types and len(hook.param_types) >= 2:
                    self._check_index_type(
                        node, index_type,
                        type_service.substitute(hook.param_types[1], mapa),
                        f"el 2.o parametro del '__index__' de '{owner}'")
                self._record_instance(hook, mapa, node)
                return type_service.substitute(hook.type, mapa)
        # el indexado CRUDO de un puntero (un bloque de 'mem') lee un
        # elemento de lo apuntado: 'self.datos[i]' con 'T ptr datos' es un 'T'
        if obj_type is not None and obj_type.kind is TypeKind.POINTER \
                and obj_type.inner is not None:
            return obj_type.inner
        # Un PRIMITIVO no se indexa y nunca podrá: no tiene dónde declarar
        # '__index__'. Rechazarlo aquí convierte un fallo de ejecución
        # (RT014, lejos de la causa) en un error de compilación con posición.
        # Lo demás se deja pasar: un nominal sin el hook puede recibirlo de
        # una librería que esta pasada aún no vio.
        if obj_type is not None and obj_type.kind in _NO_INDEXABLES:
            self.ctx.error(SemanticError.NotIndexableError(
                f"'{format_type(obj_type)}' no se puede indexar; "
                "el indexado opera sobre punteros a memoria reservada y sobre "
                "tipos que declaran '__index__'",
                line=node.ln, column=node.col,
            ))
        return None
