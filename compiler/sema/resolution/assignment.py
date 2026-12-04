"""Asignación: destinos que se pueden escribir, por qué uno es de solo lectura
 y los hooks de escritura.

Parte de la resolución de scopes: un mixin de
``resolver.ScopeResolver``, que comparte su estado (``self.ctx``,
``self.locals``...). Movido sin cambios desde ``scope_resolver.py``.
"""

from __future__ import annotations

from compiler.errors import ASTError, SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind, core_nominal_name, pointer_of
from typing import Optional
from .. import type_service
from ..extensions import format_type
from ..hooks import HookKind
from ..symbol_table import Symbol, SymbolKind
from .node_utils import _captured_reason, _is_null_literal, _text_of
from .type_utils import _pointer_core


class AssignmentMixin:
    __slots__ = ()

    def _expr_assignment(self, node: ast.Assignment) -> Optional[Type]:
        value_type = self.visit_expr(node.value)
        self._has_owner(node.value)   # el destino se queda con el valor
        target = node.target
        if isinstance(target, ast.Identifier):
            symbol = self.ctx.scope.resolve_value(target.name)
            if symbol is not None:
                self.ctx.usar(symbol, target.ln, target.col)
            if symbol is None:
                self.ctx.error(SemanticError.UndefinedSymbolError(
                    f"'{target.name}' no está declarado",
                    line=target.ln, column=target.col,
                ))
                return value_type
            frame = self._capture_of(symbol, target.name, record=False)
            if frame is not None:
                self.ctx.error(SemanticError.ImmutableAssignmentError(
                    f"asignar a '{target.name}' no se puede: "
                    f"{_captured_reason(target.name, frame)}",
                    line=node.ln, column=node.col,
                ))
            elif not symbol.mutable:
                self.ctx.error(SemanticError.ImmutableAssignmentError(
                    f"'{target.name}' es 'const' y no puede reasignarse",
                    line=node.ln, column=node.col,
                ))
            if _is_null_literal(node.value):
                if not type_service.unify_literal_null(symbol.type):
                    self.ctx.error(ASTError.TypeMismatchError(
                        f"'null' no es asignable a '{symbol.type!r}' (no es nullable)",
                        line=node.ln, column=node.col,
                    ))
            elif not self._accepts_value(
                    symbol.type, node.value, value_type,
                    lambda e: setattr(node, "value", e)):
                self.ctx.error(ASTError.TypeMismatchError(
                    f"no se puede asignar '{value_type!r}' a "
                    f"'{target.name}' ({symbol.type!r})"
                    f"{self._suggestion(symbol.type, value_type)}",
                    line=node.ln, column=node.col,
                ))
            self._owner_assignment(node, symbol.type)
            return symbol.type
        # target compuesto (a.b = x, a[i] = x): se valida la base y, si la
        # base es un puntero de SOLO LECTURA ('ptr T' sin 'mutable'), la
        # escritura a traves de el es un error (const-correctness).
        if isinstance(target, (ast.MemberAccess, ast.Index)):
            base_type = self.visit_expr(target.obj)
            self._no_write_to_copy(target.obj, "asignar a", target)
            # a traves de un puntero de SOLO LECTURA ('T ptr' sin 'mutable'),
            # de un 'const' o de lo que liga un patron o un 'catch', a
            # cualquier profundidad ('c.n', 'd.c.n', 'p.dentro.n')
            self._check_writable(target.obj, f"asignar a '{_text_of(target)}'",
                                 node)
            # resolver el miembro/indice en si (reusa la logica normal)
            if isinstance(target, ast.MemberAccess):
                field_type = self._resolve_field(base_type, target)
                self._check_write(node, f"'{target.member}'", field_type,
                                      value_type)
                self._owner_assignment(node, field_type)
                return field_type or value_type
            index_type = self.visit_expr(target.index)
            if base_type is not None and base_type.kind is TypeKind.STR:
                # una cadena se LEE por indice ('s[i]' es un 'char') pero no
                # se escribe: los 'str' son inmutables. Era RT014 al ejecutar.
                self.ctx.error(SemanticError.NotIndexableError(
                    f"'{_text_of(target)} = ...': un 'str' se lee por indice "
                    "pero no se escribe (las cadenas son inmutables). Construye "
                    "otra: concatena las partes ('+') o usa 'text.replace'",
                    line=node.ln, column=node.col,
                ))
                return value_type
            elemento = self._element_type(base_type)
            self._check_write(node, "el elemento", elemento, value_type)
            hook = self._write_hook(base_type)
            if hook is not None:
                # 'v[i] = x' lo escribe el '__index_set__': es una llamada, y
                # su indice se comprueba como un argumento (H01)
                mapa = self._type_map_of(hook, base_type)
                self._check_index_type(
                    target, index_type,
                    type_service.substitute(hook.param_types[1], mapa),
                    "el 2.o parametro del '__index_set__' de "
                    f"'{core_nominal_name(self._canonical(base_type))}'")
                self._record_instance(hook, mapa, node)
            else:
                self._owner_assignment(node, elemento)
            return value_type
        return self.visit_expr(target) or value_type

    def _check_writable(self, base, action: str, node) -> None:
        """Reporta que se MODIFICA lo que designa ``base`` y no se puede.

        ``SEM015`` si el motivo es un puntero de solo lectura, ``SEM003`` si
        es un nombre que no es mutable (un ``const``, lo que liga un patron o
        un ``catch``). La posicion es la de la sentencia que escribe o la de
        la llamada."""
        reason = self._read_only_reason(base)
        if reason is None:
            return
        error_class, why = reason
        self.ctx.error(error_class(
            f"{action} no se puede: {why}",
            line=node.ln, column=node.col,
        ))

    def _read_only_reason(self, base):
        """¿Se puede MODIFICAR lo que designa ``base``? ``None`` si sí (o si
        no se sabe), o ``(clase de error, motivo)`` si no.

        Se baja por los ``.campo`` y los ``[i]`` crudos hasta lo primero que
        decide: un PUNTERO decide por su ``mutable`` (escribir a traves de el
        llega a lo apuntado, de quien sea: es la regla de ``const``
        superficial de C, la misma que ya aplicaba ``p.n = 7``), y un NOMBRE
        que no es puntero decide por si es mutable. Un temporal (el resultado
        de una llamada) se puede modificar; la copia que entrega un
        ``__index__`` es otro error (``SEM041``). Tipo desconocido: no se
        afirma nada (cero falsos positivos)."""
        e = base
        while True:
            symbol = None
            if isinstance(e, ast.Identifier):
                symbol = self.ctx.scope.resolve_value(e.name)
                if symbol is None or symbol.kind not in (SymbolKind.VAR,
                                                         SymbolKind.PARAM):
                    return None
                frame = self._capture_of(symbol, e.name, record=False)
                if frame is not None:
                    # lo capturado se LEE: ni el valor ni, si es un puntero,
                    # lo apuntado (aunque sea un 'ptr mutable')
                    error_class = (SemanticError.ReadOnlyPointerWriteError
                                   if _pointer_core(symbol.type) is not None
                                   else SemanticError.ImmutableAssignmentError)
                    return (error_class, _captured_reason(e.name, frame))
                typ = symbol.type
            else:
                typ = getattr(e, "restype", None)
            if typ is None or type_service.es_desconocido(typ):
                return None
            pointer = _pointer_core(typ)
            if pointer is not None:
                if pointer.mut:
                    return None
                return (SemanticError.ReadOnlyPointerWriteError,
                        f"'{_text_of(e)}' es un '{format_type(typ)}' (solo "
                        "lectura); declara el puntero como "
                        f"'{format_type(pointer_of(pointer.inner, mut=True))}'")
            if symbol is not None:
                if symbol.mutable or id(symbol) in self._writable_bindings:
                    return None
                inherited = self._pattern_read_only.get(id(symbol))
                if inherited is not None:
                    error_class, why = inherited
                    return (error_class,
                            f"'{e.name}' lo liga un patron sobre algo que no se "
                            f"puede modificar ({why})")
                return (SemanticError.ImmutableAssignmentError,
                        f"'{e.name}' es 'const', y lo que contiene tampoco se "
                        "modifica")
            if isinstance(e, ast.MemberAccess):
                e = e.obj
                continue
            if isinstance(e, ast.Index) and _pointer_core(
                    getattr(e.obj, "restype", None)) is not None:
                e = e.obj      # una celda de un bloque: decide su puntero
                continue
            return None

    def _check_write(self, node: ast.Assignment, que: str,
                         destino: Optional[Type],
                         value_type: Optional[Type]) -> None:
        """El valor que se escribe en un CAMPO o en un ELEMENTO es de su tipo.

        La rama del ``Identifier`` ya lo comprobaba; estas dos no, así que
        ``p.x = "a"`` y ``v[0] = "a"`` cruzaban el frontend enteros. Es la
        misma regla y el mismo diagnóstico: el destino tiene un tipo escrito
        y el valor tiene que caber en él.
        """
        if destino is None:
            return
        # "a el elemento" -> "al elemento" (la contraccion del español)
        a_que = f"al {que[3:]}" if que.startswith("el ") else f"a {que}"
        if _is_null_literal(node.value):
            if not type_service.unify_literal_null(destino):
                self.ctx.error(ASTError.TypeMismatchError(
                    f"'null' no es asignable {a_que} ('{destino!r}': no es "
                    "nullable)", line=node.ln, column=node.col,
                ))
        elif not self._accepts_value(destino, node.value, value_type,
                                    lambda e: setattr(node, "value", e)):
            self.ctx.error(ASTError.TypeMismatchError(
                f"no se puede asignar '{value_type!r}' {a_que} "
                f"('{destino!r}'){self._suggestion(destino, value_type)}",
                line=node.ln, column=node.col,
            ))

    def _element_type(self, obj_type: Optional[Type]) -> Optional[Type]:
        """Tipo que ``v[i] = x`` admite: el 3er parámetro de ``__index_set__``.

        No el retorno de ``__index__``: quien decide qué se puede ESCRIBIR es
        el hook de escritura, y un tipo podría declarar solo uno de los dos.
        El indexado crudo de un puntero (un bloque de ``mem``) escribe un
        elemento de lo apuntado.
        """
        hook = self._write_hook(obj_type)
        if hook is None:
            if obj_type is not None and obj_type.kind is TypeKind.POINTER:
                return obj_type.inner
            return None
        return type_service.substitute(hook.param_types[2],
                                       self._type_map_of(hook, obj_type))

    def _write_hook(self, obj_type: Optional[Type]) -> Optional[Symbol]:
        """El ``__index_set__`` que escribe ``v[i] = x``, o ``None``."""
        owner = core_nominal_name(self._canonical(obj_type)) \
            if obj_type is not None else None
        if owner is None:
            return None
        hook = self.ctx.table.lookup_hook(owner, HookKind.INDEX_SET)
        if hook is None or not hook.param_types or len(hook.param_types) != 3:
            return None
        return hook
