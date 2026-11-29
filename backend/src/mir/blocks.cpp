// Lowering de un bloque y de los locales que destruye.
#include "lowering.hpp"

namespace suriax::mir::lowering {

bool Lowering::lower_block(const pb::Block& b) {
    ambitos_.push_back(&b);
    // lo que el bloque recibe ya vivo (el binding de un 'catch') es suyo
    // y muere con el, tambien por 'return' o 'break'
    propios_.push_back(std::move(propios_al_entrar_));
    propios_al_entrar_.clear();
    restauraciones_.emplace_back();
    for (const pb::Stmt& s : b.statements()) {
        if (!lower_statement(s)) return false;
    }
    // La salida NORMAL del bloque. Las otras (return, break, continue)
    // destruyen por su cuenta antes de saltar: en un CFG cada arista que
    // abandona el ambito tiene que pasar por sus destructores, y un drop
    // que solo corriera al caer por el final seria una fuga en cuanto
    // hubiera un 'return' temprano.
    const bool ok = destroy(b);
    if (!closed()) release_owned(propios_.size() - 1);
    ambitos_.pop_back();
    propios_.pop_back();
    // lo declarado aqui deja de verse: si tapaba un nombre de afuera, ese
    // nombre vuelve (en orden inverso, por si se declaro dos veces)
    std::vector<Restoration> deshacer = std::move(restauraciones_.back());
    restauraciones_.pop_back();
    for (auto it = deshacer.rbegin(); it != deshacer.rend(); ++it) {
        if (it->habia) {
            nombres_[it->nombre] = it->slot;
            tipos_[it->nombre] = it->tipo;
        } else {
            nombres_.erase(it->nombre);
            tipos_.erase(it->nombre);
        }
    }
    return ok;
}

void Lowering::collect_destructibles(const pb::Block& b,
                         std::vector<std::string>& salida) const {
    for (const pb::Drop& d : b.drops()) {
        if (d.path_size() > 0) salida.push_back(d.path(0));
    }
    for (const pb::Stmt& s : b.statements()) {
        switch (s.node_case()) {
            case pb::Stmt::kBlock:
                collect_destructibles(s.block(), salida);
                break;
            case pb::Stmt::kIfStmt:
                collect_destructibles(s.if_stmt().then_block(), salida);
                if (s.if_stmt().has_else_block()) {
                    collect_destructibles(s.if_stmt().else_block(), salida);
                }
                break;
            case pb::Stmt::kWhileStmt:
                collect_destructibles(s.while_stmt().body(), salida);
                break;
            case pb::Stmt::kMatchStmt:
                for (const pb::CaseArm& arm : s.match_stmt().cases()) {
                    if (arm.body().node_case() == pb::Stmt::kBlock) {
                        collect_destructibles(arm.body().block(), salida);
                    }
                }
                break;
            case pb::Stmt::kTryStmt:
                collect_destructibles(s.try_stmt().try_block(), salida);
                for (const pb::CatchClause& c : s.try_stmt().catches()) {
                    collect_destructibles(c.block(), salida);
                }
                if (s.try_stmt().has_finally_block()) {
                    collect_destructibles(s.try_stmt().finally_block(), salida);
                }
                break;
            default:
                break;
        }
    }
}

}  // namespace suriax::mir::lowering
