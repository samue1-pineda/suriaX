"""Pasada 3 — Resolución de scopes, nombres, mutabilidad y llamadas.

Recorre el cuerpo de cada función (y los statements de nivel superior) UNA
sola vez: un scope ``BLOCK`` por bloque. En el MISMO
punto donde se resuelve cada símbolo se validan (cero recorridos extra, ver
``ARQUITECTURA.md`` secc. 7):

 - uso de nombres (``UndefinedSymbolError``),
 - mutabilidad (reasignar un ``const`` -> ``ImmutableAssignmentError``),
 - aridad de llamadas (``CallArityError``) y TIPO de cada argumento contra
   su parámetro (``TypeMismatchError``, sin coerciones implícitas),
 - miembros de librerías importadas (``IO.printf`` -> exports reales del
   ``.libsrx``; ``UnknownLibraryMemberError``),
 - compatibilidad de tipos donde ya se conocen ambos lados (vía
   ``type_service`` — nunca comparando ``Type`` a mano),
 - y el DESPACHO de hooks de tipo: ``free x;`` -> ``__free__`` del tipo de
   ``x``; ``print(x)``/``x.print()``
   -> ``__print__``; ``len(x)``/``x.len()`` -> ``__len__``. El enlace queda
   anotado en el nodo (``.hook``) listo para el HIR.

La inferencia de tipos es DELIBERADAMENTE mínima (la Fase 3 aún no existe):
el visitor de expresiones devuelve el tipo cuando es gratis conocerlo
(literales, símbolos anotados, retornos de función) y ``None`` cuando no.
Ante ``None`` la pasada NUNCA reporta error (cero falsos positivos, mismo
principio que ``memory_check``, secc. 4.2).

Este módulo es la ENTRADA de la pasada (``run``, ``run_generics``); el
visitante y sus reglas viven en el paquete ``resolution/``, un módulo por
responsabilidad.
"""

from __future__ import annotations

from .context import SemanticContext
from suriax_ast import ast_nodes as ast
from .resolution import ScopeResolver
from .resolution.toplevel_checks import _is_generic, _no_global_before_declaration, _no_narrower_type_in_signature


def run(program: ast.Program, ctx: SemanticContext) -> None:
    resolver = ScopeResolver(ctx)
    # Las FIRMAS de todas las funciones se enlazan ANTES de resolver ningún
    # cuerpo: una llamada se comprueba contra la firma del Symbol, y con
    # recursión mutua ('factor' llama a 'expresion', declarada antes o
    # después) el llamado todavía no se había enlazado — su firma seguía tal
    # como se escribió y no unificaba con los tipos canónicos del llamador.
    for item in program.items:
        fn = ast.undecorated(item)
        if isinstance(fn, ast.FunctionDecl):
            resolver.bind_signature(fn)
            _no_narrower_type_in_signature(fn, ctx)
        elif isinstance(item, ast.VarDecl):
            resolver.bind_global_type(item)
    # las globales se inician EN ORDEN: mientras no se llega a su
    # declaracion, una global no existe todavia (ver 'GlobalUsedTooEarlyError')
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
            # 'print(a, b)' suelto en modo script: su bloque lo reemplaza
            expanded = resolver._print_expansions.pop(id(item), None)
            if expanded is not None:
                program.items[position] = expanded
        # enum/directivas: sus items no llevan tipos escritos por el usuario
    # con TODOS los cuerpos vistos: que copia cada generico y que instancia
    # copiaria un valor con destructor (SEM038)
    resolver.check_copies()
    resolver.unconsumed_expansions()


def run_generics(program: ast.Program, ctx: SemanticContext) -> None:
    """Resuelve SOLO los cuerpos GENERICOS de ``program`` y calcula que copia
    cada uno (``Symbol.copias``).

    La usa el linker al cargar una libreria: el import solo llega a la pasada
    1 (las firmas), y el consumidor necesita saber, al instanciar
    ``Vector<R>.get``, que ese cuerpo copia su ``T`` (SEM038). El resto de
    los cuerpos no dice nada de eso y no se mira. Los diagnosticos de esta
    pasada los descarta quien llama: la unidad se analiza completa al emitir
    su ``.phir``, y ahi salen, una sola vez.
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
