"""Vocabulario y lógica de los métodos "dunder" (``__foo__``) como *hooks* de tipo.

El lexer reconoce la FORMA ``__x__`` de cualquier nombre sin validar contra
una lista cerrada (``scanners/ident.py``); este módulo es el único lugar que
decide **qué** nombres son hooks reconocidos, a **qué tipo** pertenece cada
uno y si su **firma completa** (parámetros + retorno) cumple la convención.
Añadir un hook nuevo a futuro se hace agregando una entrada a
:data:`HOOK_SPECS` — sin tocar el lexer, el parser ni ninguna otra fase.

Convención de asociación con el tipo dueño (decisión de usuario). El puntero
se escribe POSTFIJO (``T ptr``, ver ``grammar/types/``); la FORMA del tipo
en el AST (``PointerTypeExpr`` con ``inner`` nominal) es la misma, así que la
validación de firmas no cambió con la migración a postfijo:

    - ``__free__`` / ``__sizeof__`` / ``__print__`` / ``__len__``: operan
      SOBRE una instancia existente -> su primer parámetro es ``T ptr``; el
      hook pertenece a ``T``.
    - ``__cast__``: no hay instancia del destino todavía, así que se asocia
      por el lado NOMINAL de su firma.

    Hubo un tercer caso, ``__make__``, que se asociaba por su tipo de
    RETORNO porque producía la instancia. Se retiró con el modelo por
    regiones: su único disparador era ``make T in r``.

Cómo se dispara cada hook (el "consumidor nunca escribe ``__foo__``"):

    ============  =====================================  ==================
    Hook          Dispara con                            Quién lo enlaza
    ============  =====================================  ==================
    ``__free__``   ``free x;`` y el cierre del ámbito     ``scope_resolver``
    ``__sizeof__`` ``sizeof(T)``                          ``type_resolver``
    ``__print__``  ``print(x)`` / ``x.print()``           ``scope_resolver``
    ``__len__``    ``len(x)`` / ``x.len()``               ``scope_resolver``
    ``__cast__``   ``cast<T>(x)`` (T nominal)             ``type_resolver``
    ``__min__``    un LITERAL escrito donde se espera T   ``scope_resolver``
    ``__max__``    un LITERAL escrito donde se espera T   ``scope_resolver``
    ``__eq__``     ``a == b`` / ``a != b``                el runtime (por tipo)
    ``__cmp__``    ``a < b`` / ``<=`` / ``>`` / ``>=``    el runtime (por tipo)
    ============  =====================================  ==================

``print``/``len`` NO son keywords (filosofía libsrX: pocos tokens): son
identificadores que, si no resuelven a una función declarada, despachan al
hook del tipo del primer argumento (:data:`CALL_HOOKS`). Una función normal
llamada ``print`` declarada por el usuario tiene prioridad sobre el hook.
"""

# Este paquete reemplaza al modulo hooks.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .vocabulary import HookKind, HookSpec, HOOK_SPECS, KNOWN_HOOKS, CALL_HOOKS, classify_hook
from .owner import hook_owner_type_name, _nominal_ptr_target, _nominal_target
from .validation import validate_hook, _validate_declared

__all__ = ["HookKind", "HookSpec", "HOOK_SPECS", "KNOWN_HOOKS", "CALL_HOOKS", "classify_hook", "validate_hook", "hook_owner_type_name"]
