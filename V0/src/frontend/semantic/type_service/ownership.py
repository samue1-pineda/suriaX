"""Qué tipos tienen destructor (poseen recursos)."""

from __future__ import annotations

from include.types_ast import Type, TypeKind
from typing import Optional
from ..hooks import HookKind
from ..symbol_table import Scope, SymbolKind, SymbolTable
from .canonical import canonical_name
from .lookup import resolve_canonical
from .substitution import bindings, substitute


def owns_resources(t: Optional[Type], scope: Scope, table: SymbolTable) -> bool:
    """¿Un valor de tipo ``t`` tiene una obligación de destrucción?

    Es la noción CENTRAL del modelo de memoria (``ownership + drop + arenas``,
    ver ``documentation/source/memory_model.rst``): responde qué valores el
    compilador tendrá que destruir al cerrar el ámbito que los posee. Sin esta
    pregunta el drop automático no se puede escribir — tendría que invocar un
    destructor sobre todo, o sobre nada.

    Tres reglas, y la primera es la que sostiene a las otras dos:

    1. **Un ``ptr T`` NO posee.** Es un préstamo: apunta a algo cuyo dueño está
       en otra parte. Destruir un puntero al salir de ámbito destruiría el
       valor de otro. Esto es también lo que hace que la recursión TERMINE: un
       ``struct Nodo { Nodo ptr sig; }`` se cierra sobre sí mismo a través de
       un puntero, y ahí la respuesta es "no" sin mirar más.
    2. **Un tipo nominal posee si declara ``__free__``.** Es la declaración
       explícita de que tiene algo que soltar. Vale igual para un tipo OPACO de
       una librería (``const type T;``): sus campos no se ven, pero su
       ``__free__`` viaja en la tabla de hooks y es su contrato completo.
    3. **Un ``struct`` posee si algún campo POR VALOR posee**, aunque él no
       declare ``__free__``: contener un dueño es ser dueño.
    4. **Un campo ``R ptr`` posee si ``R`` posee.** Es la excepción a la regla
       1 y es solo de los CAMPOS: un bloque de ``mem`` guardado en un campo es
       del struct, como el buffer de un ``std::vector`` (así ``Vector<R>``
       posee y ``Vector<int>`` no, y sigue siendo copiable). Una variable
       ``R ptr`` sigue siendo un préstamo. En ejecución solo se destruye lo
       que de verdad es un bloque: un campo que apunta a un valor ajeno no se
       toca.
    5. **Un ``enum`` suma posee si el payload de alguna variante posee.** Un
       payload puntero NO: la regla 4 es de los campos de un struct.

    ``T?`` y ``error T`` son envoltorios: poseen si lo que envuelven posee.
    Los primitivos nunca poseen.

    Un nombre que no resuelve devuelve ``False``: no se inventa una obligación
    sobre un tipo que no se pudo ver — el diagnóstico de que el nombre no
    existe ya lo da quien resolvió el scope.
    """
    return _posee(t, scope, table, set())


def _posee(t: Optional[Type], scope: Scope, table: SymbolTable,
           visitados: set) -> bool:
    if t is None:
        return False
    kind = t.kind
    if kind is TypeKind.POINTER:
        return False                      # prestamo, no dueno (regla 1)
    if kind is TypeKind.NULLABLE or kind is TypeKind.ERROR:
        return _posee(t.inner, scope, table, visitados)
    if kind is not TypeKind.NOMINAL or t.name is None:
        return False

    simbolo = resolve_canonical(t.name, scope)
    if simbolo is None:
        return False
    if table.lookup_hook(simbolo.name, HookKind.FREE) is not None \
            or table.lookup_hook(canonical_name(simbolo, t.name),
                                 HookKind.FREE) is not None:
        return True                       # lo declara (regla 2)
    if simbolo.kind is SymbolKind.ENUM and simbolo.members:
        if t in visitados:
            return False
        visitados.add(t)
        # regla 5 SOBRE EL TIPO CONCRETO, como la 3: el payload 'T' de un
        # 'Res<R, int>' es un 'R', y sin sustituir no poseia nada
        mapa = bindings(simbolo, t)
        return any(_posee(substitute(p, mapa), scope, table, visitados)
                   for item in simbolo.members.values()
                   for p in (item.param_types or ()))
    if simbolo.kind is not SymbolKind.STRUCT or not simbolo.members:
        return False

    # 'visitados' guarda contra un struct que se contenga a si mismo POR VALOR
    # ('struct { S s; } S;'): es un tipo de tamano infinito y no deberia
    # existir, pero esta pasada no es quien lo rechaza y no puede colgarse por
    # ello. La recursion normal (a traves de punteros) ya paro en la regla 1.
    #
    # La clave es el TIPO, no su nombre: 'Caja<int>' y 'Caja<R>' comparten
    # nombre y son tipos distintos, asi que marcar por nombre habria cortado
    # el recorrido de 'Caja<Caja<R>>' en el nivel de fuera y perdido el
    # destructor de dentro.
    if t in visitados:
        return False
    visitados.add(t)
    # Regla 3 SOBRE EL TIPO CONCRETO: el campo de un generico se declara como
    # 'T' y 'T' no resuelve a nada; sin sustituir, 'Caja<R>' no poseia nada
    # aunque 'R' tuviera '__free__', y su destructor no se ejecutaba nunca.
    # Es la misma sustitucion que hace falta para leer cualquier campo suyo.
    mapa = bindings(simbolo, t)
    return any(_field_owns(substitute(campo.type, mapa), scope, table, visitados)
               for campo in simbolo.members.values())


def _field_owns(t: Optional[Type], scope: Scope, table: SymbolTable,
                 visitados: set) -> bool:
    """¿Un CAMPO de tipo ``t`` posee? Como :func:`_posee`, más la regla 4: un
    ``R ptr`` en un campo es el bloque del struct."""
    if t is not None and t.kind is TypeKind.POINTER:
        return _posee(t.inner, scope, table, visitados)
    return _posee(t, scope, table, visitados)


def field_owns_resources(t: Optional[Type], scope: Scope,
                         table: SymbolTable) -> bool:
    """¿Un CAMPO de tipo ``t`` posee recursos? La regla 4 de
    :func:`owns_resources`: un ``R ptr`` guardado en un campo es un bloque
    del struct, y posee si ``R`` posee."""
    return _field_owns(t, scope, table, set())
