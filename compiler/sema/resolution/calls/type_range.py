"""min(T)/max(T): el rango de un tipo numérico."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type
from typing import Optional
from ..constants import _INT
from ..node_utils import _is_name, _name_text


class CallRangeMixin:
    __slots__ = ()

    def _call_range(self, node: ast.Call, name: str, hook_kind,
                    first_arg, extra_args) -> Optional[Type]:
        """``min(T)`` / ``max(T)``: el rango que el tipo declara.

        No son keywords —no cuestan vocabulario— sino nombres corrientes que
        despachan por convención, igual que ``print`` y ``len``; una ``fn min``
        del usuario tiene prioridad y nunca llega aquí.

        El argumento nombra un TIPO (``min(dt.int8)``) o un VALOR
        (``min(a)``, el rango del tipo de ``a``), exactamente como ``sizeof``.
        Se exige que sea un NOMBRE: el resultado se pliega a una constante, y
        plegar ``min(f())`` tiraría la llamada a ``f`` con sus efectos.

        A diferencia de ``print``/``len``, esto NO despacha en ejecución: el
        rango ya es una constante de compilación —por eso ``__min__``/
        ``__max__`` tienen el cuerpo restringido a un literal— así que la
        llamada se resuelve aquí y viaja al HIR como el entero que es.
        """
        if len(node.args) != 1 or not _is_name(first_arg):
            self.ctx.error(SemanticError.CallArityError(
                f"'{name}' toma exactamente un nombre: un tipo "
                f"('{name}(dt.int8)') o una variable ('{name}(x)')",
                line=node.ln, column=node.col,
            ))
            for arg in node.args:
                self.visit_expr(arg)
            return None

        owner = self._owner_of_name(first_arg)
        if owner is None:
            self.ctx.error(SemanticError.UndefinedSymbolError(
                f"'{name}' necesita un tipo nominal: "
                f"'{_name_text(first_arg)}' no nombra ninguno",
                line=node.ln, column=node.col,
            ))
            return None

        hook = self.ctx.table.lookup_hook(owner, hook_kind)
        if hook is None or hook.const_value is None:
            self.ctx.error(SemanticError.UndefinedSymbolError(
                f"'{owner}' no declara '__{name}__': un tipo publica su rango "
                f"con 'hook fn __{name}__({owner} ptr _) -> int "
                "{ return <entero>; }'",
                line=node.ln, column=node.col,
            ))
            return None

        node.valor_constante = hook.const_value
        return _INT
