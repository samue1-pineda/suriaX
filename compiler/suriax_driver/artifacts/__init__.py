"""Los artefactos de CADA fase, como datos, para un visualizador.

Es el cuarto canal de consulta del driver, junto a los de ``inspect.py``:
``emit_stage`` enseña UNA fase por el volcador del parser (texto, a stdout),
y esto entrega **todas** las fases a la vez y como estructuras, que es lo que
necesita una página que las muestra una al lado de otra.

Vive en el driver por el mismo motivo que las otras tres: la pregunta es del
compilador. Quién la dibuja —una página web, un editor, una terminal— es
decisión de quien llama, y por eso aquí no se genera ni una etiqueta HTML.

Cada fase se entrega **aunque las anteriores hayan fallado**, hasta donde se
pueda llegar: un programa con un error de sintaxis igual tiene tokens, y
verlos es justo lo que explica el error. Lo que no se pudo producir viaja
como ``None`` con su motivo, nunca como un artefacto vacío que parezca válido.
"""

# Este paquete reemplaza al modulo artifacts.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .diagnostics import _diag, _value_of
from .tokens import _tokens, lex_only
from .symbols import _scopes, _symbols, _postfix_of, _hook_name
from .link import _link_info
from .collect import collect

__all__ = ["collect", "lex_only"]
