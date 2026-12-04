"""Los accesores de un campo, con la API de ``protoc``.

Cada función escribe la DECLARACIÓN del accesor en la clase (``w``), su
DEFINICIÓN aparte (``d``: van después de todas las clases), el miembro que
guarda el valor (``miembros``), y devuelve el ``case`` que lo lee.

El miembro se llama ``m_<campo>``: nunca choca con el accesor (``sizeof_()``).
"""

from .readers import read_map_case, read_message_case, read_repeated_case, read_scalar_case
from .schema import accessor, camel


def emit_field(names, c: str, fname: str, f, w, d, miembros: list) -> str:
    t = names.cpp_type(f.type)
    if f.is_map:
        return _map_field(c, fname, f, t, w, d, miembros)
    if f.repeated:
        return _repeated_field(names, c, fname, f, t, w, d, miembros)
    if names.is_message(f.type):
        return _message_field(c, fname, f, t, w, d, miembros)
    return _scalar_field(names, c, fname, f, t, w, d, miembros)


def _oneof_mark(f, fname: str) -> str:
    """La línea que fija el caso del 'oneof' al leer el campo, si es de uno."""
    return f"            {f.oneof}_caso_ = k{camel(fname)};\n" if f.oneof else ""


def _map_field(c, fname, f, t, w, d, miembros) -> str:
    a = accessor(fname)
    m = f"m_{fname}"
    w(f"    const detalle::Mapa<{t}>& {a}() const;")
    d(f"inline const detalle::Mapa<{t}>& {c}::{a}() const {{ return {m}; }}")
    w(f"    int {fname}_size() const;")
    d(f"inline int {c}::{fname}_size() const {{ return static_cast<int>({m}.size()); }}")
    miembros.append(f"    detalle::Mapa<{t}> {m};")
    return read_map_case(f, t, m)


def _repeated_field(names, c, fname, f, t, w, d, miembros) -> str:
    a = accessor(fname)
    m = f"m_{fname}"
    es_msg = names.is_message(f.type)
    ref = f"const {t}&" if es_msg or f.type == "string" else t
    w(f"    const std::vector<{t}>& {a}() const;")
    w(f"    {ref} {a}(int i) const;")
    w(f"    int {fname}_size() const;")
    d(f"inline const std::vector<{t}>& {c}::{a}() const {{ return {m}; }}")
    d(f"inline {ref} {c}::{a}(int i) const {{ return {m}.at(static_cast<std::size_t>(i)); }}")
    d(f"inline int {c}::{fname}_size() const {{ return static_cast<int>({m}.size()); }}")
    if es_msg:
        w(f"    {t}* add_{fname}();")
        d(f"inline {t}* {c}::add_{fname}() {{ return &{m}.emplace_back(); }}")
        # acceso MUTABLE a un elemento ('mutable_x(i)' de protoc): lo
        # necesita quien reescribe el arbol en sitio (la normalizacion del
        # esquema 1, backend/src/schema_v1.cpp)
        w(f"    {t}* mutable_{a}(int i);")
        d(f"inline {t}* {c}::mutable_{a}(int i) {{ return &{m}.at(static_cast<std::size_t>(i)); }}")
    else:
        w(f"    void add_{fname}({t} valor);")
        d(f"inline void {c}::add_{fname}({t} valor) {{ {m}.push_back(std::move(valor)); }}")
    w(f"    void clear_{fname}();")
    d(f"inline void {c}::clear_{fname}() {{ {m}.clear(); }}")
    miembros.append(f"    std::vector<{t}> {m};")
    return read_repeated_case(f, t, m, es_msg, names.is_enum(f.type))


def _message_field(c, fname, f, t, w, d, miembros) -> str:
    a = accessor(fname)
    m = f"m_{fname}"
    caso = f.oneof
    w(f"    bool has_{a}() const;")
    w(f"    const {t}& {a}() const;")
    w(f"    {t}* mutable_{a}();")
    if caso:
        k = f"k{camel(fname)}"
        d(f"inline bool {c}::has_{a}() const {{ return {caso}_caso_ == {k}; }}")
        d(f"inline const {t}& {c}::{a}() const {{")
        d(f"    return {caso}_caso_ == {k} && {m}.hay() ? {m}.valor() : {t}::default_instance();")
        d("}")
        d(f"inline {t}* {c}::mutable_{a}() {{ {caso}_caso_ = {k}; return &{m}.crea(); }}")
    else:
        d(f"inline bool {c}::has_{a}() const {{ return {m}.hay(); }}")
        d(f"inline const {t}& {c}::{a}() const {{ return {m}.hay() ? {m}.valor() : {t}::default_instance(); }}")
        d(f"inline {t}* {c}::mutable_{a}() {{ return &{m}.crea(); }}")
        w(f"    void clear_{a}();")
        d(f"inline void {c}::clear_{a}() {{ {m}.borra(); }}")
    miembros.append(f"    detalle::Caja<{t}> {m};")
    return read_message_case(f, m, _oneof_mark(f, fname))


def _scalar_field(names, c, fname, f, t, w, d, miembros) -> str:
    """Un escalar o un enum singular."""
    a = accessor(fname)
    m = f"m_{fname}"
    caso = f.oneof
    es_enum = names.is_enum(f.type)
    if es_enum:
        w(f"    {t} {a}() const;")
        w(f"    void set_{fname}({t} valor);")
        miembros.append(f"    int {m} = 0;")
        if caso:
            k = f"k{camel(fname)}"
            d(f"inline {t} {c}::{a}() const {{ return static_cast<{t}>({caso}_caso_ == {k} ? {m} : 0); }}")
            d(f"inline void {c}::set_{fname}({t} valor) {{ {caso}_caso_ = {k}; {m} = valor; }}")
        else:
            d(f"inline {t} {c}::{a}() const {{ return static_cast<{t}>({m}); }}")
            d(f"inline void {c}::set_{fname}({t} valor) {{ {m} = valor; }}")
    else:
        ret = "const std::string&" if f.type == "string" else t
        w(f"    {ret} {a}() const;")
        w(f"    void set_{fname}({t} valor);")
        miembros.append(f"    {t} {m}{{}};")
        if caso:
            k = f"k{camel(fname)}"
            w(f"    bool has_{a}() const;")
            d(f"inline bool {c}::has_{a}() const {{ return {caso}_caso_ == {k}; }}")
            if f.type == "string":
                d(f"inline {ret} {c}::{a}() const {{ static const std::string vacio; return {caso}_caso_ == {k} ? {m} : vacio; }}")
            else:
                d(f"inline {ret} {c}::{a}() const {{ return {caso}_caso_ == {k} ? {m} : {t}{{}}; }}")
            d(f"inline void {c}::set_{fname}({t} valor) {{ {caso}_caso_ = {k}; {m} = std::move(valor); }}")
        else:
            d(f"inline {ret} {c}::{a}() const {{ return {m}; }}")
            d(f"inline void {c}::set_{fname}({t} valor) {{ {m} = std::move(valor); }}")
    return read_scalar_case(f, m, es_enum, _oneof_mark(f, fname))
