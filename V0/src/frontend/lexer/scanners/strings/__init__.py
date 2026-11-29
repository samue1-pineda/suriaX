"""Scanner de literales de cadena (STRING), f-string (interpolada) y CHAR.

 - cadenas planas: delimitadas por comillas dobles ``"..."``. **No**
   interpolan: ``{`` y ``}`` son caracteres literales como cualquier otro
   (``"hola {x}"`` es exactamente ese texto). Decision de diseno: la
   interpolacion es OPT-IN, asi ``print`` (texto plano) y ``printf``
   (formateado) son operaciones distintas.
 - f-strings: prefijo explicito ``f"..."``. Soportan **interpolacion**:
   ``f"hola{a}"`` descompone el valor en segmentos de texto literal e
   interpolaciones ``{expr}`` (ver :class:`StringValue`). Para una llave
   literal dentro de una f-string se escribe ``{{`` o ``}}`` (estilo
   f-string de Python). Lo que va entre ``{`` y ``}`` es CODIGO, como en
   Python 3.12 y C#: un literal dentro se escribe tal cual (``f"{len("ab")}"``,
   ``f"{'}'}"``) y sus comillas y llaves no cierran nada; un ``\\`` fuera de
   un literal es :class:`InvalidEscapeSequenceError` (LEX005), con la forma
   correcta en el mensaje (ver :func:`find_interpolation_end`).
 - caracteres: delimitados por comillas simples ``'x'`` (un solo code point,
   sin interpolacion). NO se concatenan entre si: son ``CHAR_LIT``, otro
   token, igual que en C.

Dos literales de cadena ADYACENTES forman uno solo (``"parte uno " "parte
dos"``), como en C, C++ y Python. La fusion la hace el lexer
(:func:`join_adjacent`), que es donde no cuesta nada: con ``+`` el mismo
resultado exigia una concatenacion en ejecucion.

Ambas formas de cadena producen el mismo ``TokenType.STRING_LIT`` con un
:class:`StringValue` como valor: las fases posteriores distinguen por
``StringValue.is_interpolated``, no por el prefijo (el prefijo solo habilita
el mecanismo, no cambia el tipo del literal: siempre ``str``).

Soporta secuencias de escape basicas. Una cadena/caracter sin cerrar produce
:class:`UnterminatedStringError` (LEX003); un escape no reconocido produce
:class:`InvalidEscapeSequenceError` (LEX005); un literal de caracter vacio o de
mas de un code point produce :class:`InvalidCharacterLiteralError` (LEX012);
una interpolacion sin cerrar (``{`` sin ``}``) en una f-string produce
:class:`InvalidTokenError` (LEX002).
"""

# Este paquete reemplaza al modulo strings.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .escapes import _ESCAPES, _string_end, _char_end
from .interpolation import _opens_fstring, find_interpolation_end, join_adjacent
from .quoted import scan_string, scan_fstring, _scan_quoted
from .char import scan_char
