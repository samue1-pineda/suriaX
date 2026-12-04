"""El generador de ``backend/include/suriax/hir/hir_modelo.hpp`` desde ``hir.proto``.

El backend C++ leía el HIR con las clases que genera ``protoc`` y enlazaba
``libprotobuf``: una dependencia que en Windows no se consigue fácil y que
dejaba la VM sin construir (y sus pruebas omitidas). Python y el target web ya
la habían soltado con un decodificador propio; este paquete hace lo mismo para
C++, pero GENERANDO el decodificador en vez de escribirlo a mano:

- ``hir.proto`` sigue siendo la fuente única. El esquema se lee con el mismo
  lector que usa el decodificador de Python (``compiler/suriax_hir/schema.py``), así
  que los dos lados entienden exactamente el mismo subconjunto de proto3.
- La API es la de ``protoc`` (``x()``, ``has_x()``, ``x(i)``, ``x_size()``,
  ``node_case()``, ``kLiteral``...): el código del backend no cambia.
- El resultado se GUARDA en el repositorio: construir el backend no necesita
  Python ni ``protoc``, solo CMake y un compilador de C++20. Una prueba
  (``test_modelo_hir_cpp``) comprueba que el archivo guardado es exactamente
  lo que este paquete genera, así que no puede desincronizarse del ``.proto``.

La entrada es ``utils/gen_hir_cpp.py``. Cada archivo hace una cosa:

    paths.py              dónde están el .proto, schema.py y la salida
    schema.py             leer el esquema y nombrar en C++ (clases, accesores, tipos)
    preamble.py           la cabecera del archivo generado y los enums
    infrastructure.hpp    el C++ fijo: el lector del formato, Caja y Mapa
    readers.py            el 'case' que lee cada campo del formato de protobuf
    fields.py             los accesores de cada campo (mapa, repetido, mensaje, escalar)
    messages.py           una clase por mensaje: su declaración y sus definiciones
    generate.py           el archivo entero
    cli.py                regenerar o comprobar (--check)
"""

from .generate import generate
from .cli import main

__all__ = ["generate", "main"]
