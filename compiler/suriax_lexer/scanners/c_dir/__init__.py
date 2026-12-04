"""Scanner de directivas y utilidades de comentarios.

 - directivas: comienzan con ``#``. El lexer emite un unico token
   ``DIRECTIVE`` cuyo ``value`` es el nombre de la directiva (``import``,
   ``export``, ``extern``, ``test``, ``from``). La SEMANTICA de cada directiva
   vive en el parser; el lexer solo valida que el nombre exista.

 - bloque extern crudo: ``#extern cpp{ ... }`` para interoperabilidad C++. El
   contenido entre llaves NO se tokeniza con las reglas de suriaX (es C++); se
   captura como texto crudo en un token ``RAW_BLOCK``. El scanner de directivas
   emite ``DIRECTIVE('extern')`` + ``IDENTIFIER('cpp')`` + ``RAW_BLOCK(<c++>)``.

 - comentarios: ``//`` (una linea) y ``/- -/`` (multilinea). El salto de
   comentarios lo invoca el lexer en su bucle principal, en el mismo paso de
   tokenizacion (sin segunda pasada ni copia del texto).
"""

# Este paquete reemplaza al modulo c_dir.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .comments import skip_line_comment, skip_block_comment
from .extern_block import _peek_extern_cpp, _scan_requires, _scan_extern_block
from .directives import scan_directive
from .decorators import scan_decorator
