"""Parser de suriaX: orquestador.

Coordina el ``Cursor`` (``cursor.py``) y el ``ParserContext``
(``context.py``) para invocar el punto de entrada gramatical
(``grammar/program.py``), que combina descenso recursivo LL(k) para
sentencias/declaraciones con el motor Pratt (``pratt.py``) para expresiones.

Tambien atiende las directivas de prueba orquestadas por ``#test``:

 - ``#test lexer``  -> vuelca el arreglo de tokens a consola (sin parsear).
 - ``#test parser``  -> parsea y vuelca el AST en JSON.
 - ``#test ast``     -> parsea, resuelve tipos explicitos (AST-tipado, ver
   ``typed_ast.py``) y vuelca el resultado en JSON.
 - ``#test sem``     -> parsea y corre la fase Semantica
   (``selfhost/frontend/semantic/``), vuelca la tabla de simbolos en JSON. El
   import de ``semantic`` es DIFERIDO (dentro del metodo): el paquete
   ``parser`` no debe depender de ``semantic`` en tiempo de carga -- son
   fases separadas, la dependencia es solo de esta directiva de depuracion.
 - ``#test hir``     -> pipeline completo + emision del HIR en el formato de
   TEXTO de protobuf (``src/HIR/emmit_IR/``, import igual de diferido:
   requiere la dependencia ``protobuf`` solo si se usa).

Estas directivas son un atajo de depuracion (ver ROADMAP.md, Fase 2); el
punto de entrada real para el resto del compilador es :meth:`Parser.parse`.
"""

# Este paquete reemplaza al modulo parser.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .parser import Parser

__all__ = ["Parser"]
