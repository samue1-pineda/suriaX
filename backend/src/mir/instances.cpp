// La monomorfizacion de funciones genericas.
#include "instances.hpp"

namespace suriax::mir::lowering {

const std::vector<std::string>& Instances::type_params_of(std::size_t base) {
    const auto hecho = parametros_.find(base);
    if (hecho != parametros_.end()) return hecho->second;
    std::vector<std::string> ps;
    const hir::Function& f = resolved_.functions[base];
    const pb::Module* m = unit_module(image_, f.unit);
    if (f.decl != nullptr && m != nullptr) {
        for (const std::string& p : f.decl->type_params()) add_unique(ps, p);
        const auto recorrer = [&](const pb::Type& t, auto&& yo) -> void {
            if (t.kind() == pb::NOMINAL && t.args_size() == 0 &&
                t.name().find('.') == std::string::npos &&
                formas_.declaration(t.name()).modulo == nullptr) {
                add_unique(ps, t.name());
            }
            if (t.has_inner()) yo(t.inner(), yo);
            for (const pb::Type& a : t.args()) yo(a, yo);
        };
        for (const pb::Parameter& p : f.decl->params()) {
            if (const pb::Type* t = Shapes::type_in(*m, p.type_id())) recorrer(*t, recorrer);
        }
        if (const pb::Type* t = Shapes::type_in(*m, f.decl->return_type_id())) {
            recorrer(*t, recorrer);
        }
    }
    return parametros_.emplace(base, std::move(ps)).first->second;
}

int Instances::instance_for(int base, const std::vector<const pb::Type*>& args,
         const pb::Type* resultado) {
    if (base < 0 || static_cast<std::size_t>(base) >= resolved_.functions.size()) {
        return base;
    }
    const auto b = static_cast<std::size_t>(base);
    const std::vector<std::string>& ps = type_params_of(b);
    if (ps.empty()) return base;
    const hir::Function& f = resolved_.functions[b];
    const pb::Module* m = unit_module(image_, f.unit);
    if (f.decl == nullptr || m == nullptr || f.prototype) return base;
    Substitution s;
    for (std::size_t i = 0; i < args.size() &&
                            static_cast<int>(i) < f.decl->params_size(); ++i) {
        const pb::Type* patron =
            Shapes::type_in(*m, f.decl->params(static_cast<int>(i)).type_id());
        if (patron != nullptr && args[i] != nullptr) unify(*patron, *args[i], ps, s);
    }
    if (resultado != nullptr) {
        if (const pb::Type* patron = Shapes::type_in(*m, f.decl->return_type_id())) {
            unify(*patron, *resultado, ps, s);
        }
    }
    for (const std::string& p : ps) {
        // no se pudo deducir, o lo deducido es a su vez un parametro sin
        // resolver (se esta bajando la BASE de otro generico): se llama a
        // la base
        const auto it = s.find(p);
        if (it == s.end() || has_type_param(it->second)) return base;
    }
    std::string clave = std::to_string(b);
    std::string nombre = f.name + "<";
    for (std::size_t i = 0; i < ps.size(); ++i) {
        clave += "|" + ps[i] + "=" + hir::type_key(s.at(ps[i]));
        nombre += (i ? ", " : "") + hir::format_type(s.at(ps[i]));
    }
    nombre += ">";
    const auto hecha = por_clave_.find(clave);
    if (hecha != por_clave_.end()) return static_cast<int>(hecha->second);
    if (por_clave_.size() >= kMaxInstancias) return base;
    const std::size_t indice = program_.functions.size() + nuevas_.size();
    Function fn;
    fn.unit = f.unit;
    fn.name = nombre;
    nuevas_.push_back(std::move(fn));
    por_clave_.emplace(clave, indice);
    base_de_.emplace(indice, b);
    sustitucion_de_.emplace(indice, s);
    pendientes_.push_back(Pending{b, indice, std::move(s)});
    return static_cast<int>(indice);
}

const Substitution* Instances::substitution_of(std::size_t indice) const {
    const auto it = sustitucion_de_.find(indice);
    return it == sustitucion_de_.end() ? nullptr : &it->second;
}

std::size_t Instances::base_of(std::size_t indice) const {
    const auto it = base_de_.find(indice);
    return it == base_de_.end() ? indice : it->second;
}

void Instances::dump() {
    for (Function& fn : nuevas_) program_.functions.push_back(std::move(fn));
    nuevas_.clear();
}

bool Instances::has_pending() const { return !pendientes_.empty(); }

Instances::Pending Instances::next_pending() {
    Pending p = std::move(pendientes_.front());
    pendientes_.pop_front();
    return p;
}

bool Instances::has_type_param(const pb::Type& t) const {
    if (t.kind() == pb::NOMINAL && t.name().find('.') == std::string::npos &&
        formas_.declaration(t.name()).modulo == nullptr) {
        return true;
    }
    if (t.has_inner() && has_type_param(t.inner())) return true;
    for (const pb::Type& a : t.args()) {
        if (has_type_param(a)) return true;
    }
    return false;
}

void Instances::add_unique(std::vector<std::string>& ps, const std::string& p) {
    if (std::find(ps.begin(), ps.end(), p) == ps.end()) ps.push_back(p);
}

void Instances::unify(const pb::Type& patron, const pb::Type& concrete,
                     const std::vector<std::string>& ps, Substitution& s) {
    if (patron.kind() == pb::NOMINAL && patron.args_size() == 0 &&
        std::find(ps.begin(), ps.end(), patron.name()) != ps.end()) {
        s.emplace(patron.name(), concrete);
        return;
    }
    if (patron.kind() != concrete.kind()) {
        if ((patron.kind() == pb::POINTER || patron.kind() == pb::NULLABLE ||
             patron.kind() == pb::ERROR) && patron.has_inner()) {
            unify(patron.inner(), concrete, ps, s);
        }
        return;
    }
    if (patron.has_inner() && concrete.has_inner()) {
        unify(patron.inner(), concrete.inner(), ps, s);
    }
    for (int i = 0; i < patron.args_size() && i < concrete.args_size(); ++i) {
        unify(patron.args(i), concrete.args(i), ps, s);
    }
}

int destructor_of(const hir::Image& image, const hir::Program& resolved,
                  const std::string& dueno) {
    pb::HookRef ref;
    ref.set_owner_type(dueno);
    ref.set_kind(pb::FREE);
    const pb::Symbol* simbolo = image.hook(ref);
    if (simbolo == nullptr) return -1;
    for (std::size_t i = 0; i < resolved.functions.size(); ++i) {
        const hir::Function& f = resolved.functions[i];
        if (f.name != simbolo->name() || f.decl == nullptr || f.decl->params_size() == 0) {
            continue;
        }
        const pb::Module* m = unit_module(image, f.unit);
        if (m == nullptr) continue;
        const pb::Type* t = Shapes::type_in(*m, f.decl->params(0).type_id());
        while (t != nullptr && (t->kind() == pb::POINTER || t->kind() == pb::NULLABLE) &&
               t->has_inner()) {
            t = &t->inner();
        }
        if (t != nullptr && t->name() == dueno) return static_cast<int>(i);
    }
    return -1;
}

}  // namespace suriax::mir::lowering
