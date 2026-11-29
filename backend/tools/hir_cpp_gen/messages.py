"""Una clase de C++ por mensaje del esquema.

La DECLARACIÓN va en la clase (``w``); las DEFINICIONES van a ``d`` y se
escriben después de todas las clases, para que ningún contenedor se use con
un tipo todavía incompleto.
"""

from .fields import emit_field
from .schema import camel


def emit_message(names, nombre: str, msg, w, d) -> None:
    c = names.class_name(nombre)
    hijos = [h for h, p in names.anidados.items() if p == nombre]
    w(f"class {c} {{")
    w(" public:")
    for h in hijos:
        w(f"    using {h} = {names.class_name(h)};")
    _special_members(c, w, d)

    miembros: list = []
    casos_de_lectura: list = []
    _oneofs(c, msg, w, d, miembros)
    for fname, f in msg.fields.items():
        casos_de_lectura.append((f.number, emit_field(names, c, fname, f, w, d, miembros)))

    w(" private:")
    for linea in miembros:
        w(linea)
    w("};")
    w("")
    _reader(c, casos_de_lectura, d)


def _special_members(c: str, w, d) -> None:
    """Construcción, copia, movimiento, la instancia vacía y las entradas
    'ParseFrom*' de protoc."""
    w(f"    {c}();")
    w(f"    {c}(const {c}&);")
    w(f"    {c}& operator=(const {c}&);")
    w(f"    {c}({c}&&) noexcept;")
    w(f"    {c}& operator=({c}&&) noexcept;")
    w(f"    ~{c}();")
    w(f"    static const {c}& default_instance();")
    w("    bool ParseFromString(const std::string& datos);")
    w("    bool ParseFromArray(const void* datos, int largo);")
    w("    bool ParseFromIstream(std::istream* entrada);")
    w("    bool _lee(detalle::Lector& lector, std::size_t fin);")
    d(f"inline {c}::{c}() = default;")
    d(f"inline {c}::{c}(const {c}&) = default;")
    d(f"inline {c}& {c}::operator=(const {c}&) = default;")
    d(f"inline {c}::{c}({c}&&) noexcept = default;")
    d(f"inline {c}& {c}::operator=({c}&&) noexcept = default;")
    d(f"inline {c}::~{c}() = default;")
    d(f"inline const {c}& {c}::default_instance() {{ static const {c} vacio; return vacio; }}")
    d(f"inline bool {c}::ParseFromString(const std::string& datos) {{")
    d("    return ParseFromArray(datos.data(), static_cast<int>(datos.size()));")
    d("}")
    d(f"inline bool {c}::ParseFromArray(const void* datos, int largo) {{")
    d(f"    *this = {c}();")
    d("    detalle::Lector lector(static_cast<const unsigned char*>(datos),")
    d("                           static_cast<std::size_t>(largo));")
    d("    return _lee(lector, static_cast<std::size_t>(largo));")
    d("}")
    d(f"inline bool {c}::ParseFromIstream(std::istream* entrada) {{")
    d("    std::string datos((std::istreambuf_iterator<char>(*entrada)),")
    d("                      std::istreambuf_iterator<char>());")
    d("    if (entrada->bad()) return false;")
    d("    return ParseFromString(datos);")
    d("}")


def _oneofs(c: str, msg, w, d, miembros: list) -> None:
    """Por cada 'oneof': el enum de su caso y el campo que lo discrimina."""
    for oneof, campos in msg.oneofs.items():
        en = camel(oneof) + "Case"
        w(f"    enum {en} : int {{")
        for campo in campos:
            f = msg.fields[campo]
            w(f"        k{camel(campo)} = {f.number},")
        w(f"        {oneof.upper()}_NOT_SET = 0,")
        w("    };")
        w(f"    {en} {oneof}_case() const;")
        d(f"inline {c}::{en} {c}::{oneof}_case() const {{ return static_cast<{en}>({oneof}_caso_); }}")
        miembros.append(f"    int {oneof}_caso_ = 0;")


def _reader(c: str, casos_de_lectura: list, d) -> None:
    """``_lee``: recorre las etiquetas del mensaje y despacha por número."""
    d(f"inline bool {c}::_lee(detalle::Lector& lector, std::size_t fin) {{")
    d("    while (lector.pos() < fin) {")
    d("        std::uint64_t etiqueta;")
    d("        if (!lector.varint(etiqueta)) return false;")
    d("        const int tipo = static_cast<int>(etiqueta & 7);")
    if casos_de_lectura:
        d("        switch (etiqueta >> 3) {")
        for _, cuerpo in sorted(casos_de_lectura):
            d(cuerpo)
        d("        default:")
        d("            if (!lector.salta(tipo)) return false;")
        d("        }")
    else:
        d("        if (!lector.salta(tipo)) return false;")
    d("    }")
    d("    return lector.pos() == fin;")
    d("}")
    d("")
