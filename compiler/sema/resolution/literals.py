"""Literales: escalares, f-strings y literales de struct con sus campos.

Parte de la resolución de scopes: un mixin de
``resolver.ScopeResolver``, que comparte su estado (``self.ctx``,
``self.locals``...). Movido sin cambios desde ``scope_resolver.py``.
"""

from __future__ import annotations

from compiler.errors import ASTError, SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional
from .. import type_service
from ..symbol_table import Symbol, SymbolKind
from .constants import _STR
from .node_utils import _is_null_literal


class LiteralsMixin:
    __slots__ = ()

    #: Rango de 'int': 64 bits CON SIGNO, como declara el sistema de tipos.
    #: No es simetrico (el minimo existe, su opuesto no), y por eso el parser
    #: pliega el '-' pegado a un literal antes de llegar aqui.
    _INT_MIN = -(1 << 63)

    _INT_MAX = (1 << 63) - 1

    def _expr_literal(self, node: ast.Literal) -> Optional[Type]:
        # Un literal entero que no cabe en 'int' no llegaba a ser un error:
        # el frontend lo aceptaba y el emisor del HIR reventaba con un
        # 'ValueError' de protobuf sin posicion ni mensaje del lenguaje. Un
        # numero escrito mas grande de lo que el tipo puede guardar es un
        # error del programa, y se reporta como tal.
        if node.literal_kind == "int" and isinstance(node.value, int) \
                and not (self._INT_MIN <= node.value <= self._INT_MAX):
            self.ctx.error(ASTError.TypeMismatchError(
                f"el literal {node.value} no cabe en 'int' "
                f"(rango [{self._INT_MIN}, {self._INT_MAX}])",
                line=node.ln, column=node.col,
            ))
        return node.restype

    def _expr_interp(self, node: ast.InterpolatedString) -> Optional[Type]:
        for part in node.parts:
            if not isinstance(part, str):
                self.visit_expr(part)
        return _STR

    def _expr_formatted(self, node: ast.FormattedValue) -> Optional[Type]:
        """``{x!r:08b}``: el formato tiene que tener sentido para el TIPO.

        Un formato que no corresponde no produce un texto raro: es un error.
        ``d x X b o`` son de enteros (``int``, ``byte``), ``f`` y la precision
        de ``float``, el ``0`` de relleno de un numero; el ancho, de todo. La
        representacion (``!r``) de algo con un puntero no se sabe escribir: lo
        apuntado puede volver a apuntar al mismo sitio y el texto no
        terminaria."""
        tipo = self.visit_expr(node.value)
        if tipo is None or type_service.es_desconocido(tipo):
            return tipo
        import re
        m = re.fullmatch(r"(0?)([1-9][0-9]*)?(\.[0-9]+)?([dxXbof]?)", node.format_spec)
        cero, _ancho, precision, clase = m.groups() if m else ("", None, None, "")
        def mal(motivo: str) -> None:
            self.ctx.error(ASTError.TypeMismatchError(
                f"'{{...:{node.format_spec}}}' sobre un '{tipo!r}': {motivo}",
                line=node.ln, column=node.col,
            ))
        base = tipo
        numerico = base.kind in (TypeKind.INT, TypeKind.BYTE, TypeKind.FLOAT)
        if clase in ("d", "x", "X", "b", "o") and base.kind not in (TypeKind.INT, TypeKind.BYTE):
            mal(f"'{clase}' es un formato de enteros ('int', 'byte')")
        elif clase == "f" and base.kind is not TypeKind.FLOAT:
            mal("'f' es un formato de 'float'")
        elif precision and clase != "f":
            mal("la precision ('.2') va con 'f', que es de 'float'")
        elif cero and not numerico:
            mal("el relleno con ceros es de numeros")
        elif node.conversion == "r" and clase:
            mal("'!r' ya da un texto: con el va solo el ancho")
        if node.conversion == "r" and self._has_pointer(tipo, set()):
            self.ctx.error(ASTError.TypeMismatchError(
                f"'!r' de un '{tipo!r}', que lleva un puntero: lo apuntado puede "
                "volver a apuntar a si mismo y la representacion no terminaria. "
                "Escribe los campos que quieras ver",
                line=node.ln, column=node.col,
            ))
        return tipo

    def _has_pointer(self, t: Optional[Type], vistos: set) -> bool:
        """¿Un valor de tipo ``t`` lleva un puntero (en si, o en un campo, un
        payload o lo que envuelve)?"""
        if t is None or t in vistos:
            return False
        vistos.add(t)
        if t.kind is TypeKind.POINTER:
            return True
        if t.kind in (TypeKind.NULLABLE, TypeKind.ERROR):
            return self._has_pointer(t.inner, vistos)
        simbolo = self._nominal_symbol(t)
        if simbolo is None or not simbolo.members:
            return False
        mapa = type_service.bindings(simbolo, self._nominal_of(t))
        if simbolo.kind is SymbolKind.STRUCT:
            return any(self._has_pointer(type_service.substitute(c.type, mapa), vistos)
                       for c in simbolo.members.values())
        if simbolo.kind is SymbolKind.ENUM:
            return any(self._has_pointer(p, vistos)
                       for item in simbolo.members.values()
                       for p in (item.param_types or ()))
        return False

    def _expr_struct_literal(self, node: ast.StructLiteral) -> Optional[Type]:
        """``T{ campo: expr, ... }``: valida que ``T`` sea un struct y que
        los campos escritos existan (y no se repitan). Los tipos de cada
        valor se dejan a la Fase 3 salvo lo gratis (mismo criterio permisivo).
        El tipo resultante es el nominal ``T`` (``node.restype``).

        ``T`` puede venir CUALIFICADO (``point.Point{ x: 1 }``): se resuelve
        por el mismo camino que una anotación (``lookup_type_path``, que
        atraviesa los miembros del módulo importado) y el nombre se
        CANONICALIZA al que declaró la librería — si no, el literal produce
        un nominal ``point.Point`` que nunca unifica con el ``Point`` que
        devuelven las funciones de esa misma librería."""
        written = node.type_name
        result = type_service.lookup_type_path(written, self.ctx.scope)
        struct_sym = result.symbol if \
            result.status is type_service.TypeLookup.OK else None
        if result.status is type_service.TypeLookup.OPAQUE:
            # librería que no cargó: el error real ya se reportó en el
            # '#import'; callar evita la cascada (mismo criterio que
            # type_resolver._check_nominal).
            for value in node.values:
                self.visit_expr(value)
                self._has_owner(value)
            return node.restype
        if struct_sym is None:
            self.ctx.error(ASTError.UnknownTypeError(
                f"el tipo '{written}' no está declarado (struct)",
                line=node.ln, column=node.col,
            ))
        elif struct_sym.kind is not SymbolKind.STRUCT:
            self.ctx.error(ASTError.UnknownTypeError(
                f"'{node.type_name}' no es un struct: no puede instanciarse "
                "con '{...}'", line=node.ln, column=node.col,
            ))
        else:
            # nombre CANONICO ('Point', no 'point.Point') + argumentos de tipo
            # validados y aridad comprobada: la MISMA regla que una anotación,
            # y por eso vive en el binder de tipos y no aquí.
            self.types.bind_struct_literal(node, struct_sym)
            mapa = type_service.bindings(struct_sym, node.restype)
            # un generico SIN argumentos utilizables (aridad ya reportada) no
            # se puede sustituir: comparar contra la 'T' sin ligar produciria
            # una cascada de AST006 derivados del SEM027 que ya se emitio.
            comprobar_valores = bool(mapa) or not struct_sym.type_params
            fields = struct_sym.members or {}
            seen: set = set()
            for indice, (fname, value) in enumerate(
                    zip(node.field_names, node.values)):
                value_type = self.visit_expr(value)
                # el valor pasa a ser el CAMPO de este literal: su dueno es el
                # struct que se esta construyendo, no un temporal suelto.
                self._has_owner(value)
                if fname in seen:
                    self.ctx.error(SemanticError.DuplicateSymbolError(
                        f"campo '{fname}' repetido en el literal de "
                        f"'{written}'", line=node.ln, column=node.col,
                    ))
                elif fname not in fields:
                    self.ctx.error(SemanticError.UndefinedSymbolError(
                        f"'{written}' no tiene un campo '{fname}'",
                        line=node.ln, column=node.col,
                    ))
                elif comprobar_valores:
                    self._check_field_value(
                        written, fname, value, value_type, fields[fname], mapa,
                        lambda e, i=indice: node.values.__setitem__(i, e))
                    self._owner_field(
                        fname, value,
                        type_service.substitute(fields[fname].type, mapa))
                seen.add(fname)
            self._check_missing_fields(written, struct_sym, seen, node)
            return node.restype
        for value in node.values:
            self.visit_expr(value)
        return node.restype

    def _check_field_value(self, written: str, fname: str, value,
                           value_type: Optional[Type], field_sym: Symbol,
                           mapa: dict, poner=None) -> None:
        """El valor escrito para un campo es asignable al TIPO del campo.

        El campo se declaró con los PARÁMETROS del genérico, así que se
        sustituye antes de comparar: el campo ``T d`` visto desde un
        ``Caja<int>{ d: ... }`` exige un ``int``. Sin esta comprobación el
        literal era el agujero por el que un genérico se construía con el
        contenido equivocado — y luego su tipo decía otra cosa.

        Mismo criterio permisivo que init/asignación/llamada: un tipo
        desconocido pasa, y la compatibilidad la decide ``_arg_assignable``.
        """
        esperado = type_service.substitute(field_sym.type, mapa)
        ln = getattr(value, "ln", 0)
        col = getattr(value, "col", 0)
        if _is_null_literal(value):
            if not type_service.unify_literal_null(esperado):
                self.ctx.error(ASTError.TypeMismatchError(
                    f"campo '{fname}' de '{written}': 'null' no es asignable "
                    f"a '{esperado!r}' (no es nullable)", line=ln, column=col,
                ))
        elif not self._accepts_value(esperado, value, value_type,
                                    poner or (lambda e: None)):
            self.ctx.error(ASTError.TypeMismatchError(
                f"campo '{fname}' de '{written}': se esperaba "
                f"'{esperado!r}', se encontró '{value_type!r}'"
                f"{self._suggestion(esperado, value_type)}",
                line=ln, column=col,
            ))

    def _check_missing_fields(self, written: str, struct_sym: Symbol,
                                escritos: set, node) -> None:
        """Un literal nombra TODOS los campos del struct (``SEM028``).

        No hay valores por defecto: un campo que el literal no escribe no
        existe en el valor construido, y leerlo reventaba en runtime lejos de
        la causa. Solo se comprueba si el struct declara campos — un símbolo
        sin miembros es un tipo opaco de librería, del que no se sabe.
        """
        campos = struct_sym.members
        if not campos:
            return
        faltan = [n for n in campos if n not in escritos]
        if not faltan:
            return
        self.ctx.error(SemanticError.IncompleteStructLiteralError(
            f"el literal de '{written}' no da valor a "
            f"{', '.join(repr(n) for n in faltan)}: un struct se construye "
            "con todos sus campos (no hay valores por defecto)",
            line=node.ln, column=node.col,
        ))
