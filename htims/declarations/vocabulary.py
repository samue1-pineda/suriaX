"""El vocabulario de las declaraciones: decoradores, argumentos y hooks reservados."""

from __future__ import annotations

from typing import Tuple


#: Decoradores reconocidos, en cualquiera de sus formas de import
#: (``@signature(...)``, ``@htims.signature(...)``).
#:
#: ``hook`` es el nombre ANTERIOR de ``signature`` y sigue aceptándose para
#: que las extensiones ya escritas compilen; se escanea con las reglas nuevas,
#: así que tampoco por ahí se cuela un C++ implícito.
_PURE = ("signature", "hook")


_EXTENDS = ("signature_extends",)


_DECORATORS = _PURE + _EXTENDS


#: constante de módulo que da nombre al proyecto (lo define el ``.py``, no el
#: nombre de los archivos).
_PROJECT_CONST = "PROJECT"


#: argumentos comunes a los dos decoradores.
_ARGS = ("name", "owner", "params", "returns")


#: los que SOLO acepta ``@signature_extends``: son el contrato con C++.
_ARGS_CXX = ("cxx", "logic")


#: Vocabulario FIJO del compilador (``V0/src/frontend/semantic/hooks/``).
#: Está duplicado a propósito: importar la Semántica desde aquí rompería la
#: frontera del módulo (ver ``readme.md``). La sincronización no queda al
#: azar — ``test/unit/test_htims_declarations.py`` compara esta tupla contra
#: ``HOOK_SPECS`` y falla si alguien añade un hook y olvida este archivo.
RESERVED_HOOKS: Tuple[str, ...] = (
    "__free__", "__sizeof__", "__print__", "__len__",
    "__cast__", "__index__", "__index_set__", "__eq__",
    "__min__", "__max__", "__hash__", "__cmp__",
)
