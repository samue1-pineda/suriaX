"""Propiedad: transferencias, copias de dueños, préstamos que se ceden y
 escrituras en copias temporales.

Parte de la resolución de scopes: un mixin de
``resolver.ScopeResolver``, que comparte su estado (``self.ctx``,
``self.locals``...). Movido sin cambios desde ``scope_resolver.py``.
"""

# Este paquete reemplaza al modulo ownership.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .mixin import OwnershipMixin
