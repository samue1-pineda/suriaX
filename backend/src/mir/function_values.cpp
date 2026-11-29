// Funciones como valores: lo que la VM rechaza (VM001) y el cuerpo que falla si una libreria lo usa.
#include "lowering.hpp"

namespace suriax::mir::lowering {

bool Lowering::reject_function_value(std::uint32_t type_id, std::uint32_t ln,
                           std::uint32_t col) {
    const pb::Type* found = function_type_of(type_id);
    if (found == nullptr) return false;
    fail(hir::function_values_message(module_.source_file(), *found), ln, col);
    return true;
}

const pb::Type* Lowering::function_type_of(std::uint32_t type_id) const {
    if (type_id == 0 || type_id >= static_cast<std::uint32_t>(module_.types_size())) {
        return nullptr;
    }
    return hir::find_function_type(module_.types(static_cast<int>(type_id)));
}

void Lowering::trap_function_value(const pb::FunctionDecl& decl,
                         const std::vector<hir::Slot>& slots,
                         const pb::Type& found, std::uint32_t ln, std::uint32_t col) {
    for (const hir::Slot& slot : slots) {
        if (!slot.parameter) continue;
        Type tipo = Type::I64;  // un valor funcion nunca llega: basta el ancho
        mir_type_of(module_, slot.type_id, tipo);
        fn_.slots.push_back(tipo);
        fn_.slot_names.push_back(slot.name);
        fn_.params++;
    }
    if (!mir_type_of(module_, decl.return_type_id(), fn_.result)) fn_.result = Type::I64;
    actual_ = new_block();
    Inst fallar;
    fallar.op = Op::Fallar;
    fallar.imm = intern(hir::function_values_message(module_.source_file(), found));
    fallar.line = ln;
    fallar.col = col;
    emit(std::move(fallar));
    fn_.blocks[actual_].term = Term::Return;
    fn_.blocks[actual_].has_value = false;
}

}  // namespace suriax::mir::lowering
