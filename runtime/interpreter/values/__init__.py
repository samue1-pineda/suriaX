"""Modelo de valores en runtime (secc. 5).

Los primitivos se representan con nativos de Python (``int``/``float``/
``bool``/``str``; ``char`` = ``str`` de 1 code point; ``null`` = ``None``):
cero envoltura en el camino caliente. Solo lo que Python no trae se
representa con clases propias (``__slots__``, comparación explícita):

 - :class:`FunctionValue` — una ``fn`` ligada a su unidad (sus globales).
 - :class:`Namespace` — un import ligado (``const IO = #import IO;``).
 - :class:`StructValue` — instancia de struct: campos como CELDAS (para
   que ``&p.x`` y la escritura a través de punteros tengan destino real).
 - :class:`TypeValue` — un valor del metatipo ``type`` (``const type int8;``).

Los punteros viven en :mod:`memory.pointer` (son instrucción de memoria,
no un valor más).
"""

# Este paquete reemplaza al modulo values.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .callables import FunctionValue, LambdaValue
from .namespaces import Namespace, TypeValue
from .structs import StructValue, _field_repr, copy_on_bind, _copy_field
from .enums import EnumNamespace, VariantCtor, EnumItem, EnumValue
from .formatting import format_value

__all__ = ["FunctionValue", "LambdaValue", "Namespace", "StructValue", "TypeValue", "copy_on_bind", "EnumNamespace", "VariantCtor", "EnumItem", "EnumValue", "format_value"]
