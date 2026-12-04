"""Miembros: x.f, métodos como valores, miembros de módulos y de tipos."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import META_TYPE, Type, core_nominal_name, function_of
from typing import Optional
from ... import type_service
from ...extensions import format_type
from ...symbol_table import Symbol, SymbolKind
from ..constants import _STR, _VOID
from ..node_utils import _text_of
from ..type_utils import _core, _is_bare_param, _is_pointer


class MembersAccessMixin:
    __slots__ = ()

    def _expr_member(self, node: ast.MemberAccess) -> Optional[Type]:
        obj = node.obj
        if node.member == "name":
            item = self._enum_item(obj)
            if item is not None:
                # el nombre de un item se conoce al COMPILAR, asi que el nodo
                # se sustituye por su cadena: no hay tabla que consultar en
                # ejecucion ni dato nuevo en el HIR. Es el mismo trato que
                # recibe 'min(int8)', que tambien se resuelve a su literal.
                node.nombre_de_item = item.name
                return _STR
        # cadena de imports (submodulos incluidos) en posicion de valor
        import_base = self._import_chain_symbol(obj)
        if import_base is not None:
            member = self._resolve_import_member(import_base, node)
            return self._member_value_type(member, node)
        if isinstance(obj, ast.MemberAccess):
            # 'pt.Punto.distancia': un metodo de un tipo de libreria. Un
            # ITEM ('lib.Color.Verde') sigue el camino de siempre.
            typ = self._type_with_method(obj, node.member)
            if typ is not None:
                return self._method_value(typ, node)
        if isinstance(obj, ast.Identifier):
            base = self.ctx.scope.resolve_value(obj.name)
            if base is None:
                # acceso estatico a un TIPO: 'Color.Rojo' (enum item)
                base = self.ctx.scope.resolve_type(obj.name)
            if base is None:
                # ni valor ni tipo: el nombre no existe. (Antes este error
                # estaba dentro de 'if base is not None' —no corria nunca— y la
                # linea siguiente usaba None: 'noexiste.x' era un ICE000.)
                self.ctx.error(SemanticError.UndefinedSymbolError(
                    f"'{obj.name}' no está declarado",
                    line=obj.ln, column=obj.col,
                ))
                return None
            self.ctx.usar(base, obj.ln, obj.col)
            if base.kind is SymbolKind.IMPORT:
                member = self._resolve_import_member(base, node)
                return self._member_value_type(member, node)
            if base.kind in (SymbolKind.ENUM, SymbolKind.STRUCT):
                return self._resolve_type_member(base, node)
            # instancia: 'p.x' -> campo del struct de su tipo
            return self._resolve_field(base.type, node)
        if isinstance(obj, ast.MemberAccess):
            # 'lib.Res<int, str>.Nada': la variante UNIDAD de un enum GENERICO
            # de una libreria es de la instancia escrita (y sin argumentos,
            # SEM027), como 'Res<int, str>.Nada' en su propia unidad
            enum = self._enum_by_path(obj)
            if enum is not None and (enum.type_params or obj.type_args):
                return self._resolve_type_member(enum, node)
        return self._resolve_field(self.visit_expr(obj), node)

    def _member_value_type(self, member: Optional[Symbol],
                         node: ast.MemberAccess) -> Optional[Type]:
        """El tipo de ``lib.x`` usado como valor: una funcion de la libreria
        es un valor ``fn(...) -> R`` (no su retorno, que era lo que daba)."""
        if member is None:
            return None
        if member.kind is SymbolKind.FUNCTION:
            return self._function_value(
                member, f"{_text_of(node.obj)}.{node.member}", node)
        return member.type

    def _type_with_method(self, expr, member_name: str) -> Optional[Symbol]:
        """El tipo que nombra ``expr`` si ``expr.miembro`` NO es uno de sus
        miembros (un campo, un item): entonces solo puede ser un metodo.

        Un item de enum (``Color.Verde``, ``lib.Figura.Nada``) se queda en el
        camino de siempre; esto solo intercepta lo que antes era un error o,
        peor, un acceso a un campo inexistente."""
        typ = self._named_type(expr)
        if typ is None or member_name in (typ.members or {}):
            return None
        return typ

    def _method_value(self, typ: Symbol,
                           node: ast.MemberAccess) -> Optional[Type]:
        """``Punto.distancia``: un metodo de ``@impl`` como VALOR.

        Su tipo es su firma tal cual, receptor incluido —ya es explicito en
        la declaracion—: ``fn(Punto ptr) -> int``. El objeto (``Punto``) no es
        un valor: se marca con el METATIPO, que es lo que un lector del HIR
        mira para saber que ``Punto.distancia`` nombra un metodo y no lee un
        campo. A quien pertenece lo dice el receptor del propio tipo.
        """
        written = f"{_text_of(node.obj)}.{node.member}"
        owner = type_service.canonical_name(typ, typ.name)
        method = self.ctx.table.lookup_dunder(owner, node.member)
        if method is None:
            self.ctx.error(SemanticError.UndefinedSymbolError(
                f"'{typ.name}' no define '{node.member}' (ni un "
                f"{'item' if typ.kind is SymbolKind.ENUM else 'metodo'} "
                "con ese nombre)",
                line=node.ln, column=node.col,
            ))
            return None
        reason = None
        if node.member.startswith("__"):
            reason = ("es un dunder: lo invoca el lenguaje o se llama sobre su "
                      "receptor, no se pasa como valor")
        elif typ.type_params:
            reason = (f"es de un tipo GENERICO ('{typ.name}<"
                      f"{', '.join(typ.type_params)}>'), y el valor tendria "
                      "que llevar sus tipos")
        elif method.type_params:
            reason = (f"es un metodo GENERICO ('{node.member}<"
                      f"{', '.join(method.type_params)}>'), como una funcion "
                      "generica: envuelvelo en una funcion con los tipos "
                      "escritos")
        else:
            receiver = (method.param_types or (None,))[0]
            if receiver is not None and not _is_pointer(receiver) \
                    and type_service.owns_resources(receiver, self.ctx.scope,
                                                    self.ctx.table):
                reason = ("recibe su receptor POR VALOR y tiene destructor: "
                          "llamado como funcion, el llamador le cederia un "
                          "dueño que el metodo no destruye. Declara el "
                          f"receptor '{format_type(receiver)} ptr'")
        if reason is not None:
            self.ctx.error(SemanticError.InvalidFunctionValueError(
                f"'{written}' no se puede usar como valor: {reason}",
                line=node.ln, column=node.col,
            ))
            return None
        node.obj.restype = META_TYPE
        return function_of(method.param_types or (), method.type or _VOID)

    def _resolve_import_member(self, base: Symbol, node) -> Optional[Symbol]:
        if base.members is None:
            return None  # libreria opaca (no cargada): permisivo, ya reportado
        member = base.members.get(node.member)
        motivo = (base.ocultos or {}).get(node.member) if member is None else None
        # El CODIGO sigue siendo SEM011 (contrato fijado en test_visibility:
        # lo oculto no se exporta); lo que cambia es que el mensaje dice POR
        # QUE, en vez de sugerir que el simbolo no existe.
        if motivo == "internal":
            self.ctx.error(SemanticError.UnknownLibraryMemberError(
                f"'{base.name}' no exporta '{node.member}': existe, pero es "
                "'internal' (exclusivo de su archivo)",
                line=node.ln, column=node.col,
            ))
        elif motivo == "private":
            self.ctx.error(SemanticError.UnknownLibraryMemberError(
                f"'{base.name}' no exporta '{node.member}' fuera de su paquete: "
                "es 'private' (solo visible dentro del mismo paquete)",
                line=node.ln, column=node.col,
            ))
        elif member is None:
            self.ctx.error(SemanticError.UnknownLibraryMemberError(
                f"'{base.name}' no exporta '{node.member}'",
                line=node.ln, column=node.col,
            ))
        return member

    def _resolve_type_member(self, base: Symbol, node) -> Optional[Type]:
        member = base.members.get(node.member) if base.members else None
        if member is None and self.ctx.table.lookup_dunder(
                type_service.canonical_name(base, base.name),
                node.member) is not None:
            # 'Punto.distancia': no es un campo ni un item, es un METODO
            return self._method_value(base, node)
        if member is None:
            if base.kind is SymbolKind.ENUM and node.member == "name":
                # 'TType.name' no existe: el nombre es de un ITEM, no del enum.
                self.ctx.error(SemanticError.UndefinedSymbolError(
                    f"'{base.name}' es el enum, no uno de sus items: el "
                    f"nombre se pide sobre el item ('{base.name}.ALGO.name')",
                    line=node.ln, column=node.col,
                ))
                return None
            self.ctx.error(SemanticError.UndefinedSymbolError(
                f"'{base.name}' no define '{node.member}'",
                line=node.ln, column=node.col,
            ))
            return None
        if member.kind is SymbolKind.ENUM_ITEM and (
                base.type_params or getattr(node.obj, "type_args", None)):
            # 'Res<int, str>.Nada': una variante UNIDAD de un enum generico
            # es de la instancia que se escribe
            instance, _ = self._enum_instance(base, node.obj, node.member)
            return instance
        return member.type

    def _resolve_field(self, obj_type: Optional[Type], node) -> Optional[Type]:
        owner = core_nominal_name(obj_type)
        if owner is None:
            # un PRIMITIVO no tiene campos (H04); desconocido: permisivo
            self._member_on_primitive(node, obj_type, called=False)
            return None
        if _is_bare_param(_core(obj_type), self._generic_params()):
            # 'x.campo' con 'x: T': ningun 'T' promete campos
            self._unbounded_member(obj_type, f"'.{node.member}'", node)
            return None
        # por nombre CANONICO: un struct de libreria llega como 'a.Error'.
        # Con 'resolve_type' solo, su campo quedaba sin tipo y todo lo que
        # dependia de el se decidia a ciegas ('len(e.msg)' fallaba en
        # ejecucion con RT006, y un campo mal escrito no se reportaba).
        struct_sym = type_service.resolve_canonical(owner, self.ctx.scope)
        if struct_sym is None or not struct_sym.members:
            return None
        member = struct_sym.members.get(node.member)
        if member is None:
            self.ctx.error(SemanticError.UndefinedSymbolError(
                f"'{owner}' no tiene un campo '{node.member}'",
                line=node.ln, column=node.col,
            ))
            return None
        # el campo se declaro con los PARAMETROS del generico; visto a traves
        # de un uso concreto ('Vector<int>') vale su sustitucion.
        return type_service.substitute(
            member.type, type_service.bindings(struct_sym, _core(obj_type)))
