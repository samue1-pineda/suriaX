// Enums simples y enums suma (con payload): variantes y etiquetas.
#include "lowering.hpp"

namespace suriax::mir::lowering {

const pb::EnumDecl* Lowering::sum_enum_of(const std::string& nombre) const {
    if (const pb::EnumDecl* d = sum_enum_in(module_, nombre)) return d;
    for (const std::unique_ptr<hir::Unit>& u : image_.units()) {
        if (const pb::EnumDecl* d = sum_enum_in(u->module(), nombre)) return d;
    }
    return nullptr;
}

const pb::EnumDecl* Lowering::sum_enum_in(const pb::Module& m,
                                        const std::string& nombre) {
    for (const pb::Decl& decl : m.items()) {
        if (decl.node_case() != pb::Decl::kEnumDecl) continue;
        if (decl.enum_decl().name() != nombre) continue;
        for (const pb::EnumItem& it : decl.enum_decl().items()) {
            if (it.payload_type_ids_size() > 0) return &decl.enum_decl();
        }
        return nullptr;
    }
    return nullptr;
}

int Lowering::variant_index(const pb::EnumDecl& en,
                       const std::string& item) const {
    for (int i = 0; i < en.items_size(); ++i) {
        if (en.items(i).name() == item) return i;
    }
    return -1;
}

bool Lowering::lower_variant(const pb::EnumDecl& en, const std::string& item,
              const std::vector<Reg>& payload, const pb::Expr& e,
              Reg& dst) {
    const int tag_of = variant_index(en, item);
    if (tag_of < 0) {
        fail("'" + en.name() + "' no declara la variante '" + item + "'",
              e.ln(), e.col());
        return false;
    }
    dst = new_reg();
    Inst alloc;
    alloc.op = Op::Alloc;
    alloc.dst = dst;
    alloc.imm = 1 + static_cast<std::int64_t>(payload.size());
    alloc.layout = shape_of(e);
    alloc.line = e.ln();
    alloc.col = e.col();
    emit(std::move(alloc));
    Reg tag = new_reg();
    Inst cte;
    cte.op = Op::ConstI;
    cte.dst = tag;
    cte.imm = tag_of;
    cte.line = e.ln();
    cte.col = e.col();
    emit(std::move(cte));
    Inst set;
    set.op = Op::SetField;
    set.a = dst;
    set.b = tag;
    set.imm = 0;
    set.line = e.ln();
    set.col = e.col();
    emit(std::move(set));
    for (std::size_t i = 0; i < payload.size(); ++i) {
        Inst campo;
        campo.op = Op::SetField;
        campo.a = dst;
        campo.b = payload[i];
        campo.imm = static_cast<std::int64_t>(i) + 1;
        campo.line = e.ln();
        campo.col = e.col();
        emit(std::move(campo));
    }
    fresh(dst);   // una variante recien hecha no es de nadie todavia
    return true;
}

const pb::EnumDecl* Lowering::sum_of_member(const pb::Expr& acceso,
                                    std::string& item) const {
    if (acceso.node_case() != pb::Expr::kMember) return nullptr;
    item = acceso.member().member();
    const pb::Expr& dueno = acceso.member().obj();
    if (dueno.node_case() == pb::Expr::kIdentifier) {
        return sum_enum_of(dueno.identifier().name());
    }
    // 'fig.Figura.Circulo': el enum vive en la unidad que nombra el alias
    std::vector<std::string> tramos;
    if (!path_of(dueno, tramos) || tramos.size() != 2) return nullptr;
    const auto enlace = enlaces_.find(tramos[0]);
    if (enlace == enlaces_.end()) return nullptr;
    const hir::Unit* unidad = unit_of(enlace->second);
    if (unidad == nullptr) return nullptr;
    return sum_enum_in(unidad->module(), tramos[1]);
}

bool Lowering::find_item(const std::string& enum_nombre, const std::string& item,
                std::int64_t& valor) const {
    if (find_item_in(module_, enum_nombre, item, valor)) return true;
    for (const std::unique_ptr<hir::Unit>& u : image_.units()) {
        if (find_item_in(u->module(), enum_nombre, item, valor)) return true;
    }
    return false;
}

bool Lowering::find_item_in(const pb::Module& modulo, const std::string& enum_nombre,
                          const std::string& item, std::int64_t& valor) {
    const auto mirar = [&](const pb::Module& m) -> bool {
        for (const pb::Decl& decl : m.items()) {
            if (decl.node_case() != pb::Decl::kEnumDecl) continue;
            const pb::EnumDecl& en = decl.enum_decl();
            if (!enum_nombre.empty() && en.name() != enum_nombre) continue;
            std::int64_t next_pending = 0;
            for (const pb::EnumItem& it : en.items()) {
                if (it.payload_type_ids_size() > 0) return false;
                std::int64_t actual = next_pending;
                if (it.has_value() &&
                    it.value().node_case() == pb::Expr::kLiteral &&
                    it.value().literal().kind() == "int") {
                    actual = it.value().literal().int_value();
                }
                if (it.name() == item) {
                    valor = actual;
                    return true;
                }
                next_pending = actual + 1;
            }
        }
        return false;
    };
    return mirar(modulo);
}

}  // namespace suriax::mir::lowering
