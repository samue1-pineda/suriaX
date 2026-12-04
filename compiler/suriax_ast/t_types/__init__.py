""""""

# Este paquete reemplaza al modulo t_types.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .token_type import TokenType, KEYWORDS, DIRECTIVES
from .token import Interp, StringValue, Token
