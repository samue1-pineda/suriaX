// El catalogo de formas de los objetos.
#include "shapes.hpp"

namespace suriax::mir::lowering {

Shapes::Declaration Shapes::declaration(const std::string& nombre) const {
    const std::size_t punto = nombre.rfind('.');
    const std::string suelto =
        punto == std::string::npos ? nombre : nombre.substr(punto + 1);
    const auto mirar = [&](const pb::Module& m) -> Declaration {
        Declaration d;
        for (const pb::Decl& decl : m.items()) {
            if (decl.node_case() == pb::Decl::kStructDecl &&
                decl.struct_decl().name() == suelto) {
                d.modulo = &m;
                d.estructura = &decl.struct_decl();
                return d;
            }
            if (decl.node_case() == pb::Decl::kEnumDecl &&
                decl.enum_decl().name() == suelto) {
                d.modulo = &m;
                d.enumeracion = &decl.enum_decl();
                return d;
            }
        }
        return d;
    };
    if (punto == std::string::npos) return mirar(image_.main().module());
    const std::string prefijo = nombre.substr(0, punto);
    for (const std::unique_ptr<hir::Unit>& u : image_.units()) {
        if (!alias_is(u->alias(), prefijo)) continue;
        Declaration d = mirar(u->module());
        if (d.modulo != nullptr) return d;
    }
    return {};
}

void Shapes::mark_cell(const pb::StructDecl* st, int campo) {
    celdas_.emplace(st, campo);
}

bool Shapes::field_in_cell(const pb::StructDecl* st, int campo) const {
    return celdas_.count({st, campo}) != 0;
}

bool Shapes::is_sum(const pb::EnumDecl& en) {
    for (const pb::EnumItem& it : en.items()) {
        if (it.payload_type_ids_size() > 0) return true;
    }
    return false;
}

bool Shapes::is_owned(const pb::Type& t) const {
    switch (t.kind()) {
        case pb::NOMINAL: {
            const Declaration d = declaration(t.name());
            if (d.estructura != nullptr) return true;
            return d.enumeracion != nullptr && is_sum(*d.enumeracion);
        }
        // La celda de un 'int?' es suya: se copia y se libera con el.
        case pb::NULLABLE:
            return t.has_inner() && (is_scalar(t.inner()) || is_owned(t.inner()));
        case pb::ERROR:
            return t.has_inner() && is_owned(t.inner());
        default:
            return false;
    }
}

std::int32_t Shapes::shape(const pb::Type& t) {
    // La celda de un 'int?': un objeto de un campo sin nada propio. Tiene
    // forma para que un bloque de ellas ('Vector<int?>') sepa que sus celdas
    // son objetos, y para que '--memoria' diga de que son.
    if (is_box(t)) {
        const std::string clave = hir::type_key(t);
        const auto hecha = memo_.find(clave);
        if (hecha != memo_.end()) return hecha->second;
        const auto id = static_cast<std::int32_t>(program_.layouts.size());
        memo_.emplace(clave, id);
        program_.layouts.push_back(Layout{hir::format_type(t), false, {}, {}, {}, {}, {}});
        tipos_.push_back(t);
        return id;
    }
    if (t.kind() == pb::NULLABLE || t.kind() == pb::ERROR) {
        return t.has_inner() ? shape(t.inner()) : -1;
    }
    if (t.kind() != pb::NOMINAL) return -1;
    const std::string clave = hir::type_key(t);
    const auto hecha = memo_.find(clave);
    if (hecha != memo_.end()) return hecha->second;
    const Declaration d = declaration(t.name());
    if (d.estructura == nullptr &&
        (d.enumeracion == nullptr || !is_sum(*d.enumeracion))) {
        return -1;
    }
    // El indice se reserva antes de mirar los campos: un tipo puede
    // nombrarse a si mismo a traves de un nullable.
    const auto id = static_cast<std::int32_t>(program_.layouts.size());
    memo_.emplace(clave, id);
    program_.layouts.push_back(Layout{hir::format_type(t), d.enumeracion != nullptr, {}, {}, {}, {}, {}});
    tipos_.push_back(t);
    std::vector<std::vector<std::uint32_t>> propios;
    std::vector<std::vector<std::uint32_t>> bloques;
    if (d.estructura != nullptr) {
        Substitution s;
        const pb::StructDecl& st = *d.estructura;
        for (int i = 0; i < st.type_params_size() && i < t.args_size(); ++i) {
            s.emplace(st.type_params(i), t.args(i));
        }
        propios.emplace_back();
        bloques.emplace_back();
        {
            // Los nombres y modos de 'ToStr' de sus campos, para escribirlo.
            std::vector<std::string> names;
            std::vector<std::int32_t> modos;
            for (int i = 0; i < st.fields_size(); ++i) {
                names.push_back(st.fields(i).name());
                const pb::Type* campo = type_in(*d.modulo, st.fields(i).type_id());
                std::int32_t m = campo == nullptr ? -1 : text_mode(substitute(*campo, s));
                if (m >= 0 && field_in_cell(d.estructura, i)) {
                    m = static_cast<std::int32_t>(m | kTextoNulable);
                }
                modos.push_back(m);
            }
            Layout& forma_struct = program_.layouts[static_cast<std::size_t>(id)];
            forma_struct.campos = std::move(names);
            forma_struct.textos.clear();
            forma_struct.textos.push_back(std::move(modos));
        }
        for (int i = 0; i < st.fields_size(); ++i) {
            const pb::Type* campo = type_in(*d.modulo, st.fields(i).type_id());
            if (campo == nullptr) continue;
            if (is_owned(substitute(*campo, s)) || field_in_cell(d.estructura, i)) {
                propios[0].push_back(static_cast<std::uint32_t>(i));
            } else if (campo->kind() == pb::POINTER) {
                bloques[0].push_back(static_cast<std::uint32_t>(i));
            }
        }
    } else {
        Layout& forma_enum = program_.layouts[static_cast<std::size_t>(id)];
        for (const pb::EnumItem& it : d.enumeracion->items()) {
            propios.emplace_back();
            bloques.emplace_back();
            forma_enum.variantes.push_back(it.name());
            forma_enum.textos.emplace_back();
            for (int k = 0; k < it.payload_type_ids_size(); ++k) {
                const pb::Type* p = type_in(*d.modulo, it.payload_type_ids(k));
                // Se lee otra vez: 'shape()' de un payload puede crecer el
                // vector de formas.
                program_.layouts[static_cast<std::size_t>(id)].textos.back().push_back(
                    p == nullptr ? -1 : text_mode(*p));
                if (p == nullptr) continue;
                if (is_owned(*p)) {
                    propios.back().push_back(static_cast<std::uint32_t>(k + 1));
                } else if (p->kind() == pb::POINTER) {
                    bloques.back().push_back(static_cast<std::uint32_t>(k + 1));
                }
            }
        }
    }
    bool alguno = false;
    for (const auto& lista : propios) alguno = alguno || !lista.empty();
    program_.layouts[static_cast<std::size_t>(id)].propios = std::move(propios);
    program_.layouts[static_cast<std::size_t>(id)].bloques = std::move(bloques);
    (void)alguno;   // una forma sin propios sigue sirviendo para leer el MIR
    return id;
}

const pb::Type* Shapes::type_in(const pb::Module& m, std::uint32_t id) {
    if (id >= static_cast<std::uint32_t>(m.types_size())) return nullptr;
    return &m.types(static_cast<int>(id));
}

int Shapes::text_mode(const pb::Type& t) {
    switch (t.kind()) {
        case pb::INT: case pb::BYTE: return 0;
        case pb::FLOAT: return 1;
        case pb::BOOL: return 2;
        case pb::CHAR: return 3;
        case pb::STR: return 4;
        case pb::NOMINAL: {
            const Declaration d = declaration(t.name());
            // Un struct se escribe con sus campos (su forma los nombra).
            if (d.estructura != nullptr) return 7;
            if (d.enumeracion == nullptr) return -1;
            if (is_sum(*d.enumeracion)) return 5;
            return static_cast<int>(modo_de_texto(6, false, names(t.name(), *d.enumeracion)));
        }
        case pb::NULLABLE: {
            if (!t.has_inner()) return -1;
            const int dentro = text_mode(t.inner());
            // null es -1: un escalar viaja en su celda, una cadena o un enum
            // suma son un indice o un handle, y un enum sin payload es un
            // entero que (salvo que declare -1) no lo vale.
            return dentro < 0 ? -1 : dentro | static_cast<int>(kTextoNulable);
        }
        case pb::ERROR: return t.has_inner() ? text_mode(t.inner()) : -1;
        default: return -1;
    }
}

std::int64_t Shapes::names(const std::string& canonico, const pb::EnumDecl& en) {
    const auto hecha = nombres_.find(canonico);
    if (hecha != nombres_.end()) return hecha->second;
    NombresEnum tabla;
    tabla.nombre = canonico;
    std::int64_t next_pending = 0;
    for (const pb::EnumItem& it : en.items()) {
        std::int64_t actual = next_pending;
        if (it.has_value() && it.value().node_case() == pb::Expr::kLiteral &&
            it.value().literal().kind() == "int") {
            actual = it.value().literal().int_value();
        }
        tabla.items.emplace_back(actual, it.name());
        next_pending = actual + 1;
    }
    const auto id = static_cast<std::int64_t>(program_.enums.size());
    program_.enums.push_back(std::move(tabla));
    nombres_.emplace(canonico, id);
    return id;
}

bool Shapes::shape_type(std::size_t id, pb::Type& out) const {
    if (id >= tipos_.size()) return false;
    out = tipos_[id];
    return true;
}

}  // namespace suriax::mir::lowering
