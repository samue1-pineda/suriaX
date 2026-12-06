"""'&x' y el préstamo de un elemento."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind, pointer_of, unwrap
from typing import Optional
from ...extensions import format_type
from ...symbol_table import SymbolKind
from ..node_utils import _text_of
from ..type_utils import _is_bare_param, _pointer_core


class AddressAccessMixin:
    __slots__ = ()

    def _expr_addrof(self, node: ast.AddrOf) -> Optional[Type]:
        """``&expr`` sobre un lvalue (``SEM013`` si es un temporal o una función).

        El puntero es ``mutable`` si el lugar se puede modificar; queda en
        ``node.mut``.
        """
        operand = node.operand
        operand_type = self.visit_expr(operand)
        cls = operand.__class__
        if cls is ast.Identifier:
            symbol = self.ctx.scope.resolve_value(operand.name)
            if symbol is not None and symbol.kind in (
                    SymbolKind.FUNCTION, SymbolKind.HOOK, SymbolKind.DUNDER):
                # una función no tiene dirección: su nombre ya es el valor
                self.ctx.error(SemanticError.InvalidAddressOfError(
                    f"'&' sobre la funcion '{operand.name}': una funcion no es "
                    "una variable y no tiene direccion. Para usarla como valor "
                    f"escribe su nombre sin '&' ('{operand.name}'); su tipo "
                    "es 'fn(...) -> ...'",
                    line=node.ln, column=node.col,
                ))
                return None
            node.mut = symbol.mutable if symbol is not None else True
            if node.mut and self._capture_of(symbol, operand.name,
                                             record=False) is not None:
                node.mut = False    # '&x' de algo capturado: solo lectura
        elif cls in (ast.MemberAccess, ast.Index):
            if cls is ast.Index and self._element_borrow(node, operand,
                                                         operand_type):
                return None
            # mutable solo si el lugar lo es
            node.mut = self._read_only_reason(operand.obj) is None
        else:
            self.ctx.error(SemanticError.InvalidAddressOfError(
                f"'&' sobre una expresión temporal ({cls.__name__}): "
                "solo variables, campos o índices tienen dirección",
                line=node.ln, column=node.col,
            ))
            return None
        return pointer_of(operand_type, mut=node.mut) if operand_type is not None else None

    def _element_borrow(self, node: ast.AddrOf, operand: ast.Index,
                        element: Optional[Type]) -> bool:
        """``&b[i]``: ``True`` si se reportó (``SEM013``) que el elemento es un
        escalar y no se presta; con un parámetro de tipo lo decide cada instancia."""
        obj_type = getattr(operand.obj, "restype", None)
        if obj_type is None or element is None:
            return False
        if obj_type.kind is not TypeKind.STR and _pointer_core(obj_type) is None:
            return False        # '&v[i]' con '__index__': no es una celda
        if _is_bare_param(element, self._generic_params()):
            self._note_per_instance("elem_borrows", element,
                                    f"'&{_text_of(operand)}'", node)
            return False
        if not self._is_scalar(element):
            return False
        self.ctx.error(SemanticError.InvalidAddressOfError(
            f"'&{_text_of(operand)}' toma la direccion de un elemento de tipo "
            f"'{format_type(element)}', que es un escalar: solo se presta un "
            "elemento que es un objeto (un struct, un enum con datos), porque "
            "ningun motor tiene punteros al interior de un bloque. Lee el "
            f"valor ('{_text_of(operand)}') o escribelo ('... = x'); para "
            "pasarlo por puntero, copialo a una variable y presta la variable",
            line=node.ln, column=node.col,
        ))
        return True

    def _is_scalar(self, t: Optional[Type]) -> bool:
        """¿``t`` es seguro un escalar en ejecución (primitivo, puntero,
        función, enum sin datos, o ``T?`` de uno)? Opaco o desconocido: no."""
        t = unwrap(t, TypeKind.NULLABLE)
        if t is None:
            return False
        if t.kind in (TypeKind.INT, TypeKind.FLOAT, TypeKind.BOOL,
                      TypeKind.CHAR, TypeKind.BYTE, TypeKind.STR,
                      TypeKind.POINTER, TypeKind.FUNCTION):
            return True
        if t.kind is not TypeKind.NOMINAL:
            return False
        symbol = self._nominal_symbol(t)
        return symbol is not None and symbol.kind is SymbolKind.ENUM \
            and bool(symbol.members) and not any(
                m.param_types for m in symbol.members.values())
