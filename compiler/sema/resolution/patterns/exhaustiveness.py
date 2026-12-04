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
        """SEM046: una rama DETRAS de ``case v`` sobre un ``T?``. ``case v``
        encaja con todo valor que no sea null y gana la primera rama que
        encaja, asi que lo que venga despues no se ejecuta nunca, salvo un
        ``case null``."""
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
        """SEM030 (aviso) para un ``match`` sobre un ``T?``, con la regla del
        ``match`` sobre un enum: si se SABE que un valor posible no entra en
        ninguna rama, se dice.

        Los valores posibles de un ``T?`` son ``null`` y los de ``T``. ``null``
        lo cubre ``case null``; los de ``T``, ``case v``, o —si ``T`` es un
        enum— una rama por variante. Si ``T`` no es un enum (``int?``), sus
        valores no se exigen, igual que en un ``match`` sobre un ``int``: el
        lenguaje no obliga a cubrir todos los enteros. ``null`` si, porque es
        UN valor y nombrarlo cuesta una rama (``case null { }`` si no hay nada
        que hacer).

        Solo avisa donde sabe: una rama cuyo patron podria valer null (otro
        ``T?``) o cuyo tipo no se conoce la vuelve opaca, como una rama que no
        nombra una variante en el ``match`` sobre un enum."""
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
        """SEM046: dos ramas con el MISMO patron. Gana la primera que encaja
        (el ``match`` no sigue), asi que la segunda no se ejecuta nunca: o
        sobra, o el patron que se queria era otro.

        Se compara lo que se puede afirmar igual sin ejecutar: un literal
        (``case 1`` / ``case 1``), la misma variante de un enum escrita de
        cualquier forma (``ROJO`` / ``Color.ROJO``, ``Nodo.A(x)`` /
        ``Nodo.A(y)``) o el mismo nombre escrito dos veces."""
        enum = self._enum_of(subject_type)
        seen: dict = {}
        for arm in node.cases:
            if arm.binds:
                continue    # no es un valor: lo que tapa lo dice SEM046 aparte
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
        """Lo que identifica a un patron para compararlo con otro, o
        ``None`` si no se puede afirmar nada."""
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
        """Avisa (SEM030) si un ``match`` sobre un ``enum`` deja variantes sin
        cubrir.

        Un ``match`` que no encaja con nada no hace nada, en silencio; y
        anadir una variante a un ``enum`` deja incompletos todos los ``match``
        del proyecto sin que nada lo diga.

        Solo avisa donde SABE. Si el sujeto no es un enum conocido, o si
        alguna rama es una expresion que este analisis no puede leer como una
        variante concreta, calla: el contrato de cero falsos positivos manda
        sobre las ganas de avisar. Por eso ``cubiertas`` se abandona en cuanto
        aparece una rama opaca, en vez de suponer que no cubre nada.
        """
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
