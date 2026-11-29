// Las CELDAS (un escalar que vive en el monton) y los objetos recien hechos que nadie tomo todavia.
#include "lowering.hpp"

namespace suriax::mir::lowering {

Reg Lowering::const_int(std::int64_t v, std::uint32_t ln, std::uint32_t col) {
    Reg r = new_reg();
    Inst c;
    c.op = Op::ConstI;
    c.dst = r;
    c.imm = v;
    c.line = ln;
    c.col = col;
    emit(std::move(c));
    return r;
}

Reg Lowering::load_slot(std::uint32_t slot, std::uint32_t ln, std::uint32_t col) {
    Reg r = new_reg();
    Inst load;
    load.op = Op::LoadLocal;
    load.dst = r;
    load.slot = slot;
    load.line = ln;
    load.col = col;
    emit(std::move(load));
    return r;
}

void Lowering::store_in_slot(std::uint32_t slot, Reg v, std::uint32_t ln, std::uint32_t col) {
    Inst store;
    store.op = Op::StoreLocal;
    store.slot = slot;
    store.a = v;
    store.line = ln;
    store.col = col;
    emit(std::move(store));
}

Reg Lowering::cell_with(Reg valor, std::uint32_t ln, std::uint32_t col,
              std::int32_t layout) {
    Reg celda = new_reg();
    Inst alloc;
    alloc.op = Op::Alloc;
    alloc.dst = celda;
    alloc.imm = 1;
    alloc.layout = layout;
    alloc.line = ln;
    alloc.col = col;
    emit(std::move(alloc));
    write_cell(celda, valor, ln, col);
    return celda;
}

Reg Lowering::read_cell(Reg celda, std::uint32_t ln, std::uint32_t col) {
    Reg cero = const_int(0, ln, col);
    Reg r = new_reg();
    Inst get;
    get.op = Op::GetIndex;
    get.dst = r;
    get.a = celda;
    get.b = cero;
    get.line = ln;
    get.col = col;
    emit(std::move(get));
    return r;
}

void Lowering::write_cell(Reg celda, Reg valor, std::uint32_t ln, std::uint32_t col) {
    Reg cero = const_int(0, ln, col);
    Inst set;
    set.op = Op::SetIndex;
    set.a = celda;
    set.b = cero;
    set.c = valor;
    set.line = ln;
    set.col = col;
    emit(std::move(set));
}

bool Lowering::is_cell_field(const pb::Expr& acceso, int indice) const {
    const pb::Type* tipo = nominal_of(type_id_of(acceso.member().obj()));
    if (tipo == nullptr) return false;
    const Shapes::Declaration d = formas_.declaration(concrete(*tipo).name());
    return d.estructura != nullptr && formas_.field_in_cell(d.estructura, indice);
}

void Lowering::box_scalar(const pb::Type& destino, const pb::Expr& origen, Reg& r) {
    if (!is_box(destino) || closed()) return;
    if (origen.node_case() == pb::Expr::kLiteral) {
        if (origen.literal().kind() == "null") return;
    } else {
        pb::Type t;
        if (!concrete_type_of(origen, t) || !is_scalar(t)) return;
    }
    r = cell_with(r, origen.ln(), origen.col(), formas_.shape(destino));
    fresh(r);
}

bool Lowering::type_by_id(std::uint32_t id, pb::Type& out) const {
    if (id == 0 || id >= static_cast<std::uint32_t>(module_.types_size())) return false;
    out = concrete(module_.types(static_cast<int>(id)));
    return true;
}

void Lowering::fresh(Reg r) {
    if (r == kNoReg) return;
    origen_fresco_[r] = Origin{actual_, fn_.blocks[actual_].insts.size(), en_try_.size()};
    frescos_.push_back(r);
}

void Lowering::consume(Reg r) {
    for (auto it = frescos_.rbegin(); it != frescos_.rend(); ++it) {
        if (*it == r) {
            frescos_.erase(std::next(it).base());
            // estaba en un slot por si algo lanzaba: ahora tiene dueño
            const auto guardado = fresco_slot_.find(r);
            if (guardado != fresco_slot_.end()) {
                clear_flag(banderas_.at(guardado->second));
                fresco_slot_.erase(guardado);
            }
            return;
        }
    }
}

void Lowering::drop_fresh(Reg r) {
    const auto guardado = fresco_slot_.find(r);
    if (guardado != fresco_slot_.end()) {
        release_if_alive(guardado->second);
    } else {
        emit_free(r);
    }
}

void Lowering::drop_fresh_values(std::size_t marca) {
    while (frescos_.size() > marca) {
        const Reg r = frescos_.back();
        frescos_.pop_back();
        if (!closed()) drop_fresh(r);
        fresco_slot_.erase(r);
    }
}

void Lowering::drop_fresh_on_exit(std::size_t desde) {
    for (std::size_t i = frescos_.size(); i > desde; --i) {
        if (closed()) break;
        drop_fresh(frescos_[i - 1]);
    }
}

}  // namespace suriax::mir::lowering
