"""El nivel de módulo: los globales de una unidad, sus sentencias sueltas y su destrucción al final."""

from __future__ import annotations

from ..enviroment.environment import Frame
from ..errors import SuriaXRuntimeError
from ..evaluator import Evaluator, Thrown
from ..loader import Unit
from ..memory.pointer import Cell
from ..values import EnumNamespace, FunctionValue, Namespace


_SK_STRUCT = 2    # espejo de SymbolKind.STRUCT


def _build_globals(unit: Unit) -> Frame:
    """Frame global de una unidad: todo lo resoluble SIN ejecutar."""
    frame = Frame()
    for name, decl in unit.functions.items():
        frame.define(name, Cell(FunctionValue(unit.alias, decl), name=name))
    for enum_name, items in unit.enum_values.items():
        frame.define(enum_name, Cell(EnumNamespace(enum_name, items),
                                     name=enum_name))
        for item_name, value in items.items():
            # los items tambien resuelven PELADOS ('case Rojo:'), igual que
            # en la tabla de simbolos (namespace de valores).
            frame.define(item_name, Cell(value, name=item_name))
    return frame


def _run_module_level(unit: Unit, evaluator: Evaluator) -> None:
    """Statements sueltos a nivel de módulo, en orden de declaración.

    Corren con ``unit`` como unidad ACTIVA: los tipos de sus expresiones son
    índices en el pool de ESA unidad. Antes se quedaba puesta la principal, y
    el ``var`` de nivel superior de una librería resolvía sus tipos contra el
    pool del programa: un fallo interno si el índice no existía allí, y otro
    tipo —en silencio— si existía.
    """
    previa = evaluator.unit
    evaluator.unit = unit
    try:
        _execute_module_items(unit, evaluator)
    finally:
        evaluator.unit = previa


def _execute_module_items(unit: Unit, evaluator: Evaluator) -> None:
    for decl in unit.module.items:
        which = decl.WhichOneof("node")
        if which == "statement":
            evaluator.exec_stmt(decl.statement, unit.globals_frame)
        elif which == "import_directive":
            # el HIR trae la resolución YA hecha por la Semántica (D3): el
            # nombre local ('binding') y la unidad calificada ('unit') que
            # hay que ligar. Los fallbacks cubren un .phir de antes de que
            # esos campos existieran, no una decisión del intérprete.
            d = decl.import_directive
            name = d.binding or d.alias or d.lib
            target_unit = d.unit or d.lib
            unit.globals_frame.define(
                name, Cell(Namespace(target_unit), name=name))
        elif which == "from_directive":
            d = decl.from_directive
            name = d.alias or d.name
            tipo = unit.module.symbols.types.get(name)
            if tipo is not None and tipo.kind == _SK_STRUCT:
                # un STRUCT ('#from cosa #import Plano'): no tiene valor en
                # runtime que ligar; sus usos ya viajan con el nombre
                # canonico ('cosa.Plano') en el HIR. Un enum si lo tiene (sus
                # variantes), y se liga como cualquier miembro.
                continue
            target = evaluator._namespace_member(  # miembro real de la unidad
                Namespace(d.unit or d.lib), d.name, ln=decl.ln, col=decl.col,
            )
            unit.globals_frame.define(name, Cell(target, name=name))


        # function/struct/enum/extern/export: ya indexados o sin efecto aqui


def _destroy_globals(units: list, evaluator: Evaluator) -> None:
    """Los globales MUEREN al terminar el programa, como los locales de un
    bloque: del último declarado al primero, y las unidades al revés de como
    se inicializaron.

    ``units`` viene en orden de INICIALIZACIÓN (librerías primero, el
    programa al final), así que el programa destruye lo suyo primero y las
    librerías después: un global del programa puede depender de uno de una
    librería —se inicializó con él, lo usa su ``__free__`` (un ``File`` de
    registro)—, y al revés no. Es la regla de C++ para los estáticos.

    Antes no moría ninguno: el ``__free__`` de un global no corría nunca y un
    ``File`` global no llegaba a escribirse.

    Cuándo se llama: tras una terminación NORMAL (``main`` devolvió, o se
    acabó el guion) y tras CUALQUIER error que nadie atrapó —un ``throw``,
    una excepción ``EXCxxx`` o un ``RT``—. Todos desenrollan la pila y
    destruyen los locales de cada marco; las globales son la última pieza
    (un ``File`` global se vuelca). Decisión del mantenedor: un ``RT`` no es
    un ``std::abort``; el intérprete sigue vigilando el estado, así que un
    destructor que choca con él da su propio error, que se escribe DESPUÉS
    del original y no lo tapa. Si el fallo vino de destruir las globales, no
    se vuelve a intentar. ``sistema.proceso.salir`` no las destruye (es
    ``os._exit``).

    Qué destruir lo decide el VALOR (``Evaluator._has_destructor``) y no
    una lista del frontend como en un bloque: el HIR no lleva los drops de
    nivel de módulo (un campo nuevo en el esquema obligaría a regenerar el
    modelo de la VM). Da lo mismo que esa lista: un valor sin ningún
    ``__free__`` dentro no tiene nada que correr, y un puntero no es dueño.
    """
    for unit in reversed(units):
        if unit.globals_frame is None:
            continue
        previa = evaluator.unit
        evaluator.unit = unit
        try:
            for decl in reversed(unit.module.items):
                if decl.WhichOneof("node") != "statement" or \
                        decl.statement.WhichOneof("node") != "var_decl":
                    continue
                evaluator.destruir_global(unit.globals_frame,
                                          decl.statement.var_decl.name,
                                          ln=decl.statement.ln,
                                          col=decl.statement.col)
        except (SuriaXRuntimeError, Thrown) as fallo:
            # fuera de toda sentencia: la posicion es la del global, en el
            # archivo de SU unidad
            evaluator.set_error_unit(fallo)
            raise
        finally:
            evaluator.unit = previa
