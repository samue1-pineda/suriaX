"""Sentencias: declaración de variables, control de flujo, return, throw,
 try/catch, move y free como sentencia, sentencias sin efecto.

Parte de la resolución de scopes: un mixin de
``resolver.ScopeResolver``, que comparte su estado (``self.ctx``,
``self.locals``...). Movido sin cambios desde ``scope_resolver.py``.
"""

# Este paquete reemplaza al modulo statements.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .mixin import StatementsMixin
