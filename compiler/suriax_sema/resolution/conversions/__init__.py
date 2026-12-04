"""Conversiones y asignabilidad: cast, sizeof, literales con rango y cómo se
 escribe un tipo en un mensaje.

Parte de la resolución de scopes: un mixin de
``resolver.ScopeResolver``, que comparte su estado (``self.ctx``,
``self.locals``...). Movido sin cambios desde ``scope_resolver.py``.
"""

# Este paquete reemplaza al modulo conversions.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .mixin import ConversionsMixin
