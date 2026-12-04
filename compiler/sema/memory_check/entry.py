"""La entrada de la pasada."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from ..context import SemanticContext
from .checker import _PropiedadChecker


def run(program: ast.Program, ctx: SemanticContext) -> None:
    for item in program.items:
        if isinstance(item, ast.DecoratorDecl):
            item = item.target
        if isinstance(item, ast.FunctionDecl) and item.body is not None:
            # prototipo (body None): sin cuerpo no hay moves que verificar.
            checker = _PropiedadChecker(ctx, ctx.fn_locals.get(id(item), {}))
            checker.check_block(item.body.statements, {})
        elif isinstance(item, ast.TestDecl):
            # el cuerpo de un 'test' se verifica igual que una funcion
            # (scope_resolver no publico sus locales; el checker no los
            # necesita -- solo rastrea nombres movidos).
            _PropiedadChecker(ctx, {}).check_block(item.body.statements, {})
            # cada clausula parte de cero: es otro ambito, y no nombra los
            # locales del cuerpo
            for clausula in (item.errfinally, item.finally_block):
                if clausula is not None:
                    _PropiedadChecker(ctx, {}).check_block(clausula.statements, {})
