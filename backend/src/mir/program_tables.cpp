// Las tablas del PROGRAMA: cadenas internadas, funciones del host, globales y unidades.
#include "lowering.hpp"

namespace suriax::mir::lowering {

std::int64_t Lowering::intern(const std::string& texto) {
    for (std::size_t i = 0; i < program_.strings.size(); ++i) {
        if (program_.strings[i] == texto) {
            return static_cast<std::int64_t>(i);
        }
    }
    program_.strings.push_back(texto);
    return static_cast<std::int64_t>(program_.strings.size() - 1);
}

int Lowering::host(const hir::Function& f) {
    for (std::size_t i = 0; i < program_.hosts.size(); ++i) {
        if (program_.hosts[i] == f.name) return static_cast<int>(i);
    }
    program_.hosts.push_back(f.name);
    program_.firmas_host.push_back(signature_of(f));
    return static_cast<int>(program_.hosts.size() - 1);
}

int Lowering::global_of(const std::string& unidad, const std::string& nombre) const {
    for (std::size_t i = 0; i < program_.globals.size(); ++i) {
        if (program_.globals[i].name == nombre &&
            program_.globals[i].unit == unidad) {
            return static_cast<int>(i);
        }
    }
    return -1;
}

const hir::Unit* Lowering::unit_of(const std::string& alias) const {
    if (alias.empty()) return &image_.main();
    for (const std::unique_ptr<hir::Unit>& u : image_.units()) {
        if (u->alias() == alias) return u.get();
    }
    return nullptr;
}

bool Lowering::path_of(const pb::Expr& e, std::vector<std::string>& tramos) {
    if (e.node_case() == pb::Expr::kIdentifier) {
        tramos.push_back(e.identifier().name());
        return true;
    }
    if (e.node_case() != pb::Expr::kMember) return false;
    if (!path_of(e.member().obj(), tramos)) return false;
    tramos.push_back(e.member().member());
    return true;
}

Lowering::Route Lowering::route_to_other_unit(const pb::Expr& e, Reg& dst) {
    std::vector<std::string> tramos;
    if (!path_of(e, tramos) || tramos.size() < 2) return Route::NoEsRuta;
    if (nombres_.count(tramos[0]) != 0 || global_index(tramos[0]) >= 0) {
        return Route::NoEsRuta;
    }
    const auto enlace = enlaces_.find(tramos[0]);
    if (enlace == enlaces_.end()) return Route::NoEsRuta;
    for (std::size_t fin = tramos.size() - 1; fin >= 1; --fin) {
        std::string alias = enlace->second;
        for (std::size_t i = 1; i < fin; ++i) alias += "." + tramos[i];
        const hir::Unit* otra = unit_of(alias);
        if (otra == nullptr) continue;
        const std::size_t resto = tramos.size() - fin;
        if (resto == 1) {
            const int g = global_of(alias, tramos[fin]);
            if (g < 0) return Route::NoEsRuta;
            dst = new_reg();
            Inst load;
            load.op = Op::LoadGlobal;
            load.dst = dst;
            load.slot = static_cast<std::uint32_t>(g);
            load.line = e.ln();
            load.col = e.col();
            emit(std::move(load));
            if (global_in_cell(g)) dst = read_cell(dst, e.ln(), e.col());
            return Route::Resuelta;
        }
        if (resto == 2) {
            std::int64_t valor = 0;
            if (!find_item_in(otra->module(), tramos[fin], tramos[fin + 1], valor)) {
                return Route::NoEsRuta;
            }
            dst = new_reg();
            Inst cte;
            cte.op = Op::ConstI;
            cte.dst = dst;
            cte.imm = valor;
            cte.line = e.ln();
            cte.col = e.col();
            emit(std::move(cte));
            return Route::Resuelta;
        }
        return Route::NoEsRuta;
    }
    return Route::NoEsRuta;
}

}  // namespace suriax::mir::lowering
