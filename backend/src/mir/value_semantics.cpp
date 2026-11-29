// La semantica de VALOR: copiar un struct al guardarlo en otro dueno.
#include "lowering.hpp"

namespace suriax::mir::lowering {

bool Lowering::is_place(const pb::Expr& e) {
    return e.node_case() == pb::Expr::kIdentifier ||
           e.node_case() == pb::Expr::kMember ||
           e.node_case() == pb::Expr::kIndex;
}

void Lowering::copy_if_place(const pb::Expr& e, Reg& r) {
    if (!is_place(e)) return;
    // 'Orden.Seguir' tiene forma de campo pero construye un valor NUEVO:
    // lo recien hecho no es un lugar, se entrega tal cual
    if (std::find(frescos_.begin(), frescos_.end(), r) != frescos_.end()) return;
    pb::Type t;
    if (!concrete_type_of(e, t) || !formas_.is_owned(t)) return;
    Reg copia = new_reg();
    Inst inst;
    inst.op = Op::Copy;
    inst.dst = copia;
    inst.a = r;
    inst.line = e.ln();
    inst.col = e.col();
    emit(std::move(inst));
    r = copia;
    fresh(copia);   // la copia no es de nadie hasta que alguien la consume
}

std::int32_t Lowering::shape_of(const pb::Expr& e) {
    pb::Type t;
    if (!concrete_type_of(e, t)) return -1;
    return formas_.shape(t);
}

bool Lowering::move_field(const pb::Expr& objetivo) {
    std::vector<std::string> tramos;
    if (!path_of(objetivo, tramos) || tramos.size() < 2) return true;
    if (nombres_.count(tramos[0]) == 0) return true;   // solo de un local
    Reg object = kNoReg;
    if (!lower_expression(objetivo.member().obj(), object, false)) return false;
    int indice = 0;
    if (!field_of(objetivo, indice)) return false;
    Reg vacio = new_reg();
    Inst menos_uno;
    menos_uno.op = Op::ConstI;
    menos_uno.dst = vacio;
    menos_uno.imm = -1;
    menos_uno.synthetic = true;
    emit(std::move(menos_uno));
    Inst set;
    set.op = Op::SetField;
    set.a = object;
    set.b = vacio;
    set.imm = indice;
    set.synthetic = true;
    emit(std::move(set));
    return true;
}

}  // namespace suriax::mir::lowering
