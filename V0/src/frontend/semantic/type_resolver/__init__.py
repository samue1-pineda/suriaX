"""Enlace de tipos nominales — colaborador de la resolución de scopes.

Fue la **pasada 2** del frontend: un recorrido plano y propio de todo el
árbol. Dejó de serlo porque validar un tipo exige saber QUÉ SCOPE se está
mirando, y un recorrido sin scopes no puede: un ``type`` declarado dentro de
una función no lo veía nadie y su primer uso salía como ``AST005``.

Ahora es un colaborador al que ``scope_resolver`` llama en el punto exacto en
que cada anotación entra en juego. La lógica es la MISMA —no se duplicó nada,
se movió el *cuándo*—, y el frontend hace un recorrido menos.

Cada tipo NOMINAL escrito en el fuente (``Punto p;``, ``ptr Punto``,
``fn f() -> Nodo?``, ``sizeof(Punto)``, ``make Punto in r``) debe apuntar a
un ``struct``/``enum``/``type`` registrado por la pasada 1. El que no,
produce ``ASTError.UnknownTypeError`` (AST005 — taxonomía reutilizada, ver
``ARQUITECTURA.md`` secc. 2).

El nombre puede venir CUALIFICADO (``const dt.int8 x;``): un tipo publicado
por una librería importada. Ese camino lo recorre
``type_service.lookup_type_path`` — esta pasada solo traduce su resultado al
diagnóstico correspondiente. Un tipo cuya raíz es un import que no cargó NO
produce error aquí (ya se reportó en el ``#import``).

Se valida cada nombre nominal alcanzable desde un ``Type`` que dejó
``typed_ast.py`` (desenvolviendo ``ptr``/``?``/``error``). Los nombres ya
validados se cachean (``seen``) — en un programa con cientos de usos de
``Punto`` la búsqueda en scope se paga una vez; los usos NO válidos no se
cachean, para reportar cada ocurrencia con su posición real.

**La caché es por SCOPE, no por programa.** Cuando era una pasada plana un
nombre resolvía siempre a lo mismo, así que cachearlo de por vida era
correcto. Con scopes deja de serlo: un tipo local puede sombrear a uno
global, y recordar el primero daría el tipo equivocado dentro del bloque. Por
eso ``invalidate()`` la vacía al abrir y cerrar un scope que declara tipos.

Aquí también se enlaza el hook ``__sizeof__`` (tabla de mapeo de
``ARQUITECTURA.md`` secc. 8: ``SizeofExpr`` es responsabilidad de esta
pasada): ``sizeof(T)`` con un ``__sizeof__(T ptr)`` declarado queda anotado
en ``SizeofExpr.hook`` para el HIR.
"""

# Este paquete reemplaza al modulo type_resolver.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .binder import TypeBinder

__all__ = ["TypeBinder"]
