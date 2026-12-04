"""Consultas sobre enums: sus variantes, sus instancias genéricas y la
 conversión de un entero a enum.

Parte de la resolución de scopes: un mixin de
``resolver.ScopeResolver``, que comparte su estado (``self.ctx``,
``self.locals``...). Movido sin cambios desde ``scope_resolver.py``.
"""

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
        """El ``Symbol`` del enum que nombra ``t``, o ``None`` si no lo es.

        El tipo llega de la tabla de simbolos, asi que NO esta canonicalizado:
        pasa por ``type_service.canonical`` antes de buscar en ninguna tabla.
        """
        if t is None or t.kind is not TypeKind.NOMINAL or not t.name:
            return None
        canonico = type_service.canonical(t, self.ctx.scope)
        # 'resolve_canonical' y no 'resolve_type': un enum de libreria
        # importado con otro alias ('geo.figura as fig') viaja como
        # 'figura.Figura', que el scope del consumidor no tiene registrado.
        # Sin encontrarlo, el aviso de 'match' no exhaustivo (SEM030) callaba.
        simbolo = type_service.resolve_canonical(canonico.name, self.ctx.scope)
        if simbolo is None or simbolo.kind is not SymbolKind.ENUM \
                or not simbolo.members:
            return None
        return simbolo

    def _enum_by_path(self, obj) -> Optional[Symbol]:
        """El ``enum`` que nombra ``obj``: ``Figura`` (local) o ``fig.Figura``
        (de una libreria, por la ruta de su import). ``None`` si no es uno.

        Las variantes se nombraban solo con un identificador delante, asi
        que con un enum de libreria nada funcionaba por su ruta: construir o
        desestructurar ``fig.Figura.Circulo(r)`` no ligaba ``r`` (SEM001) y el
        ``match`` no se comprobaba.
        """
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
        """La variante ``variant`` VISTA desde la instancia que escribe
        ``callee``: ``Res<int, str>.Ok`` construye un ``Res<int, str>`` con un
        payload ``int``. Para un enum que no es generico es la variante tal
        cual. Si faltan los argumentos (o la variante se escribe pelada,
        ``Ok(5)``), SEM027 y una variante de payload desconocido, para no
        encadenar errores en los argumentos."""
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
        ``parametro -> argumento``. Un enum generico exige sus argumentos
        escritos (SEM027 si faltan o sobran: sin ellos no se sabe de que
        ``Res`` se trata, y no se deducen). ``(None, {})`` tras un error."""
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
        """``cast<int>(TType.PLUS)`` y ``cast<TType>(10)``.

        Un enum SIN payload es un entero con nombre —lo es en el HIR, en el
        interprete y en el target web—, asi que convertirlo no cambia el
        valor: solo se gana o se pierde el nombre. No entra en
        ``_NATIVE_CASTS`` porque esa tabla va por ``TypeKind`` y un enum es
        NOMINAL: aceptarlo ahi habria abierto la conversion a cualquier
        struct.

        De ``int`` a enum se comprueba que el literal SEA uno de los valores
        declarados. Es la mitad que hace la conversion segura: sin ella,
        ``cast<TType>(999)`` produciria un valor de un tipo que no tiene ese
        valor, y el ``match`` exhaustivo que el compilador verifica dejaria de
        cubrirlo. Un valor calculado no se puede comprobar y pasa.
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
                return True   # ya se reporto: no encadenar un SEM016 encima
        return True

    def _enum_items(self, t: Optional[Type]) -> Optional[dict]:
        """Los items de ``t`` si es un enum SIN payload; ``None`` si no lo es.

        Con payload el enum es un tipo suma y sus valores dejan de ser
        enteros, asi que la conversion no significa nada.
        """
        if t is None or t.kind is not TypeKind.NOMINAL or not t.name:
            return None
        # Primero por el nombre CANONICO (como '_enum_of'): dentro de la
        # propia libreria el tipo se llama 'frontend.TType', y buscarlo como
        # RUTA tomaba 'frontend' por un alias de import que ahi no existe
        # -> SEM016 sobre un 'cast<int>(t)' valido.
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
        """El ITEM que nombra ``obj`` (``TType.PLUS`` o ``PLUS``), o ``None``.

        Solo la forma ESCRITA: una variable de tipo enum no vale, porque su
        item no se sabe hasta ejecutar y este atributo se resuelve al
        compilar. El diagnostico de ese caso lo da el camino normal ('no
        tiene un campo name'), que ya dice donde mirar.
        """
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
        """¿``t`` es un tipo nominal que resuelve a un ``enum`` (simple o
        cualificado, ``Estado`` o ``col.hue.Color``)?"""
        if t is None or t.kind is not TypeKind.NOMINAL or t.name is None:
            return False
        result = type_service.lookup_type_path(t.name, self.ctx.scope)
        return (result.symbol is not None
                and result.symbol.kind is SymbolKind.ENUM)
