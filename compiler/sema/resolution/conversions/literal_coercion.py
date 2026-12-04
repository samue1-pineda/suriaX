"""Literales con rango: cuándo un literal entra en un tipo."""

from __future__ import annotations

from compiler.errors import ASTError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind, core_nominal_name
from typing import Optional
from ...hooks import HookKind
from ..node_utils import _literal_value


class LiteralCoercionMixin:
    __slots__ = ()

    # ------------------------------------------------------------------ #
    # literales y tipos numericos de libreria
    # ------------------------------------------------------------------ #
    def _accepts_value(self, target: Optional[Type], expr,
                      value_type: Optional[Type], poner) -> bool:
        """¿El valor cabe en ``target``? Y si solo cabe tras una conversión de
        LITERAL declarada, la INSERTA (vía ``poner``) y responde que sí.

        Un solo punto para las cinco posiciones de escritura, porque la
        alternativa —repetir la regla en cada una— es exactamente cómo un
        enum acabó siendo asignable a ``int`` como argumento y no como
        inicializador.
        """
        if self._assignable(target, value_type):
            return True
        reemplazo = self._literal_coercion(target, expr, value_type)
        if reemplazo is None:
            return False
        poner(reemplazo)
        return True

    def _literal_to_byte(self, target: Type, expr):
        """Un literal entero donde se espera un ``byte``: si cabe (0..255) se
        envuelve en ``cast<byte>`` (el HIR lleva el tipo); si no, es un error
        con el rango. Como un tipo de ancho fijo: la conversion implicita
        exige que quepa, la explicita trunca."""
        literal = _literal_value(expr)
        if literal is None or isinstance(literal, bool):
            return None
        if not (0 <= literal <= 255):
            self.ctx.error(ASTError.TypeMismatchError(
                f"el literal {literal} no cabe en 'byte' (rango [0, 255]); "
                "para truncarlo, 'cast<byte>(...)'",
                line=getattr(expr, "ln", 0), column=getattr(expr, "col", 0),
            ))
        return ast.CastExpr(ln=expr.ln, col=expr.col,
                            type=ast.PrimitiveTypeExpr(ln=expr.ln, col=expr.col,
                                                       name="byte"),
                            value=expr, restype=target,
                            azucar="un literal que cabe entra en un 'byte': cast implicito")

    def _literal_coercion(self, target: Optional[Type], expr,
                          value_type: Optional[Type]):
        """Un LITERAL escrito donde se espera un tipo numérico de librería.

        ``const dt.int8 a = 10;`` no compilaba: ``int8`` es un nominal opaco y
        ``10`` es un ``int``. Pero el tipo declara ``__cast__(int) -> int8`` y
        —desde ``__min__``/``__max__``— su RANGO, así que la pregunta "¿cabe
        el 10?" sí tiene respuesta en compilación. Si cabe, se envuelve el
        literal en la conversión declarada (el árbol queda igual que si se
        hubiera escrito ``cast<int8>(10)``); si no cabe, es un error que dice
        el rango.

        La asimetría con ``cast<T>(x)`` es deliberada y es la de Rust: la
        conversión IMPLÍCITA exige que quepa; la EXPLÍCITA trunca
        (``cast<dt.int8>(300)`` sigue valiendo 44). Son dos operaciones, no
        una laxa y una estricta.

        ``None`` si no aplica: sin literal, sin conversión declarada o sin
        rango publicado no se inventa nada — el llamador reporta lo suyo.
        """
        if target is not None and target.kind is TypeKind.BYTE:
            return self._literal_to_byte(target, expr)
        if target is None or target.kind is not TypeKind.NOMINAL:
            return None
        literal = _literal_value(expr)
        if literal is None:
            return None
        canonico = self._canonical(target)
        if self.ctx.table.lookup_cast(value_type, canonico) is None:
            return None
        rango = self._range_of(canonico)
        if rango is None:
            # el tipo convierte pero no publica su rango: no hay forma de
            # saber si el literal cabe, y aceptarlo seria truncar en silencio.
            return None
        bajo, alto = rango
        if not (bajo <= literal <= alto):
            self.ctx.error(ASTError.TypeMismatchError(
                f"el literal {literal} no cabe en '{target!r}' "
                f"(rango [{bajo}, {alto}])",
                line=getattr(expr, "ln", 0), column=getattr(expr, "col", 0),
            ))
        nodo = ast.CastExpr(ln=expr.ln, col=expr.col,
                            type=ast.NominalTypeExpr(ln=expr.ln, col=expr.col,
                                                     name=canonico.name),
                            value=expr, restype=canonico,
                            azucar=f"un literal que cabe entra en '{target!r}': "
                                   "su __cast__")
        nodo.hook = self.ctx.table.lookup_cast(value_type, canonico)
        return nodo

    def _range_of(self, t: Optional[Type]):
        """``(min, max)`` que el tipo publica con ``__min__``/``__max__``.

        ``None`` si no los declara: un tipo sin rango publicado no admite
        literales sin convertir, y eso es lo correcto — el compilador sabe que
        ``int8`` mide un byte, pero un byte va de -128 a 127 o de 0 a 255 y la
        firma no dice cuál.
        """
        owner = core_nominal_name(t)
        if owner is None:
            return None
        bajo = self.ctx.table.lookup_hook(owner, HookKind.MIN)
        alto = self.ctx.table.lookup_hook(owner, HookKind.MAX)
        if bajo is None or alto is None:
            return None
        if bajo.const_value is None or alto.const_value is None:
            return None
        return bajo.const_value, alto.const_value
