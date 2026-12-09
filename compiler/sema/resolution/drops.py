"""Destrucción: qué valores tienen destructor y los drops que se anotan al cerrar un ámbito."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind, core_nominal_name, unwrap
from typing import List, Optional
from .. import type_service
from ..hooks import HookKind
from ..symbol_table import SymbolKind
from .node_utils import _freed_names
from .type_utils import _is_pointer


class DropsMixin:
    __slots__ = ()

    #: aviso de un '__free__' que se olvida de un campo con recursos
    NOTE_UNRELEASED_FIELD = "NOTE002"

    def _unreleased_fields(self, fn: ast.FunctionDecl) -> None:
        """NOTE002: un ``__free__`` sin ningún ``free`` que nombre un campo
        que posee recursos. Es aviso: el campo puede soltarse por otra vía."""
        if fn.dunder != "free" or not fn.params:
            return
        dueno = core_nominal_name(self._canonical(fn.params[0].restype))
        if dueno is None:
            return
        simbolo = type_service.lookup_type_path(dueno, self.ctx.scope).symbol
        if simbolo is None or not simbolo.members:
            return
        soltados = _freed_names(fn.body)
        for nombre, campo in simbolo.members.items():
            if campo.kind is not SymbolKind.FIELD:
                continue
            if not type_service.owns_resources(campo.type, self.ctx.scope,
                                               self.ctx.table):
                continue
            if nombre in soltados:
                continue
            self.ctx.notes.append({
                "code": self.NOTE_UNRELEASED_FIELD,
                "message": (
                    f"'{fn.name}' de '{dueno}' no suelta el campo '{nombre}', "
                    f"que posee recursos. Al declarar '__free__' el tipo se "
                    f"hace cargo de sus campos y el compilador ya no baja a "
                    f"ellos: escribe 'free &{fn.params[0].name}.{nombre};' o "
                    f"quita el '__free__' para que se destruyan solos"),
                "file": self.ctx.source_path, "line": fn.ln, "column": fn.col,
            })

    def _annotate_drops(self, block: ast.Block) -> None:
        """Anota en ``block.drops`` los locales y parámetros poseídos que
        mueren al cerrarlo, en orden inverso al de declaración.

        Se llama con el scope todavía abierto. En ejecución solo se destruye
        lo que siga vivo.
        """
        ctx = self.ctx
        drops: List[ast.Drop] = []
        genericos = self._generic_params()
        for symbol in ctx.scope.values.values():
            if symbol.kind is SymbolKind.PARAM:
                if not self._owned_parameter(symbol):
                    continue
            elif symbol.kind is not SymbolKind.VAR:
                continue
            tipo = symbol.type
            if genericos and type_service.mentions_param(tipo, genericos):
                # lo decide la instancia: se destruye por su tipo
                if not _is_pointer(tipo):
                    drops.append(ast.Drop(path=[symbol.name], by_type=True))
                continue
            if symbol.kind is SymbolKind.VAR and (
                    type_service.es_desconocido(tipo)
                    or type_service.is_bare_error(tipo)):
                # 'catch (e)' sin tipo: el tipo se sabe al ejecutar
                drops.append(ast.Drop(path=[symbol.name], by_type=True))
                continue
            if not type_service.owns_resources(tipo, ctx.scope, ctx.table):
                continue
            self._flatten_drops(tipo, [symbol.name], drops)
        drops.reverse()
        block.drops = drops

    def _flatten_drops(self, t: Optional[Type], ruta: List[str],
                       salida: List[ast.Drop]) -> None:
        """Traduce "este valor posee recursos" a destrucciones concretas.

        Si el tipo declara ``__free__``, una sola destrucción; si no, se baja
        a los campos que poseen (rutas ``e.c.b``).
        """
        hook = self._destructor_of(t)
        if hook is not None:
            salida.append(ast.Drop(path=list(ruta), hook=hook))
            return
        simbolo = self._nominal_symbol(t)
        # sin ruta estática se destruye por su tipo: un bloque, un enum, un 'T'
        genericos = self._generic_params()
        if t is not None and (
                t.kind is TypeKind.POINTER
                or (simbolo is not None and simbolo.kind is SymbolKind.ENUM)
                or (genericos and type_service.mentions_param(t, genericos))):
            salida.append(ast.Drop(path=list(ruta), by_type=True))
            return
        if simbolo is None or not simbolo.members:
            return
        # el campo 'T' de 'Caja<R>' es 'R'
        mapa = type_service.bindings(simbolo, self._nominal_of(t))
        # no se invierte aquí: '_annotate_drops' invierte la lista completa
        for campo in simbolo.members.values():
            concreto = type_service.substitute(campo.type, mapa)
            if type_service.field_owns_resources(concreto, self.ctx.scope,
                                                 self.ctx.table):
                self._flatten_drops(concreto, ruta + [campo.name], salida)

    @staticmethod
    def _nominal_of(t: Optional[Type]) -> Optional[Type]:
        """El nominal bajo ``t`` (sin ``T?`` ni ``error T``), con sus argumentos de tipo."""
        return unwrap(t, TypeKind.NULLABLE, TypeKind.ERROR)

    def _nominal_symbol(self, t: Optional[Type]):
        """El ``Symbol`` del nominal bajo ``t`` (sin ``T?`` ni ``error T``; nunca bajo ``ptr``)."""
        t = unwrap(t, TypeKind.NULLABLE, TypeKind.ERROR)
        if t is None or t.kind is not TypeKind.NOMINAL or t.name is None:
            return None
        # por nombre canónico: el import puede usar otro alias
        return type_service.resolve_canonical(t.name, self.ctx.scope)

    def _destructor_of(self, t: Optional[Type]):
        """El ``__free__`` declarado por el tipo nominal bajo ``t``, o ``None``."""
        return self._type_hook(t, HookKind.FREE)

    def _is_owned_local(self, expr, tipo: Optional[Type]) -> bool:
        """¿``expr`` es un local, parámetro por valor o campo suyo, con
        destructor, que un ``throw`` puede ceder? No si es global, capturado
        o pasa por un puntero."""
        if not type_service.owns_resources(tipo, self.ctx.scope,
                                           self.ctx.table):
            return False
        raiz = expr
        while isinstance(raiz, ast.MemberAccess):
            raiz = raiz.obj
            if isinstance(raiz, ast.MemberAccess) and \
                    _is_pointer(getattr(raiz, "restype", None)):
                return False
        if not isinstance(raiz, ast.Identifier):
            return False
        simbolo = self.ctx.scope.resolve_value(raiz.name)
        if simbolo is None or simbolo.kind not in (SymbolKind.VAR,
                                                   SymbolKind.PARAM):
            return False
        if self.ctx.table.global_scope.values.get(raiz.name) is simbolo:
            return False
        if self._capture_of(simbolo, raiz.name, record=False) is not None:
            return False    # lo capturado es prestado: no se cede
        return raiz is expr or not _is_pointer(simbolo.type)

    @staticmethod
    def _has_owner(expr: Optional[ast.Expression]) -> None:
        """El valor de ``expr`` pasa a manos de alguien: no es un temporal."""
        if expr is not None and getattr(expr, "temp_drop", None) is not None:
            expr.temp_drop = None
        if expr is not None and getattr(expr, "temp_by_type", False):
            expr.temp_by_type = False
