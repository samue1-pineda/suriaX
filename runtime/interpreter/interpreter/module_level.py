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
            # los items también resuelven pelados ('case Rojo:')
            frame.define(item_name, Cell(value, name=item_name))
    return frame


def _run_module_level(unit: Unit, evaluator: Evaluator) -> None:
    """Statements sueltos a nivel de módulo, en orden de declaración.

    Corren con ``unit`` como unidad activa: los tipos de sus expresiones son
    índices en el pool de esa unidad.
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
            # la Semántica ya resolvió el nombre local y la unidad; las
            # alternativas cubren un .phir sin esos campos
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
                # un struct no tiene valor que ligar: sus usos viajan con el
                # nombre canónico ('cosa.Plano'); un enum sí (sus variantes)
                continue
            target = evaluator._namespace_member(
                Namespace(d.unit or d.lib), d.name, ln=decl.ln, col=decl.col,
            )
            unit.globals_frame.define(name, Cell(target, name=name))


        # function/struct/enum/extern/export: ya indexados o sin efecto aquí


def _destroy_globals(units: list, evaluator: Evaluator) -> None:
    """Destruye los globales: del último declarado al primero, y las unidades al revés de ``units``.

    ``units`` viene en orden de inicialización (librerías primero), así que el
    programa destruye lo suyo antes que sus librerías, como los estáticos de
    C++. Qué destruir lo decide el valor (``Evaluator._has_destructor``): el
    HIR no lleva drops de nivel de módulo.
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
            # fuera de toda sentencia: la posición es la del global, en su unidad
            evaluator.set_error_unit(fallo)
            raise
        finally:
            evaluator.unit = previa
