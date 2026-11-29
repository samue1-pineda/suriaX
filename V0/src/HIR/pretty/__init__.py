"""Vista LEGIBLE del HIR (``--hir-pretty``).

Es la respuesta a una medición incómoda: ``module_to_text`` —el
``text_format`` de protobuf— era el proceso **más caro de toda la fase**,
551 ms y 5,5 MB de texto para un programa de 47 k tokens, ocho veces lo que
cuesta emitir el ``.phir``. Y a cambio de ese precio daba el árbol crudo del
protobuf: veinte líneas anidadas para escribir ``return a + b``.

Esta vista tiene otro objetivo. No describe el *formato*; describe el
**programa tal como el HIR lo dejó**, que es lo que uno quiere ver al
preguntarse "¿qué le llegó al intérprete?". Una línea por sentencia, las
expresiones en línea con su tipo resuelto, y la posición del fuente a la
derecha para poder cruzarla con el código::

    unit programa.srcx   schema 2 · 4 items · 12 símbolos · 5 tipos

    types
      #1 int      #2 bool     #3 Punto    #4 Punto ptr

    fn suma(int a, int b) -> int                              @14:1
      return (a:int + b:int):int                              @15:5

    fn main() -> int                                          @28:1
      var Punto p = Punto{x: 1:int, y: 2:int}                 @29:5
      if (total:int > 2:int):bool                             @32:5
        stdp.println("mayor")                                 @33:9

``--hir-text`` no desaparece: sigue siendo la herramienta para depurar el
*wire format* (qué tag lleva qué), que es una pregunta distinta.

**La destrucción también se ve, y nadie la escribió.** Los ``drop`` al cerrar
un bloque, la marca ``⟨transfiere⟩`` de un retorno que cede la propiedad y el
``⟨temporal …⟩`` de un valor que nadie recibe son decisiones del frontend que
viajan en el HIR. En un lenguaje cuyo modelo de memoria es la característica
principal, "¿qué decidió el compilador que hay que destruir aquí?" es justo
la pregunta que se le hace a esta vista::

    fn main() -> int
      var R a = R{id: 1}                                      @14:5
      fabrica()  ⟨temporal __free__ de R⟩:R                   @16:5
      return 0                                                @17:5
      drop a  ⟨hook __free__ de R⟩

**El pool no se ve, y ese es el punto.** Desde el esquema v2 los nodos
guardan un ``type_id``; aquí se resuelve contra ``Module.types`` y se imprime
``Punto ptr mutable``, no ``#7``. Plegar el artefacto lo hizo más pequeño sin
hacerlo menos legible — siempre que exista esta vista.

Escribe en **streaming** sobre un archivo: nunca construye la cadena
completa en memoria (el texto de protobuf sí lo hacía, 24 MB para el mayor
de los programas de prueba).
"""

# Este paquete reemplaza al modulo pretty.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .types import _POS_COL, format_type, _wrapped
from .printer import _Printer
from .api import write_pretty, pretty

__all__ = ["format_type", "pretty", "write_pretty"]
