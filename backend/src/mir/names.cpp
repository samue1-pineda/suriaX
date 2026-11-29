// Lowering de un identificador.
#include "lowering.hpp"

namespace suriax::mir::lowering {

bool Lowering::lower_identifier(const pb::Expr& e, Reg& dst) {
    const std::string& nombre = e.identifier().name();
    const auto slot = nombres_.find(nombre);
    if (slot != nombres_.end()) {
        dst = new_reg();
        Inst load;
        load.op = Op::LoadLocal;
        load.dst = dst;
        load.slot = slot->second;
        load.line = e.ln();
        load.col = e.col();
        emit(std::move(load));
        if (is_cell(slot->second)) dst = read_cell(dst, e.ln(), e.col());
        return true;
    }
    const int g = global_index(nombre);
    if (g >= 0) {
        dst = new_reg();
        Inst load;
        load.op = Op::LoadGlobal;
        load.dst = dst;
        load.slot = static_cast<std::uint32_t>(g);
        load.line = e.ln();
        load.col = e.col();
        emit(std::move(load));
        if (global_in_cell(g)) dst = read_cell(dst, e.ln(), e.col());
        return true;
    }
    // Un item de enum PELADO ('ROJO') es una constante: el enum sin
    // payload es un entero con nombre.
    std::int64_t valor = 0;
    if (enum_item(nombre, valor)) {
        dst = new_reg();
        Inst cte;
        cte.op = Op::ConstI;
        cte.dst = dst;
        cte.imm = valor;
        cte.line = e.ln();
        cte.col = e.col();
        emit(std::move(cte));
        return true;
    }
    fail("'" + nombre + "' no esta en alcance", e.ln(), e.col());
    return false;
}

}  // namespace suriax::mir::lowering
