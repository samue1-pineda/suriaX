"""El archivo ``hir_modelo.hpp`` entero, como texto."""

from .messages import emit_message
from .paths import INFRASTRUCTURE
from .preamble import emit_banner, emit_enums
from .schema import Names, load_schema, nested_parents


def _infrastructure() -> str:
    # modo texto: un checkout con CRLF (core.autocrlf en Windows) genera el
    # mismo archivo que uno con LF
    with open(INFRASTRUCTURE, encoding="utf-8") as fh:
        return fh.read()


def generate() -> str:
    esquema, texto = load_schema()
    names = Names(esquema, nested_parents(texto))

    s: list = []
    w = s.append
    emit_banner(w)
    emit_enums(w, esquema)
    w(_infrastructure())

    # declaraciones adelantadas
    for nombre in esquema.messages:
        w(f"class {names.class_name(nombre)};")
    w("")

    definiciones: list = []
    for nombre, msg in esquema.messages.items():
        emit_message(names, nombre, msg, w, definiciones.append)

    w("// --- definiciones: DESPUÉS de todas las clases, para que ningún contenedor se")
    w("// use con un tipo todavía incompleto (lo que C++ exige para vector y compañía)")
    w("")
    s.extend(definiciones)
    w("}  // namespace suriax::hir::v0")
    w("")
    return "\n".join(s)
