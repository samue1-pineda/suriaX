"""Exhaustividad y ramas repetidas o inalcanzables."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind, unwrap
from typing import Optional
from ... import type_service
from ...symbol_table import Symbol
from ..node_utils import _is_null_literal, _name_text


class ExhaustivenessMixin:
    __slots__ = ()

    def _unreachable_after_binding(self, node: ast.MatchStmt) -> None:
        """SEM046: una rama (que no sea ``case null``) detrás de ``case v``
        sobre un ``T?``, que ya encaja con todo lo no null."""
        binding = None
        for arm in node.cases:
            if binding is not None and not _is_null_literal(arm.pattern):
                self.ctx.error(SemanticError.DuplicateCaseError(
                    f"esta rama no se ejecuta nunca: 'case "
                    f"{binding.pattern.name}' (linea {binding.ln}) ya encaja "
                    "con todo valor que no sea null. Pon las ramas concretas "
                    "antes, o quita esta",
                    line=arm.ln, column=arm.col,
                ))
            elif binding is None and arm.binds:
                binding = arm

    def _optional_match_exhaustive(self, node: ast.MatchStmt,
                                   subject_type: Type, content: Type) -> None:
        """Aviso SEM030 si un ``match`` sobre un ``T?`` deja sin cubrir
        ``null`` o, si ``T`` es un enum, alguna variante. Una rama opaca lo calla."""
        enum = self._enum_of(content)
        null_covered = values_covered = opaque = some_values = False
        variants: set = set()
        for arm in node.cases:
            pattern = arm.pattern
            if arm.binds:
                values_covered = True
                continue
            if _is_null_literal(pattern):
                null_covered = True
                continue
            name = self._pattern_variant(pattern, enum) \
                if enum is not None else None
            if name is not None:
                variants.add(name)
                continue
            typ = getattr(pattern, "restype", None)
            typ = unwrap(typ, TypeKind.ERROR, keep_bare=True)
            if type_service.es_desconocido(typ) \
                    or type_service.is_bare_error(typ) \
                    or typ.kind is TypeKind.NULLABLE:
                opaque = True
            else:
                some_values = True
        if opaque:
            return
        missing = [] if null_covered else ["null"]
        if enum is not None and not values_covered and not some_values:
            missing += [v for v in enum.members if v not in variants]
        if not missing:
            return
        self.ctx.error(SemanticError.NonExhaustiveMatchError(
            f"el 'match' sobre '{subject_type!r}' no cubre "
            + ", ".join(f"'{v}'" for v in missing)
            + ": ese valor no entra en ninguna rama y el 'match' no hace "
              "nada. Anade una rama por cada uno ('case null { }' si no hay "
              "nada que hacer; 'case v { }' liga cualquier otro valor)",
            line=node.ln, column=node.col,
        ))

    def _no_repeated_case(self, node: ast.MatchStmt,
                          subject_type: Optional[Type]) -> None:
        """SEM046: dos ramas con el mismo patrón (literal, variante escrita de
        cualquier forma o nombre); la segunda nunca se ejecuta."""
        enum = self._enum_of(subject_type)
        seen: dict = {}
        for arm in node.cases:
            if arm.binds:
                continue    # lo cubre '_unreachable_after_binding'
            key = self._case_key(arm.pattern, enum)
            if key is None:
                continue
            first = seen.get(key)
            if first is None:
                seen[key] = arm
                continue
            self.ctx.error(SemanticError.DuplicateCaseError(
                f"este 'case' repite el de la linea {first.ln}: gana la primera "
                "rama que encaja, asi que esta no se ejecuta nunca. Quitala, o "
                "escribe el patron que querias",
                line=arm.ln, column=arm.col,
            ))

    def _case_key(self, pattern, enum: Optional[Symbol]):
        """Lo que identifica a un patrón para compararlo con otro, o ``None``."""
        if enum is not None:
            variant = self._pattern_variant(pattern, enum)
            if variant is not None:
                return ("variant", variant)
        if isinstance(pattern, ast.Call):
            return None
        literal = pattern
        sign = 1
        if isinstance(literal, ast.UnaryOp) and literal.operator == "-":
            sign, literal = -1, literal.operand
        if isinstance(literal, ast.Literal) and literal.literal_kind != "null":
            value = literal.value
            if sign == -1 and isinstance(value, (int, float)) \
                    and not isinstance(value, bool):
                value = -value
            elif sign == -1:
                return None
            return ("literal", literal.literal_kind, value)
        if isinstance(pattern, ast.Literal):
            return ("literal", "null", None)
        written = _name_text(pattern)
        return ("name", written) if written is not None else None

    def _enum_match_exhaustive(self, node: ast.MatchStmt,
                          subject_type: Optional[Type]) -> None:
        """Aviso SEM030 si un ``match`` sobre un ``enum`` deja variantes sin
        cubrir; calla si alguna rama no es una variante concreta."""
        enum = self._enum_of(subject_type)
        if enum is None:
            return
        cubiertas: set = set()
        for arm in node.cases:
            nombre = self._pattern_variant(arm.pattern, enum)
            if nombre is None:
                return  # rama opaca: no se puede afirmar nada del conjunto
            cubiertas.add(nombre)
        faltan = [v for v in enum.members if v not in cubiertas]
        if not faltan:
            return
        self.ctx.error(SemanticError.NonExhaustiveMatchError(
            f"el 'match' sobre '{enum.name}' no cubre "
            + ", ".join(f"'{v}'" for v in faltan)
            + f"; anade una rama por cada una o compara con '{enum.name}' "
              "fuera del match",
            line=node.ln, column=node.col,
        ))
