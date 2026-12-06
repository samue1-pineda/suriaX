"""La entrada de la pasada."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from ..context import SemanticContext
from .checker import _PropiedadChecker


def run(program: ast.Program, ctx: SemanticContext) -> None:
    """Verifica cada función y cada ``test`` de ``program``; los diagnósticos van a ``ctx``."""
    for item in program.items:
        if isinstance(item, ast.DecoratorDecl):
            item = item.target
        if isinstance(item, ast.FunctionDecl) and item.body is not None:
            checker = _PropiedadChecker(ctx, ctx.fn_locals.get(id(item), {}))
            checker.check_block(item.body.statements, {})
        elif isinstance(item, ast.TestDecl):
            # sin locales publicados: solo se rastrean nombres
            _PropiedadChecker(ctx, {}).check_block(item.body.statements, {})
            # cada cláusula es otro ámbito y parte de cero
            for clausula in (item.errfinally, item.finally_block):
                if clausula is not None:
                    _PropiedadChecker(ctx, {}).check_block(clausula.statements, {})
