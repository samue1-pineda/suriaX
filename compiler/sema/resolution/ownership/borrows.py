"""Préstamos: devolver la dirección de un local, ceder un préstamo, move."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type
from typing import Optional
from ... import type_service
from ...symbol_table import SymbolKind
from ..node_utils import _text_of
from ..type_utils import _is_pointer


class BorrowsMixin:
    __slots__ = ()

    def _no_local_address_return(self, valor) -> None:
        """``return &x`` (o ``return &x.campo``) con ``x`` local: SEM037.

        La base es lo que decide: un local o un parametro POR VALOR muere al
        salir. Si la base es un puntero (``&p.campo`` con ``p: T ptr``), lo
        apuntado es de otro y sigue vivo; si es una global, tambien.
        """
        if not isinstance(valor, ast.AddrOf):
            return
        base = valor.operand
        while isinstance(base, (ast.MemberAccess, ast.Index)):
            base = base.obj
        if not isinstance(base, ast.Identifier) or self.locals is None \
                or base.name not in self.locals:
            return
        simbolo = self.locals[base.name]
        if _is_pointer(simbolo.type):
            return
        self.ctx.error(SemanticError.DanglingAddressError(
            f"se devuelve la direccion de '{base.name}', que muere al salir de "
            "la funcion: el llamador recibiria un puntero a algo que ya no "
            "existe. Devuelve el valor, reservalo con 'mem' o guardalo en una "
            "arena y devuelve su indice",
            line=valor.ln, column=valor.col,
        ))

    def _expr_move(self, node: ast.MoveExpr) -> Optional[Type]:
        """``move x`` como EXPRESION: el tipo es el del origen.

        El valor se lleva entero, así que quien lo recibe se queda con él y el
        ámbito de origen ya no lo destruye — por eso además deja de ser un
        temporal: su dueño es el destino, no la sentencia."""
        tipo = self.visit_expr(node.operand)
        self._has_owner(node.operand)
        if not self._captured_read_only(node.operand, "mover", node):
            self._no_borrow_surrender(node.operand, tipo, "move")
        return tipo

    def _no_borrow_surrender(self, expr, tipo: Optional[Type],
                             como: str) -> None:
        """SEM036: ceder (``move``, ``return``, ``throw``) algo con destructor
        a lo que se llega a través de un PUNTERO.

        Un puntero es un préstamo: lo que hay detrás es de otro, y ese otro lo
        destruirá cuando le toque. Cederlo dejaría DOS dueños —el nuevo y el
        de siempre— y el valor se destruiría dos veces (antes pasaba en
        silencio: ``fn f(Caja ptr mutable c) { var R x = move c.dentro; }``).
        """
        prestamo = self._borrow_of(expr)
        if prestamo is None or not type_service.owns_resources(
                tipo, self.ctx.scope, self.ctx.table):
            return
        ruta = _text_of(expr)
        captured = self._captured_root(expr)
        if captured is not None:
            self.ctx.error(SemanticError.MoveOutOfBorrowError(
                f"'{como} {ruta}': '{captured[0]}' lo captura la lambda de la "
                f"linea {captured[1].node.ln}, que solo lo tiene PRESTADO (para "
                "leerlo). Cederlo lo destruiria dos veces: aqui y cuando lo "
                "destruya su dueño. Devuelve algo que no tenga destructor (un "
                "campo, una cuenta) o un puntero ('&...')",
                line=expr.ln, column=expr.col,
            ))
            return
        simbolo = self.ctx.scope.resolve_value(prestamo)
        if simbolo is not None and id(simbolo) in self._del_patron:
            # A04: no es un puntero; lo liga un patron y es parte del sujeto
            sujeto = self._pattern_subjects.get(id(simbolo)) or "el sujeto"
            self.ctx.error(SemanticError.MoveOutOfBorrowError(
                f"'{como} {ruta}': '{prestamo}' lo liga el patron de un "
                f"'case': es parte del sujeto del 'match' ('{sujeto}') y aqui "
                "solo esta PRESTADO. Cederlo lo destruiria dos veces: aqui y "
                f"cuando se destruya '{sujeto}'. Para leerlo, usalo sin "
                f"cederlo; para quitarselo, que lo ceda el dueño de '{sujeto}'",
                line=expr.ln, column=expr.col,
            ))
            return
        self.ctx.error(SemanticError.MoveOutOfBorrowError(
            f"'{como} {ruta}': '{ruta}' es de otro, se llega a él a través "
            f"del puntero '{prestamo}' (un préstamo). Cederlo lo destruiría "
            f"dos veces: aquí y cuando lo destruya su dueño. Para leerlo, "
            f"usa el puntero (&{ruta}); para quitárselo, que lo ceda su dueño",
            line=expr.ln, column=expr.col,
        ))

    def _borrow_of(self, expr) -> Optional[str]:
        """El tramo PUNTERO de la ruta ``expr`` (``c`` en ``c.dentro`` con
        ``c: Caja ptr``), o ``None`` si la ruta es propia de punta a punta.

        Un ELEMENTO (``b[i]``) siempre es de otro: de su bloque, que lo
        destruye al soltarse. Sacarlo es ``mem.take``. Y lo que liga un
        ``case Nodo.A(x)`` es el payload MISMO: lo destruye el enum."""
        if isinstance(expr, ast.Index):
            return _text_of(expr.obj)
        if isinstance(expr, ast.Identifier):
            if self._is_pattern_binding(expr.name) \
                    or self._captured_root(expr) is not None:
                return expr.name
            return None
        if not isinstance(expr, ast.MemberAccess):
            return None
        tramo = expr.obj
        while isinstance(tramo, ast.MemberAccess):
            if _is_pointer(getattr(tramo, "restype", None)):
                return _text_of(tramo)
            tramo = tramo.obj
        if isinstance(tramo, ast.Identifier):
            simbolo = self.ctx.scope.resolve_value(tramo.name)
            if simbolo is not None and simbolo.kind in (
                    SymbolKind.VAR, SymbolKind.PARAM) \
                    and (_is_pointer(simbolo.type) or id(simbolo) in self._del_patron
                         or self._capture_of(simbolo, tramo.name,
                                             record=False) is not None):
                return tramo.name
        return None

    def _is_place(self, expr) -> bool:
        """¿``expr`` NOMBRA un valor que ya tiene dueño (una variable, un
        campo, un elemento)? Pasarlo, ligarlo o asignarlo lo COPIA.

        Una variante sin payload (``E.Fin``, ``Fin``) se escribe igual que un
        campo o una variable, pero es una CONSTANTE: cada vez es un valor
        nuevo, y no hay un segundo dueño del que hablar."""
        if not isinstance(expr, (ast.Identifier, ast.MemberAccess, ast.Index)):
            return False
        if isinstance(expr, ast.Identifier):
            simbolo = self.ctx.scope.resolve_value(expr.name)
            return simbolo is None or simbolo.kind is not SymbolKind.ENUM_ITEM
        if isinstance(expr, ast.MemberAccess):
            enum = self._enum_by_path(expr.obj)
            if enum is not None and enum.members and expr.member in enum.members:
                return False
        return True

    def _is_pattern_binding(self, nombre: str) -> bool:
        """¿``nombre`` es lo que ligo un ``case Nodo.A(x)``?"""
        simbolo = self.ctx.scope.resolve_value(nombre)
        return simbolo is not None and id(simbolo) in self._del_patron
