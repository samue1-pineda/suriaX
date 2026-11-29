// El tipo de una expresion, de un campo, de un payload o de un parametro.
#include "lowering.hpp"

namespace suriax::mir::lowering {

std::string Lowering::notation(std::uint32_t id) const {
    if (id >= static_cast<std::uint32_t>(module_.types_size())) {
        return "desconocido";
    }
    // 'format_type' y no 'type_key': la clave estructural sirve para
    // indexar hooks, no para leerla un humano.
    return "'" + hir::format_type(module_.types(static_cast<int>(id))) +
           "'";
}

std::string Lowering::why_not(std::uint32_t id) const {
    if (id >= static_cast<std::uint32_t>(module_.types_size())) return "";
    if (module_.types(static_cast<int>(id)).kind() != pb::NULLABLE) {
        return "";
    }
    return ": un escalar que puede ser nulo tiene que vivir en el monton "
           "para que el nulo se distinga de un valor cualquiera, y eso es "
           "lo mismo que le falta a '&' sobre un escalar";
}

std::uint32_t Lowering::written_type_id(const pb::Type& tipo) const {
    const std::string clave = hir::type_key(tipo);
    for (int i = 1; i < module_.types_size(); ++i) {
        if (hir::type_key(module_.types(i)) == clave) {
            return static_cast<std::uint32_t>(i);
        }
    }
    return 0;
}

std::uint32_t Lowering::type_id_of(const pb::Expr& e) const {
    if (e.node_case() != pb::Expr::kIdentifier) return e.type_id();
    const auto conocido = tipos_.find(e.identifier().name());
    if (conocido != tipos_.end()) return conocido->second;
    return global_type_id(e.identifier().name());
}

std::uint32_t Lowering::global_type_id(const std::string& nombre) const {
    std::vector<const pb::Module*> modulos{&module_};
    for (const std::unique_ptr<hir::Unit>& u : image_.units()) {
        modulos.push_back(&u->module());
    }
    modulos.push_back(&image_.main().module());
    for (const pb::Module* m : modulos) {
        for (const pb::Decl& decl : m->items()) {
            if (decl.node_case() != pb::Decl::kStatement) continue;
            const pb::Stmt& stmt = decl.statement();
            if (stmt.node_case() != pb::Stmt::kVarDecl) continue;
            if (stmt.var_decl().name() == nombre) {
                // el id es del pool de SU unidad: se traduce al propio
                const std::uint32_t id = stmt.var_decl().type_id();
                if (m == &module_) return id;
                if (id >= static_cast<std::uint32_t>(m->types_size())) return 0;
                return written_type_id(m->types(static_cast<int>(id)));
            }
        }
    }
    return 0;
}

const pb::EnumItem* Lowering::sum_item(const pb::EnumDecl& en,
                                        const pb::Expr& callee) {
    std::string nombre;
    if (callee.node_case() == pb::Expr::kMember) nombre = callee.member().member();
    else if (callee.node_case() == pb::Expr::kIdentifier) nombre = callee.identifier().name();
    for (const pb::EnumItem& it : en.items()) {
        if (it.name() == nombre) return &it;
    }
    return nullptr;
}

const pb::Module* Lowering::module_with_enum(const pb::EnumDecl* en) const {
    const auto contiene = [en](const pb::Module& m) {
        for (const pb::Decl& d : m.items()) {
            if (d.node_case() == pb::Decl::kEnumDecl && &d.enum_decl() == en) return true;
        }
        return false;
    };
    if (contiene(module_)) return &module_;
    for (const std::unique_ptr<hir::Unit>& u : image_.units()) {
        if (contiene(u->module())) return &u->module();
    }
    if (contiene(image_.main().module())) return &image_.main().module();
    return nullptr;
}

int Lowering::as_text_of(const pb::Expr& e) const {
    const int modo = as_text(type_id_of(e));
    if (modo >= 0) return modo;
    if (e.node_case() == pb::Expr::kIndex) {
        // 'p[i]' de un 'T ptr' es un T, y 's[i]' de una cadena es un char:
        // se deduce del objeto cuando el HIR no anota el elemento.
        const std::uint32_t id = type_id_of(e.index().obj());
        if (id >= static_cast<std::uint32_t>(module_.types_size())) return -1;
        const pb::Type& obj = module_.types(static_cast<int>(id));
        if (obj.kind() == pb::STR) return 3;
        if (obj.kind() == pb::POINTER && obj.has_inner()) {
            return as_text(obj.inner());
        }
        return -1;
    }
    if (e.node_case() != pb::Expr::kIdentifier) return modo;
    const auto it = escritos_.find(e.identifier().name());
    if (it == escritos_.end()) return -1;
    switch (it->second->kind()) {
        case pb::INT: case pb::BYTE: return 0;
        case pb::FLOAT: return 1;
        case pb::BOOL: return 2;
        case pb::CHAR: return 3;
        case pb::STR: return 4;
        default: return -1;
    }
}

bool Lowering::concrete_type_of(const pb::Expr& e, pb::Type& out) const {
    const std::uint32_t id = type_id_of(e);
    if (id != 0 && id < static_cast<std::uint32_t>(module_.types_size())) {
        out = concrete(module_.types(static_cast<int>(id)));
        return true;
    }
    if (e.node_case() == pb::Expr::kIndex) {
        pb::Type base;
        if (!concrete_type_of(e.index().obj(), base)) return false;
        if (base.kind() != pb::POINTER || !base.has_inner()) return false;
        out = base.inner();
        return true;
    }
    if (e.node_case() == pb::Expr::kMember) {
        pb::Type base;
        if (!concrete_type_of(e.member().obj(), base)) return false;
        while ((base.kind() == pb::POINTER || base.kind() == pb::NULLABLE) &&
               base.has_inner()) {
            pb::Type dentro = base.inner();
            base = std::move(dentro);
        }
        if (base.kind() != pb::NOMINAL) return false;
        const Shapes::Declaration d = formas_.declaration(base.name());
        if (d.estructura == nullptr) return false;
        Substitution s;
        for (int i = 0; i < d.estructura->type_params_size() && i < base.args_size(); ++i) {
            s.emplace(d.estructura->type_params(i), base.args(i));
        }
        for (const pb::Field& f : d.estructura->fields()) {
            if (f.name() != e.member().member()) continue;
            const pb::Type* t = Shapes::type_in(*d.modulo, f.type_id());
            if (t == nullptr) return false;
            out = substitute(*t, s);
            return true;
        }
    }
    return false;
}

bool Lowering::field_type(const pb::Expr& e, int orden, pb::Type& out) const {
    pb::Type t;
    if (!concrete_type_of(e, t) || t.kind() != pb::NOMINAL) return false;
    const Shapes::Declaration d = formas_.declaration(t.name());
    if (d.estructura == nullptr || orden < 0 || orden >= d.estructura->fields_size()) {
        return false;
    }
    const pb::Type* campo = Shapes::type_in(*d.modulo, d.estructura->fields(orden).type_id());
    if (campo == nullptr) return false;
    Substitution s;
    for (int i = 0; i < d.estructura->type_params_size() && i < t.args_size(); ++i) {
        s.emplace(d.estructura->type_params(i), t.args(i));
    }
    out = substitute(*campo, s);
    return true;
}

bool Lowering::payload_type(const pb::Expr& e, const std::string& item, int k,
                     pb::Type& out) const {
    pb::Type t;
    if (!concrete_type_of(e, t) || t.kind() != pb::NOMINAL) return false;
    const Shapes::Declaration d = formas_.declaration(t.name());
    if (d.enumeracion == nullptr) return false;
    for (const pb::EnumItem& it : d.enumeracion->items()) {
        if (it.name() != item || k >= it.payload_type_ids_size()) continue;
        const pb::Type* p = Shapes::type_in(*d.modulo, it.payload_type_ids(k));
        if (p == nullptr) return false;
        out = *p;
        return true;
    }
    return false;
}

bool Lowering::param_type(const Inst& inst, std::size_t i, pb::Type& out) const {
    if (inst.op != Op::Call || inst.func < 0) return false;
    const auto indice = static_cast<std::size_t>(inst.func);
    const std::size_t base = instancias_.base_of(indice);
    if (base >= resolved_.functions.size()) return false;
    const hir::Function& f = resolved_.functions[base];
    if (f.decl == nullptr || static_cast<int>(i) >= f.decl->params_size()) return false;
    const hir::Unit* suya = unit_of(f.unit);
    if (suya == nullptr) return false;
    const pb::Type* t = Shapes::type_in(suya->module(),
                                        f.decl->params(static_cast<int>(i)).type_id());
    if (t == nullptr) return false;
    const Substitution* s = instancias_.substitution_of(indice);
    out = s == nullptr ? *t : substitute(*t, *s);
    return true;
}

}  // namespace suriax::mir::lowering
