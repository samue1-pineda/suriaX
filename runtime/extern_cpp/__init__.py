"""``#extern cpp`` EJECUTABLE: compilar el bloque y ligarlo a sus prototipos.

El bloque de C++ ya viajaba hasta el otro lado —el lector nativo lo escribe
como una unidad de traducción con ``#line`` (``suriax-hir --emit-cpp``)—, pero
ahí se quedaba: nadie lo compilaba y nada lo llamaba. Esto cierra el viaje.

El mecanismo NO es nuevo: es el de siempre en este proyecto, *prototipo +
intrínseco*. Un ``fn abre_ventana() -> void;`` sin cuerpo es un contrato que
alguien tiene que cumplir; ``intrinsics.py`` lo cumple con Python y aquí se
cumple con el C++ que el propio programa trae::

    #extern cpp{
    #include <iostream>
    extern "C" void saluda() { std::cout << "hola\\n"; }
    }

    fn saluda() -> void;           // el prototipo que lo invoca

    fn main() -> int { saluda(); return 0; }

Tres decisiones que conviene tener presentes:

* **``extern "C"`` es obligatorio** en el lado C++. El símbolo se busca por su
  NOMBRE, y el *mangling* de C++ lo cambia según la firma: sin ``extern "C"``
  el enlace fallaría por algo que no se ve en el código.
* **Solo se ligan los prototipos que el programa declara.** Una función C++
  que nadie declaró en suriaX no se toca: el contrato lo fija el lenguaje, no
  lo que exporte la biblioteca.
* **No se compila si nada cambió.** El ``.so`` se reconstruye solo cuando el
  ``.cpp`` generado es más nuevo, porque invocar al compilador de C++ en cada
  ejecución convertiría un programa de 20 ms en uno de dos segundos.

Esto es el puente del INTÉRPRETE. El backend nativo ligará los mismos
símbolos en su enlazado, sin ``ctypes`` de por medio; lo que tiene que
coincidir entre los dos es la tabla de tipos de abajo, no el mecanismo.
"""

# Este paquete reemplaza al modulo extern_cpp.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .toolchain import _cpp_standard, FLAGS_ENV, _compilador, _banderas
from .abi import _CTYPES, _tabla, _PTR_BYTE, _NO_ABI, _ctypes_type
from .sources import _blocks, _requirements, _prototypes, _fuente, _target_path, _settings
from .build import _MODULE_PREFIX, definidos_coff, _build
from .buffers import _BUFFER, _to_buffer
from .binding import Report, _wrap, bind

__all__ = ["Report", "bind"]
