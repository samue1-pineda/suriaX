"""Pasada 2 de la Semántica: resolución de scopes, nombres, tipos, mutabilidad y llamadas.

Este módulo es la entrada (``run``, ``run_generics``); el visitante y sus
reglas viven en el paquete ``resolution/``.
"""

from __future__ import annotations

from .context import SemanticContext
from compiler.syntax import ast_nodes as ast
from .resolution import ScopeResolver
from .resolution.toplevel_checks import _is_generic, _no_global_before_declaration, _no_narrower_type_in_signature


def run(program: ast.Program, ctx: SemanticContext) -> None:
    """Resuelve firmas, globales y cuerpos de ``program``; los diagnósticos van a ``ctx``."""
    resolver = ScopeResolver(ctx)
    # todas las firmas se enlazan antes que cualquier cuerpo: con recursión
    # mutua, el llamado tiene que tener ya su firma canónica.
    for item in program.items:
        fn = ast.undecorated(item)
        if isinstance(fn, ast.FunctionDecl):
            resolver.bind_signature(fn)
            _no_narrower_type_in_signature(fn, ctx)
        elif isinstance(item, ast.VarDecl):
            resolver.bind_global_type(item)
    # una global no existe hasta su declaración ('GlobalUsedTooEarlyError')
    pending = {item.name: item for item in program.items
               if isinstance(item, ast.VarDecl)}
    for position, item in enumerate(program.items):
        item = ast.undecorated(item)
        if isinstance(item, ast.Statement) and pending:
            _no_global_before_declaration(item, pending, ctx)
            if isinstance(item, ast.VarDecl):
                pending.pop(item.name, None)
        if isinstance(item, ast.FunctionDecl):
            resolver.resolve_function(item)
        elif isinstance(item, ast.TestDecl):
            resolver.resolve_test(item)
        elif isinstance(item, ast.StructDecl):
            resolver.bind_struct(item)
        elif isinstance(item, ast.EnumDecl):
            resolver.bind_enum(item)
        elif isinstance(item, ast.Statement):
            resolver.visit_top_level_stmt(item)
            # 'print(a, b)' de nivel superior: lo reemplaza su expansión
            expanded = resolver._print_expansions.pop(id(item), None)
            if expanded is not None:
                program.items[position] = expanded
    # solo con todos los cuerpos vistos se sabe qué copia cada genérico (SEM038)
    resolver.check_copies()
    resolver.unconsumed_expansions()


def run_generics(program: ast.Program, ctx: SemanticContext) -> None:
    """Resuelve solo los cuerpos genéricos de ``program`` y calcula qué copia
    cada uno (``Symbol.copias``).

    La usa el linker al cargar una librería. Quien llama descarta los
    diagnósticos: salen una vez, al analizar la unidad completa.
    """
    resolver = ScopeResolver(ctx)
    funciones = []
    for item in program.items:
        fn = ast.undecorated(item)
        if isinstance(fn, ast.FunctionDecl):
            resolver.bind_signature(fn)
            funciones.append(fn)
        elif isinstance(fn, ast.StructDecl):
            resolver.bind_struct(fn)
        elif isinstance(fn, ast.EnumDecl):
            resolver.bind_enum(fn)
    for fn in funciones:
        if _is_generic(fn):
            resolver.resolve_function(fn)
    resolver.check_copies()
    resolver.unconsumed_expansions()


__all__ = ["run", "run_generics"]
