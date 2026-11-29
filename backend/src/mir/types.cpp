// Consultas sobre tipos del HIR.
#include "types.hpp"

namespace suriax::mir::lowering {

bool declares_type_param(const pb::Module& module, const std::string& name) {
    const auto has = [&](const auto& params) {
        for (const std::string& p : params) {
            if (p == name) return true;
        }
        return false;
    };
    for (const pb::Decl& decl : module.items()) {
        if (decl.node_case() == pb::Decl::kFunction && has(decl.function().type_params())) {
            return true;
        }
        if (decl.node_case() == pb::Decl::kStructDecl &&
            has(decl.struct_decl().type_params())) {
            return true;
        }
        if (decl.node_case() == pb::Decl::kEnumDecl && has(decl.enum_decl().type_params())) {
            return true;
        }
    }
    return false;
}

bool mir_type_of(const pb::Type& t, Type& out) {
    switch (t.kind()) {
        case pb::VOID: out = Type::Void; return true;
        case pb::BOOL:
        case pb::INT:
        case pb::CHAR:
        case pb::BYTE:
            out = Type::I64;
            return true;
        case pb::FLOAT: out = Type::F64; return true;
        // Un NOMINAL cabe en un registro: un enum sin payload ES un entero y
        // un struct viaja como el HANDLE de su objeto. Una cadena, como el
        // indice de su constante. Un puntero, como el handle al que apunta.
        case pb::NOMINAL:
        case pb::STR:
        case pb::POINTER:
            out = Type::I64;
            return true;
        // 'T?' de algo que ya es un HANDLE (struct, puntero, cadena) cabe en
        // el mismo registro: 'null' es -1, que ningun handle ni indice de
        // constante vale. Un 'int?' o un 'float?' NO: -1 es un entero valido
        // y el MIR necesitaria un bit aparte; se rechaza con su nombre.
        //
        // Un 'int?' (o 'float?', 'bool?', 'char?') no cabe asi: -1 es un
        // entero valido. Se guarda en una CELDA del monton —un objeto de un
        // campo— y el registro lleva su handle, con el mismo -1 para null.
        case pb::NULLABLE:
            if (!t.has_inner()) break;
            switch (t.inner().kind()) {
                case pb::NOMINAL:
                case pb::STR:
                case pb::POINTER:
                case pb::INT:
                case pb::FLOAT:
                case pb::BOOL:
                case pb::CHAR:
                case pb::BYTE:
                    out = Type::I64;
                    return true;
                default:
                    break;
            }
            break;
        // 'error T' es "T, o lanza": el error viaja por el unwinding, no por
        // el valor, asi que en la maquina es el tipo de adentro. 'error' solo
        // no devuelve nada.
        case pb::ERROR:
            if (!t.has_inner()) {
                out = Type::Void;
                return true;
            }
            return mir_type_of(t.inner(), out);
        default:
            break;
    }
    out = Type::I64;
    return false;
}

bool mir_type_of(const pb::Module& module, std::uint32_t type_id, Type& out) {
    if (type_id >= static_cast<std::uint32_t>(module.types_size())) {
        out = Type::I64;
        return false;
    }
    return mir_type_of(module.types(static_cast<int>(type_id)), out);
}

bool is_scalar(const pb::Type& t) {
    return t.kind() == pb::INT || t.kind() == pb::FLOAT ||
           t.kind() == pb::BOOL || t.kind() == pb::CHAR || t.kind() == pb::BYTE;
}

bool is_box(const pb::Type& t) {
    return t.kind() == pb::NULLABLE && t.has_inner() && is_scalar(t.inner());
}

std::uint32_t first_code_point(const std::string& texto) {
    if (texto.empty()) return 0;
    const unsigned char c = static_cast<unsigned char>(texto[0]);
    std::size_t largo = 1;
    std::uint32_t punto = c;
    if ((c & 0xE0u) == 0xC0u) { largo = 2; punto = c & 0x1Fu; }
    else if ((c & 0xF0u) == 0xE0u) { largo = 3; punto = c & 0x0Fu; }
    else if ((c & 0xF8u) == 0xF0u) { largo = 4; punto = c & 0x07u; }
    for (std::size_t j = 1; j < largo && j < texto.size(); ++j) {
        punto = (punto << 6) | (static_cast<unsigned char>(texto[j]) & 0x3Fu);
    }
    return punto;
}

pb::Type substitute(const pb::Type& t, const Substitution& s) {
    if (t.kind() == pb::NOMINAL && t.args_size() == 0) {
        const auto it = s.find(t.name());
        if (it != s.end()) return it->second;
    }
    pb::Type r;
    r.set_kind(t.kind());
    r.set_name(t.name());
    r.set_mut(t.mut());
    if (t.has_inner()) *r.mutable_inner() = substitute(t.inner(), s);
    for (const pb::Type& a : t.args()) *r.add_args() = substitute(a, s);
    return r;
}

bool alias_is(const std::string& alias, const std::string& prefijo) {
    if (alias == prefijo) return true;
    return alias.size() > prefijo.size() &&
           alias.compare(alias.size() - prefijo.size(), prefijo.size(), prefijo) == 0 &&
           alias[alias.size() - prefijo.size() - 1] == '.';
}

const pb::Module* unit_module(const hir::Image& image, const std::string& alias) {
    if (alias.empty()) return &image.main().module();
    for (const std::unique_ptr<hir::Unit>& u : image.units()) {
        if (u->alias() == alias) return &u->module();
    }
    return nullptr;
}

const pb::Module& module_of(const hir::Image& image, const std::string& unit) {
    if (unit.empty()) return image.main().module();
    for (const std::unique_ptr<hir::Unit>& u : image.units()) {
        if (u->alias() == unit) return u->module();
    }
    return image.main().module();
}

}  // namespace suriax::mir::lowering
