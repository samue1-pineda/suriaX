"""La cabecera del archivo generado y los enums del esquema."""

_INCLUDES = ("bit", "cstddef", "cstdint", "istream", "iterator", "map", "memory",
             "stdexcept", "string", "utility", "vector")


def emit_banner(w) -> None:
    w("// ============================================================================")
    w("// GENERADO por utils/gen_hir_cpp.py desde compiler/suriax_hir/proto/hir.proto.")
    w("// NO EDITAR A MANO: cambia el .proto y vuelve a correr el script. Una prueba")
    w("// (test_backend_cpp) falla si este archivo no es lo que el script genera.")
    w("//")
    w("// El modelo del HIR en C++, sin libprotobuf: la misma API que genera protoc")
    w("// (x(), has_x(), x(i), x_size(), node_case()...) y un lector del formato de")
    w("// protobuf que hace lo mismo que compiler/suriax_hir/wire.py.")
    w("// ============================================================================")
    w("#pragma once")
    w("")
    for inc in _INCLUDES:
        w(f"#include <{inc}>")
    w("")
    w("namespace suriax::hir::v0 {")
    w("")


def emit_enums(w, esquema) -> None:
    w("// --- enums (sin ámbito, al nivel del paquete: como los de protoc) ----------")
    w("")
    for nombre, items in esquema.enums.items():
        w(f"enum {nombre} : int {{")
        for item, valor in items.items():
            w(f"    {item} = {valor},")
        w("};")
        w("")
        w(f"inline std::string {nombre}_Name(int valor) {{")
        w("    switch (valor) {")
        for item, valor in items.items():
            w(f"        case {valor}: return \"{item}\";")
        w("        default: return std::string();")
        w("    }")
        w("}")
        w("")
