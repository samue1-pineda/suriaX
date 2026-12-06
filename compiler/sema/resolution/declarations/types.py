"""Structs, enums y tipos declarados dentro de una función."""

from __future__ import annotations

from compiler.errors import ASTError, SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import META_TYPE, Type, TypeKind, is_meta, nominal
from ... import type_service
from ...symbol_table import Symbol, SymbolKind
from ..type_utils import _leaf_equal


class TypeDeclMixin:
    __slots__ = ()

    def bind_struct(self, node: ast.StructDecl) -> None:
        """Valida los tipos de los campos de un ``struct`` y que su tamaño sea finito."""
        previous = self._enter_type_bounds(node)
        for field in node.fields:
            self.types.bind(field)
        self._bound_env, self._env_params = previous
        # aquí y no en 'collect': con recursión mutua los dos ya están declarados
        ciclo = type_service.infinite_size_path(node.name, self.ctx.scope)
        if ciclo is not None:
            camino = f"{node.name}." + ".".join(ciclo)
            self.ctx.error(SemanticError.InfiniteSizeTypeError(
                f"'{node.name}' se contiene a si mismo por valor "
                f"({camino}): no tiene tamano finito. Para una estructura "
                f"recursiva usa un puntero ('{node.name} ptr'), que se refiere "
                f"en vez de contener",
                line=node.ln, column=node.col,
            ))

    def bind_enum(self, node: ast.EnumDecl) -> None:
        """Valida el payload de las variantes de un ``enum`` (las reglas de un
        campo) y guarda en cada variante el payload canónico."""
        previous = self._enter_type_bounds(node)
        for item in node.items:
            for indice, tipo in enumerate(item.payload_restypes):
                self._bind_payload(node, item, indice, tipo)
        self._bound_env, self._env_params = previous
        # 'collect' lo registró tal como se escribió
        simbolo = self.ctx.scope.resolve_type(node.name)
        if simbolo is not None and simbolo.kind is SymbolKind.ENUM and simbolo.members:
            for item in node.items:
                variante = simbolo.members.get(item.name)
                if variante is not None and item.payload_restypes:
                    variante.param_types = tuple(item.payload_restypes)

    def _bind_payload(self, node: ast.EnumDecl, item: ast.EnumItem,
                      indice: int, tipo: Type) -> None:
        donde = f"el valor {indice + 1} de '{node.name}.{item.name}'"
        canonico = self.types.check_type(tipo, item.ln, item.col)
        if canonico is not None:
            item.payload_restypes[indice] = canonico
            tipo = canonico
        if tipo is not None and tipo.kind is TypeKind.VOID:
            self.ctx.error(SemanticError.InvalidValueTypeError(
                f"'void' significa \"no hay valor\": no puede ser {donde}",
                line=item.ln, column=item.col,
            ))
            return
        # 'enum E { V(E) }' no tiene tamaño finito; 'V(E ptr)' sí
        if tipo is not None and tipo.kind is TypeKind.NOMINAL \
                and _leaf_equal(tipo.name, node.name):
            self.ctx.error(SemanticError.InfiniteSizeTypeError(
                f"'{node.name}' se contiene a si mismo por valor en "
                f"'{item.name}': no tiene tamano finito. Usa un puntero "
                f"('{item.name}({node.name} ptr)'), que se refiere en vez de "
                "contener",
                line=item.ln, column=item.col,
            ))
            return

    def _stmt_type_decl(self, node: ast.TypeDecl) -> None:
        """``[const] type T [= <expr>];``: registra ``T`` si es local y valida
        que el inicializador produzca un tipo."""
        if self.ctx.scope is not self.ctx.table.global_scope:
            self._define_local_type(node)
        if node.value is None:
            return
        value_type = self.visit_expr(node.value)
        if value_type is not None and not is_meta(value_type):
            self.ctx.error(ASTError.TypeMismatchError(
                f"el inicializador de 'type {node.name}' debe producir un "
                f"tipo, no '{value_type!r}': 'type' es un metatipo, así que "
                f"el valor tiene que salir de una expresión de tipo 'type' "
                f"(por ejemplo una llamada a una 'fn ... -> type')",
                line=node.ln, column=node.col,
            ))

    def _define_local_type(self, node: ast.TypeDecl) -> None:
        """``type T;`` dentro de una función: registra ``T`` en los dos
        namespaces del scope actual e invalida la caché del binder (puede
        sombrear un tipo global)."""
        mutable = node.qualifier != "const"
        symbol = Symbol(name=node.name, kind=SymbolKind.TYPE, ln=node.ln,
                        col=node.col, type=nominal(node.name), mutable=mutable)
        if not self.ctx.scope.define_type(symbol):
            self.ctx.error(SemanticError.DuplicateSymbolError(
                f"el tipo '{node.name}' ya está declarado en este scope",
                line=node.ln, column=node.col,
            ))
            return
        as_value = Symbol(name=node.name, kind=SymbolKind.TYPE, ln=node.ln,
                          col=node.col, type=META_TYPE, mutable=mutable)
        if not self.ctx.scope.define_value(as_value):
            self.ctx.error(SemanticError.DuplicateSymbolError(
                f"'{node.name}' colisiona con otro símbolo del mismo scope",
                line=node.ln, column=node.col,
            ))
            return
        self.types.invalidate()
        if self.locals is not None:
            self.locals[node.name] = as_value
