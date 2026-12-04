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
        expanded = self._variadic_print(node)
        if expanded is not None:
            self._stmt_block(expanded)
            self._print_expansions[id(node)] = expanded
            return
        typ = self.visit_expr(node.expr)
        self._no_effect_statement(node, typ)

    def _variadic_print(self, node: ast.ExprStmt) -> Optional[ast.Block]:
        """``print(a, b, c);`` -> ``{ print(a); print(" "); print(b); ... }``.

        ``print`` es VARIADICO (decision del mantenedor, H02): escribe cada
        argumento separado por UN espacio, sin salto de linea al final, igual
        que el ``print`` de un argumento. Se DESCOMPONE aqui en ``print`` de
        un argumento, y cada uno se comprueba como siempre (``Print``: un
        primitivo, un tipo con ``__print__`` o un ``T: Print``). Asi el HIR
        no cambia: la VM y el web reciben las mismas llamadas de siempre.

        Consecuencia de descomponer (decision de esta sesion, documentada):
        los argumentos se evaluan y escriben EN ORDEN, uno tras otro; si el
        segundo lanza, el primero ya se escribio.

        Solo la llamada a la NATIVA: si el programa declara su propia
        ``print`` (una funcion o un valor), esa manda y su aridad la
        comprueba la llamada normal. ``None`` si no aplica."""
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
        """SEM047: una sentencia que solo calcula un valor y lo tira.

        ``f;`` nombra la funcion sin llamarla; ``a == b;`` compara y descarta
        el ``bool`` (casi siempre era ``a = b;``). Compilaban y no hacian
        nada. Tambien un nombre, un campo o un literal sueltos (``x;``,
        ``p.n;``, ``5;``), que no hacen nada por la misma razon. Lo que puede
        hacer algo no entra: una llamada, una asignacion, un indexado (puede
        lanzar), la aritmetica (``a / b`` puede lanzar) y ``and``/``or`` (el
        lado derecho puede ser una llamada)."""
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
