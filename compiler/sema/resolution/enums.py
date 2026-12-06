"""Consultas sobre enums: variantes, instancias genéricas y conversión de un entero a enum."""

from __future__ import annotations

import dataclasses
from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional, Tuple
from .. import type_service
from ..symbol_table import Symbol, SymbolKind
from .node_utils import _text_of


class EnumsMixin:
    __slots__ = ()

    def _enum_of(self, t: Optional[Type]) -> Optional[Symbol]:
        """El ``Symbol`` del enum que nombra ``t`` (canonicalizándolo antes), o ``None``."""
        if t is None or t.kind is not TypeKind.NOMINAL or not t.name:
            return None
        canonico = type_service.canonical(t, self.ctx.scope)
        # un enum importado con otro alias viaja con el nombre de su export
        simbolo = type_service.resolve_canonical(canonico.name, self.ctx.scope)
        if simbolo is None or simbolo.kind is not SymbolKind.ENUM \
                or not simbolo.members:
            return None
        return simbolo

    def _enum_by_path(self, obj) -> Optional[Symbol]:
        """El ``enum`` que nombra ``obj``: ``Figura`` o ``fig.Figura``; ``None`` si no es uno."""
        if isinstance(obj, ast.Identifier):
            simbolo = self.ctx.scope.resolve_type(obj.name)
        elif isinstance(obj, ast.MemberAccess):
            simbolo = type_service.lookup_type_path(
                _text_of(obj), self.ctx.scope).symbol
        else:
            return None
        if simbolo is None or simbolo.kind is not SymbolKind.ENUM:
            return None
        return simbolo

    def _variant_instance(self, variant: Symbol, enum: Optional[Symbol],
                          callee) -> Symbol:
        """La variante vista desde la instancia que escribe ``callee``
        (``Res<int, str>.Ok`` tiene payload ``int``).

        Sin argumentos de tipo, SEM027 y payload desconocido, para no
        encadenar errores.
        """
        if enum is None:
            enum = self._enum_of_item(variant)
            if enum is None or not enum.type_params:
                return variant
            self.ctx.error(SemanticError.TypeArityError(
                f"'{variant.name}' es una variante del enum GENERICO "
                f"'{enum.name}<{', '.join(enum.type_params)}>': escribela con "
                f"su enum y sus tipos, '{enum.name}<...>.{variant.name}'",
                line=callee.ln, column=callee.col,
            ))
            return dataclasses.replace(
                variant, type=None,
                param_types=tuple(None for _ in variant.param_types))
        if not enum.type_params and not getattr(callee.obj, "type_args", None):
            return variant
        instance, mapa = self._enum_instance(enum, callee.obj, variant.name)
        if instance is None:
            return dataclasses.replace(
                variant, type=None,
                param_types=tuple(None for _ in variant.param_types))
        return dataclasses.replace(
            variant, type=instance,
            param_types=tuple(type_service.substitute(t, mapa)
                              for t in variant.param_types))

    def _enum_instance(self, enum: Symbol, written,
                       member: str) -> Tuple[Optional[Type], dict]:
        """El tipo que nombra ``written`` (``Res<int, str>``) y su mapa
        ``parámetro -> argumento``; los argumentos no se deducen (SEM027).
        ``(None, {})`` tras un error."""
        written_args = getattr(written, "type_args", None) or []
        if enum.type_params and not written_args:
            self.ctx.error(SemanticError.TypeArityError(
                f"'{enum.name}' es un enum GENERICO "
                f"(<{', '.join(enum.type_params)}>): sus variantes se escriben "
                f"con los tipos, '{_text_of(written)}<...>.{member}'",
                line=written.ln, column=written.col,
            ))
            return None, {}
        args = self.types.bind_call(written, enum)
        if not enum.type_params or len(args) != len(enum.type_params):
            return None, {}      # SEM027 ya dicho por 'bind_call'
        instance = Type(TypeKind.NOMINAL, name=enum.type.name, args=tuple(args))
        return instance, dict(zip(enum.type_params, args))

    def _enum_of_item(self, item: Symbol) -> Optional[Symbol]:
        """El ``enum`` al que pertenece la variante ``item``."""
        if item.type is None or not item.type.name:
            return None
        enum = type_service.resolve_canonical(item.type.name, self.ctx.scope)
        if enum is None or enum.kind is not SymbolKind.ENUM:
            return None
        return enum

    def _enum_cast(self, origen: Optional[Type], destino: Optional[Type],
                      node: ast.CastExpr) -> bool:
        """``cast<int>(TType.PLUS)`` y ``cast<TType>(10)`` entre un enum sin
        payload e ``int``; ``True`` si la conversión es de este tipo.

        Un literal hacia el enum tiene que ser uno de sus valores declarados.
        """
        hacia_int = self._enum_items(origen) is not None and \
            destino is not None and destino.kind is TypeKind.INT
        items = self._enum_items(destino)
        desde_int = items is not None and origen is not None \
            and origen.kind is TypeKind.INT
        if not hacia_int and not desde_int:
            return False
        if desde_int and isinstance(node.value, ast.Literal):
            valores = {s.const_value for s in items.values()
                       if s.const_value is not None}
            if node.value.value not in valores:
                declarados = ", ".join(
                    f"{n}={s.const_value}" for n, s in sorted(items.items())
                    if s.const_value is not None)
                self.ctx.error(SemanticError.InvalidCastError(
                    f"{node.value.value} no es un valor de "
                    f"'{destino!r}' ({declarados}): un enum solo tiene los "
                    "valores que declara",
                    line=node.ln, column=node.col,
                ))
                return True   # ya reportado: no encadenar un SEM016
        return True

    def _enum_items(self, t: Optional[Type]) -> Optional[dict]:
        """Los items de ``t`` si es un enum sin payload; ``None`` si no."""
        if t is None or t.kind is not TypeKind.NOMINAL or not t.name:
            return None
        # primero por el canónico: dentro de la librería no hay alias que seguir
        simbolo = self._enum_of(t)
        if simbolo is None:
            simbolo = type_service.lookup_type_path(t.name, self.ctx.scope).symbol
        if simbolo is None or simbolo.kind is not SymbolKind.ENUM \
                or not simbolo.members:
            return None
        if any(s.param_types for s in simbolo.members.values()):
            return None
        return simbolo.members

    def _enum_item(self, obj) -> Optional[Symbol]:
        """El item que nombra ``obj`` escrito (``TType.PLUS`` o ``PLUS``), o
        ``None``; una variable de tipo enum no cuenta."""
        if isinstance(obj, ast.Identifier):
            simbolo = self.ctx.scope.resolve_value(obj.name)
        elif isinstance(obj, ast.MemberAccess):
            dueno = self._enum_by_path(obj.obj)
            if dueno is None:
                return None
            simbolo = (dueno.members or {}).get(obj.member)
        else:
            return None
        if simbolo is not None and simbolo.kind is SymbolKind.ENUM_ITEM:
            return simbolo
        return None

    def _is_enum_type(self, t: Optional[Type]) -> bool:
        """¿``t`` es un nominal que resuelve a un ``enum``?"""
        if t is None or t.kind is not TypeKind.NOMINAL or t.name is None:
            return False
        result = type_service.lookup_type_path(t.name, self.ctx.scope)
        return (result.symbol is not None
                and result.symbol.kind is SymbolKind.ENUM)
