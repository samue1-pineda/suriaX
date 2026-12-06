"""La sentencia de expresión: print variádico y sentencias sin efecto."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import PRIMITIVE_TYPES, Type, is_function
from typing import Optional
from ..node_utils import _name_text, _print_statement


class ExprStmtMixin:
    __slots__ = ()

    def _stmt_expr(self, node: ast.ExprStmt) -> None:
        """Una expresión como sentencia; ``print(a, b)`` se expande."""
        expanded = self._variadic_print(node)
        if expanded is not None:
            self._stmt_block(expanded)
            self._print_expansions[id(node)] = expanded
            return
        typ = self.visit_expr(node.expr)
        self._no_effect_statement(node, typ)

    def _variadic_print(self, node: ast.ExprStmt) -> Optional[ast.Block]:
        """``print(a, b, c);`` -> ``{ print(a); print(" "); print(b); ... }``.

        Solo con la ``print`` nativa; ``None`` si no aplica.
        """
        call = node.expr
        if not isinstance(call, ast.Call) or len(call.args) < 2 \
                or not isinstance(call.callee, ast.Identifier) \
                or call.callee.name != "print" or call.type_args \
                or self.ctx.scope.resolve_value("print") is not None:
            return None
        statements: list = []
        for index, arg in enumerate(call.args):
            ln = getattr(arg, "ln", call.ln)
            col = getattr(arg, "col", call.col)
            if index > 0:
                statements.append(_print_statement(
                    ast.Literal(ln=ln, col=col, value=" ", literal_kind="str",
                                restype=PRIMITIVE_TYPES["str"]),
                    ln, col))
            statements.append(_print_statement(arg, ln, col))
        return ast.Block(ln=node.ln, col=node.col, statements=statements,
                         azucar="'print(a, b, ...)': un 'print' por argumento, "
                                "separados por un espacio")

    #: comparaciones: como sentencia solo calculan un 'bool' y lo tiran
    _COMPARISONS = frozenset({"==", "!=", "<", "<=", ">", ">="})

    def _no_effect_statement(self, node: ast.ExprStmt,
                             typ: Optional[Type]) -> None:
        """SEM047: una comparación, un nombre, un campo o un literal sueltos,
        que calculan un valor y lo tiran. Lo que puede lanzar o llamar no entra."""
        expr = node.expr
        if isinstance(expr, ast.BinaryOp) and expr.operator in self._COMPARISONS:
            hint = (" Si querias asignar, es '=' ('a = b;')"
                    if expr.operator == "==" else "")
            what = (f"compara ('{expr.operator}') y tira el resultado: no hace "
                    f"nada.{hint}")
        elif isinstance(expr, (ast.Identifier, ast.MemberAccess)) \
                and _name_text(expr) is not None:
            written = _name_text(expr)
            if is_function(typ):
                what = (f"nombra la funcion '{written}' sin llamarla: no hace "
                        f"nada. Para llamarla, '{written}(...)'")
            else:
                what = f"solo nombra '{written}': no hace nada"
        elif isinstance(expr, ast.Literal):
            what = "es un literal suelto: no hace nada"
        else:
            return
        self.ctx.error(SemanticError.ExpressionWithoutEffectError(
            f"esta sentencia {what}",
            line=node.ln, column=node.col,
        ))
