"""El generador de ``backend/include/hir/hir_modelo.hpp`` desde ``hir.proto``.

Genera un decodificador del formato de protobuf con la API de ``protoc``, sin
``libprotobuf``; el resultado se guarda en el repositorio. Por qué, en
``docs/source/internals/vm.md``. La entrada es ``utils/gen_hir_cpp.py``.
"""

from .generate import generate
from .cli import main

__all__ = ["generate", "main"]
