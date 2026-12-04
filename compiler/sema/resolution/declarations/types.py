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
        """Valida los tipos de los campos de un ``struct``.

        No hay cuerpo que recorrer, pero sus campos SI llevan anotaciones del
        usuario; cuando esto era una pasada aparte las alcanzaba su recorrido
        plano.
        """
        previous = self._enter_type_bounds(node)
        for field in node.fields:
            self.types.bind(field)
        self._bound_env, self._env_params = previous
        # TAMANO FINITO. Se comprueba aqui y no en 'collect' porque la
        # recursion mutua ('A' contiene 'B', 'B' contiene 'A') exige que los
        # dos esten ya declarados, y eso lo garantiza la pasada anterior.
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
        """Valida el PAYLOAD de las variantes de un ``enum``.

        Un enum de solo variantes unidad no tiene nada que validar aqui —son
        enteros— y por eso esta pasada no lo miraba. Con payload si: sus tipos
        los escribe el usuario, y valen las mismas reglas que un campo de
        struct.
        """
        previous = self._enter_type_bounds(node)
        for item in node.items:
            for indice, tipo in enumerate(item.payload_restypes):
                self._bind_payload(node, item, indice, tipo)
        self._bound_env, self._env_params = previous
        # el SIMBOLO de cada variante lleva el payload con el que se la
        # construye y se la desestructura: tiene que ser el canonico, igual
        # que el del arbol. 'collect' lo registro como estaba escrito ('P'),
        # y dentro de una libreria el literal de struct ya es 'lib.P': los
        # dos no unificaban y 'E.Uno(P{...})' era un AST006 falso en la
        # misma libreria que declara 'E' y 'P'. En el programa (sin unidad)
        # no pasaba porque los dos nombres coinciden.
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
        # TAMANO FINITO: 'enum E { V(E) }' se contiene a si mismo por valor,
        # igual que un campo de struct. La recursion legitima va por puntero
        # ('V(E ptr)'), que es como se escribe un arbol.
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
        """``[const] type T [= <expr>];`` — valida el INICIALIZADOR.

        El NOMBRE lo registra ``collect`` (pasada 1) contra el scope global;
        aquí solo se resuelve la expresión, igual que ``visit_top_level_stmt``
        hace con un ``VarDecl`` global.

        Sin esta entrada en el despacho el inicializador no lo visitaba nadie:
        un nombre inexistente cruzaba el frontend entero sin un solo
        diagnóstico y solo aparecía al ejecutar (``RT006``), con el
        ``restype`` de la expresión sin anotar dentro del HIR — que promete
        lo contrario a TODOS los backends, no solo al intérprete.
        """
        if self.ctx.scope is not self.ctx.table.global_scope:
            self._define_local_type(node)
        if node.value is None:
            return
        value_type = self.visit_expr(node.value)
        # 'type' es de primera clase: el inicializador tiene que PRODUCIR un
        # tipo. Con 'value_type' desconocido (None) no se reporta nada — misma
        # regla de cero falsos positivos que el resto de la pasada.
        if value_type is not None and not is_meta(value_type):
            self.ctx.error(ASTError.TypeMismatchError(
                f"el inicializador de 'type {node.name}' debe producir un "
                f"tipo, no '{value_type!r}': 'type' es un metatipo, así que "
                f"el valor tiene que salir de una expresión de tipo 'type' "
                f"(por ejemplo una llamada a una 'fn ... -> type')",
                line=node.ln, column=node.col,
            ))

    def _define_local_type(self, node: ast.TypeDecl) -> None:
        """``type T;`` dentro de una función: registra T en el scope ACTUAL.

        En el nivel superior lo hace ``collect`` (pasada 1), que solo recorre
        ``program.items``; aquí dentro no llegaba nadie y la declaración se
        descartaba EN SILENCIO —el fallo salía lejos, como un ``AST005`` en el
        primer uso—. Poder declararlo aquí es lo que hace de ``type`` un
        constructo de primera clase y no solo una entrada de librería.

        Se registra en los DOS namespaces por el mismo motivo que el global
        (ver ``collect._collect_type_decl``): ``type`` es un tipo de primera
        clase, así que el nombre vale como tipo (``const T x;``) y como valor
        (``return T;`` en una ``fn ... -> type``).

        La cache del binder se invalida porque este nombre puede SOMBREAR a un
        tipo global homónimo: lo cacheado antes de esta línea ya no vale.
        """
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
